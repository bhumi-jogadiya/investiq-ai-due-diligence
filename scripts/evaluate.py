"""Measure extraction accuracy and retrieval quality on the sample data."""
from pathlib import Path

from app.analysis import select_values
from app.ingest import chunk_pages, extract_pages
from app.metrics import extract_metrics
from app.retrieval import HybridIndex
from scripts.make_sample_data import COMPANIES

COLUMNS = ["revenue", "total_expenses", "finance_cost", "profit_before_tax", "net_profit", None, None,
           "total_equity", "current_assets", "current_liabilities", "trade_receivables",
           "operating_cash_flow", "capex"]
# (question, page that holds the answer). Page 2 = outlook, 3 = risks, 4 = P&L, 5 = balance sheet, 6 = cash flow
QUESTIONS = [
    ("What does management say about future expansion?", 2), ("What are the growth opportunities?", 2),
    ("How will the company get bigger?", 2), ("What are the major financial risks?", 3),
    ("What could go wrong for the business?", 3), ("What are the finance costs?", 4),
    ("How much profit was made for the year?", 4), ("What are the total borrowings?", 5),
    ("How much money do customers owe the company?", 5), ("cash from operating activities", 6),
    ("How much was spent buying plant and equipment?", 6),
]


def main():
    hits = {m: [0, 0.0] for m in ("bm25", "vector", "hybrid")}
    correct = total = asked = 0
    backend = ""
    for key, (_, truth) in COMPANIES.items():
        candidates, chunks = [], []
        for pdf in sorted(Path("sample_data", key).glob("*.pdf")):
            pages = extract_pages(pdf.read_bytes())
            candidates += [{**vars(f), "document": pdf.name} for f in extract_metrics(pages)]
            chunks += [(pdf.name, p, t) for p, t in chunk_pages(pages)]
        chosen, _ = select_values(candidates, [])
        for year, row in truth.items():
            expected = {n: v for n, v in zip(COLUMNS, row) if n}
            expected["total_debt"] = row[5] + row[6]
            for name, value in expected.items():
                total += 1
                correct += chosen.get((name, year), {}).get("value") == value
        # Retrieval: search within one report at a time, so there is one right page per question.
        for doc_name in sorted({c[0] for c in chunks}):
            doc_chunks = [c for c in chunks if c[0] == doc_name]
            index = HybridIndex([c[2] for c in doc_chunks])
            backend = index.backend
            for question, page in QUESTIONS:
                asked += 1
                for method, ranking in (("bm25", index.keyword(question, 3)),
                                        ("vector", index.vector(question, 3)),
                                        ("hybrid", index.search(question, 3))):
                    pages_found = [doc_chunks[i][1] for i in ranking]
                    if page in pages_found:
                        hits[method][0] += 1
                        hits[method][1] += 1 / (pages_found.index(page) + 1)
    print(f"Extraction: {correct}/{total} values correct")
    print(f"Retrieval backend: {backend}; {asked} queries")
    for method, (hit, rr) in hits.items():
        print(f"  {method:7s} hit@3={hit / asked:.2f}  MRR={rr / asked:.2f}")


if __name__ == "__main__":
    main()
