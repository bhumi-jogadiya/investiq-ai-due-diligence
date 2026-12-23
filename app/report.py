"""Due diligence report in Markdown. Numbers and flags are computed, never written by the LLM."""
from sqlalchemy.orm import Session

from . import service
from .db import Company

SECTIONS = {"Management outlook and growth plans": "future expansion growth opportunities capacity outlook",
            "Risks described by the company": "key risks uncertainty competition commodity regulation"}
LABELS = {"revenue": "Revenue", "net_profit": "Net profit", "total_debt": "Debt",
          "total_equity": "Equity", "operating_cash_flow": "Operating cash flow",
          "net_margin_pct": "Net margin %", "debt_to_equity": "Debt / equity",
          "interest_coverage": "Interest cover (x)"}


def _cell(v):
    return "not found" if v is None else f"{v:,.2f}".rstrip("0").rstrip(".")


def build_report(db: Session, company: Company) -> str:
    a = service.analyse(db, company.id)
    if not a["metrics"]:
        return f"# Due diligence: {company.name}\n\nNo financial values were extracted."
    years = [m["year"] for m in a["metrics"]]
    merged = [{**m, **r} for m, r in zip(a["metrics"], a["ratios"])]
    high = sum(f["severity"] == "high" for f in a["flags"])
    summary = f"{len(a['flags'])} warning signs ({high} high severity) in FY{years[-1]}."
    if a["revenue_cagr_pct"] is not None:
        summary += f" Revenue CAGR FY{years[0]}-FY{years[-1]}: {a['revenue_cagr_pct']:.1f}%."
    out = [f"# Due diligence: {company.name}", "", "## Executive summary", "", summary, "",
           "## Financials (Rs crore unless stated)", "",
           "| Metric | " + " | ".join(f"FY{y}" for y in years) + " |",
           "|---|" + "---|" * len(years)]
    out += [f"| {label} | " + " | ".join(_cell(m[key]) for m in merged) + " |" for key, label in LABELS.items()]
    out += ["", "## Warning signs", ""]
    if not a["flags"]:
        out.append("No rule was triggered. This is not proof that there is no risk.")
    for f in a["flags"]:
        refs = sorted({f"{e['document']} p.{e['page']}" if e["page"] else e["document"] for e in f["evidence"]})
        out.append(f"- **{f['title']}** ({f['severity']}): {f['detail']} Source: {'; '.join(refs)}")
    for title, query in SECTIONS.items():
        out += ["", f"## {title}", ""]
        for s in service.search(db, company.id, query, k=2):
            excerpt = " ".join(s["text"].split())[:500]
            out += [f"> {excerpt}", "", f"Source: {s['document']}, page {s['page']}", ""]
    if a["warnings"]:
        out += ["## Data warnings", ""] + [f"- {w}" for w in a["warnings"]]
    out += ["", "_Automated screening, not investment advice. Check figures against the cited pages._"]
    return "\n".join(out)
