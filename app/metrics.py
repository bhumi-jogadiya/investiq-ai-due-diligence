"""Rule-based extraction of financial line items. No LLM: the same PDF always gives the same numbers."""
import re
from dataclasses import dataclass

# Exact (normalised) row labels. Order matters: the first label found wins.
ALIASES = {
    "revenue": ["revenue from operations", "total revenue from operations", "net sales", "revenue", "total revenue"],
    "total_expenses": ["total expenses"],
    "finance_cost": ["finance costs", "finance cost", "interest expense"],
    "profit_before_tax": ["profit before tax", "profit/(loss) before tax"],
    "net_profit": ["profit for the year", "profit/(loss) for the year", "net profit", "profit after tax",
                   "net profit for the year"],
    "total_debt": ["total borrowings", "total debt"],
    "total_equity": ["total equity"],
    "current_assets": ["total current assets"],
    "current_liabilities": ["total current liabilities"],
    "trade_receivables": ["trade receivables"],
    "operating_cash_flow": ["net cash from operating activities", "net cash generated from operating activities",
                            "net cash flow from operating activities",
                            "net cash flows from operating activities",
                            "net cash (used in)/from operating activities",
                            "net cash from/(used in) operating activities"],
    "capex": ["purchase of property, plant and equipment",
              "purchase of property, plant and equipment and intangible assets"],
}
# Summed when a balance sheet has no "total borrowings" row.
DEBT_PARTS = {"borrowings", "non-current borrowings", "current borrowings",
              "long-term borrowings", "short-term borrowings"}

TO_CRORE = {"crore": 1.0, "lakh": 0.01, "million": 0.1, "billion": 100.0, "thousand": 0.0001}
UNIT_RE = re.compile(r"(?:\bin\b|₹|\brs\.?|\binr\b)\s*\(?\s*(?:in\s+)?(crore|lakh|million|billion|thousand)s?\b", re.I)
YEAR_RE = re.compile(
    r"FY\s?(20\d{2})"                                            # FY2025
    r"|(20\d{2})\s?[-–]\s?(\d{2})\b"                             # 2024-25
    r"|(?:31(?:st)?\s+March|March\s+31)\s*,?\s*(20\d{2})"        # 31 March 2025
    r"|\b(20\d{2})\b", re.I)
NUMBER_RE = re.compile(r"^\(?-?\d[\d,]*(?:\.\d+)?\)?$")
BLANKS = {"-", "–", "—", "nil"}


@dataclass
class Found:
    name: str
    year: int
    value: float
    page: int
    basis: str
    report_year: int
    unit_assumed: bool


def header_years(line: str) -> list[int]:
    """Return the column years if this line looks like a table header, else []."""
    years = []
    for m in YEAR_RE.finditer(line):
        if m.group(1):
            years.append(int(m.group(1)))
        elif m.group(2):
            years.append(int(m.group(2)) + 1)
        else:
            years.append(int(m.group(4) or m.group(5)))
    if len(years) < 2 or len(set(years)) != len(years):
        return []
    leftover = YEAR_RE.sub(" ", line).split()
    return years if len(leftover) <= 7 else []      # longer lines are sentences, not headers


def to_number(token: str) -> float | None:
    if token.lower() in BLANKS:
        return None
    negative = token.startswith("(") and token.endswith(")")
    value = float(token.strip("()").replace(",", ""))
    return -value if negative else value


def split_row(line: str, columns: int) -> tuple[str, list] | None:
    """'Revenue from operations 21 720 600' -> ('revenue from operations', [720.0, 600.0])."""
    tokens = line.split()
    tail = []
    while tokens and (NUMBER_RE.match(tokens[-1]) or tokens[-1].lower() in BLANKS):
        tail.insert(0, tokens.pop())
    if len(tail) < columns or not tokens:
        return None
    values = [to_number(t) for t in tail[-columns:]]     # anything before is a note number
    label = " ".join(tokens).lower()
    label = re.sub(r"^(?:\(?[ivx]+\)|\(?[a-h]\)|\d+\.)\s*", "", label)   # "(a) ", "IV) ", "2. "
    return label.strip(" :*."), values


def extract_metrics(pages: list[str]) -> list[Found]:
    found: list[Found] = []
    for page_no, text in enumerate(pages, start=1):
        lower = text.lower()
        basis = ("consolidated" if "consolidated" in lower
                 else "standalone" if "standalone" in lower else "unspecified")
        unit = UNIT_RE.search(text)
        factor = TO_CRORE[unit.group(1).lower()] if unit else 1.0
        years: list[int] = []
        rows: dict[str, tuple[list, list[int]]] = {}
        debt: dict[int, float] = {}
        for line in text.split("\n"):
            header = header_years(line)
            if header:
                years = header
                continue
            if not years:
                continue
            row = split_row(line, len(years))
            if not row:
                continue
            label, values = row
            if label in DEBT_PARTS:
                for year, value in zip(years, values):
                    if value is not None:
                        debt[year] = debt.get(year, 0.0) + value
            else:
                rows.setdefault(label, (values, years))

        def add(name, year, value, report_year):
            found.append(Found(name, year, round(value * factor, 4), page_no, basis, report_year, unit is None))

        for name, aliases in ALIASES.items():
            label = next((a for a in aliases if a in rows), None)
            if label:
                values, cols = rows[label]
                for year, value in zip(cols, values):
                    if value is not None:
                        add(name, year, abs(value) if name == "capex" else value, max(cols))
            elif name == "total_debt" and debt:
                for year, value in debt.items():
                    add(name, year, value, max(debt))
    return found
