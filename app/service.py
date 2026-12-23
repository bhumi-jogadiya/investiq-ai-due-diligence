"""Business logic shared by the API and the scripts."""
import hashlib
from dataclasses import asdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import analysis, llm
from .db import Chunk, Company, Document, Metric, Override
from .ingest import chunk_pages, extract_pages
from .metrics import extract_metrics
from .retrieval import HybridIndex

_indexes: dict[int, tuple[tuple, HybridIndex, list[dict]]] = {}


def add_document(db: Session, company: Company, filename: str, data: bytes) -> dict:
    digest = hashlib.sha256(data).hexdigest()
    if db.scalar(select(Document).where(Document.company_id == company.id, Document.sha256 == digest)):
        raise ValueError("This file has already been uploaded for this company.")
    pages = extract_pages(data)
    found = extract_metrics(pages)
    doc = Document(company_id=company.id, filename=filename, sha256=digest, pages=len(pages),
                   chunks=[Chunk(page=p, text=t) for p, t in chunk_pages(pages)],
                   metrics=[Metric(**asdict(f)) for f in found])
    db.add(doc)
    db.commit()
    return {"document_id": doc.id, "pages": len(pages), "chunks": len(doc.chunks), "values_found": len(found)}


def financials(db: Session, company_id: int):
    rows = db.execute(select(Metric, Document.filename).join(Document, Metric.document_id == Document.id)
                      .where(Document.company_id == company_id).order_by(Document.id, Metric.id)).all()
    candidates = [{"name": m.name, "year": m.year, "value": m.value, "page": m.page, "basis": m.basis,
                   "report_year": m.report_year, "unit_assumed": m.unit_assumed, "document": f}
                  for m, f in rows]
    overrides = [{"name": o.name, "year": o.year, "value": o.value}
                 for o in db.scalars(select(Override).where(Override.company_id == company_id))]
    chosen, warnings = analysis.select_values(candidates, overrides)
    return analysis.to_frame(chosen), chosen, warnings


def analyse(db: Session, company_id: int) -> dict:
    df, chosen, warnings = financials(db, company_id)
    flags = analysis.risk_flags(df)
    for f in flags:
        f["evidence"] = [{"metric": m, "year": y, "value": chosen[(m, y)]["value"],
                          "document": chosen[(m, y)]["document"], "page": chosen[(m, y)]["page"]}
                         for m, y in f["evidence"]]
    return {"metrics": analysis.clean(df), "ratios": analysis.clean(analysis.ratios(df)),
            "revenue_cagr_pct": analysis.cagr(df.revenue), "flags": flags, "warnings": warnings,
            "sources": [{"metric": n, "year": y, "value": c["value"], "document": c["document"], "page": c["page"]}
                        for (n, y), c in sorted(chosen.items())]}


def _index(db: Session, company_id: int):
    rows = db.execute(select(Chunk, Document.filename).join(Document, Chunk.document_id == Document.id)
                      .where(Document.company_id == company_id).order_by(Chunk.id)).all()
    if not rows:
        return None, []
    signature = tuple((c.id, c.document_id, hash(c.text)) for c, _ in rows)
    cached = _indexes.get(company_id)
    if not cached or cached[0] != signature:
        chunks = _unique_chunks(db, company_id, rows)
        cached = (signature, HybridIndex([c["text"] for c in chunks]), chunks)
        _indexes[company_id] = cached
    return cached[1], cached[2]


def _unique_chunks(db: Session, company_id: int, rows) -> list[dict]:
    """Annual reports repeat boilerplate every year. Keep one copy, citing the newest report."""
    newest = dict(db.execute(select(Metric.document_id, func.max(Metric.year)).join(Document)
                             .where(Document.company_id == company_id).group_by(Metric.document_id)).all())
    unique: dict[str, dict] = {}
    for c, filename in sorted(rows, key=lambda r: (newest.get(r[0].document_id, 0), r[0].id)):
        unique[" ".join(c.text.lower().split())] = {"document": filename, "page": c.page, "text": c.text}
    return list(unique.values())


def search(db: Session, company_id: int, query: str, k: int = 5) -> list[dict]:
    index, chunks = _index(db, company_id)
    return [chunks[i] for i in index.search(query, k)] if index else []


def figures_text(df) -> str:
    if df.empty:
        return "none extracted"
    table = df.join(analysis.ratios(df)).dropna(axis=1, how="all")
    return table.T.round(2).to_string()


def ask(db: Session, company_id: int, question: str) -> dict:
    sources = search(db, company_id, question)
    df, _, warnings = financials(db, company_id)
    result = llm.answer(question, sources, figures_text(df))
    result["warnings"] += warnings
    return {**result, "figures": analysis.clean(df.join(analysis.ratios(df))), "sources": sources}
