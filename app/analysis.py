"""Ratios, risk rules and company comparison. Plain arithmetic with Pandas/NumPy."""
import numpy as np
import pandas as pd

from .metrics import ALIASES

BASIS_RANK = {"consolidated": 2, "unspecified": 1, "standalone": 0}


def select_values(candidates: list[dict], overrides: list[dict]) -> tuple[dict, list[str]]:
    """Pick one value per (metric, year).

    Manual override first, then consolidated over standalone, then the newest
    report (it carries restated figures). Disagreements are reported, not hidden.
    """
    chosen, warnings = {}, []
    ordered = sorted(candidates, key=lambda c: (BASIS_RANK[c["basis"]], c["report_year"], -c["page"]))
    for c in ordered:
        key = (c["name"], c["year"])
        previous = chosen.get(key)
        if previous and previous["basis"] == c["basis"] and not np.isclose(previous["value"], c["value"], rtol=0.005):
            warnings.append(f"{c['name']} for FY{c['year']} differs between sources: {previous['value']:g} "
                            f"({previous['document']} p.{previous['page']}) vs {c['value']:g} "
                            f"({c['document']} p.{c['page']}). Using the latter.")
        chosen[key] = c
    if any(c["unit_assumed"] for c in chosen.values()):
        warnings.append("Some pages did not state a unit; those values are assumed to be in Rs crore.")
    for o in overrides:
        chosen[(o["name"], o["year"])] = {**o, "document": "manual correction", "page": None}
    return chosen, warnings


def to_frame(chosen: dict) -> pd.DataFrame:
    """Rows = fiscal years, columns = metrics. Missing values stay NaN."""
    years = sorted({year for _, year in chosen})
    return pd.DataFrame(
        {name: [chosen.get((name, y), {}).get("value", np.nan) for y in years] for name in ALIASES},
        index=pd.Index(years, name="year"), dtype=float)


def _divide(a: pd.Series, b: pd.Series) -> pd.Series:
    return a / b.where(b > 0)      # a ratio over zero or negative is not meaningful


def _growth(s: pd.Series) -> pd.Series:
    # Reindex so a missing year gives NaN instead of a two-year change labelled as one.
    if s.empty:
        return s
    full = s.reindex(range(s.index.min(), s.index.max() + 1))
    previous = full.shift(1)
    return ((full - previous) / previous.where(previous > 0) * 100).reindex(s.index)


def ratios(df: pd.DataFrame) -> pd.DataFrame:
    return pd.DataFrame({
        "revenue_growth_pct": _growth(df.revenue),
        "profit_growth_pct": _growth(df.net_profit),
        "net_margin_pct": _divide(df.net_profit, df.revenue) * 100,
        "debt_to_equity": _divide(df.total_debt, df.total_equity),
        "interest_coverage": _divide(df.profit_before_tax + df.finance_cost, df.finance_cost),
        "current_ratio": _divide(df.current_assets, df.current_liabilities),
        "free_cash_flow": df.operating_cash_flow - df.capex,
        "cash_conversion": _divide(df.operating_cash_flow, df.net_profit),
    })


def cagr(series: pd.Series) -> float | None:
    s = series.dropna()
    if len(s) < 2 or s.iloc[0] <= 0 or s.iloc[-1] <= 0:
        return None
    return float((np.power(s.iloc[-1] / s.iloc[0], 1 / (s.index[-1] - s.index[0])) - 1) * 100)


def risk_flags(df: pd.DataFrame) -> list[dict]:
    """Rules applied to the latest year against the year before. Thresholds are screening choices."""
    if df.empty:
        return []
    r = ratios(df)
    year = int(df.index.max())
    prev = year - 1
    flags = []

    def val(frame, col, y):
        v = frame[col].get(y, np.nan)
        return None if pd.isna(v) else float(v)

    def flag(severity, title, detail, metrics):
        flags.append({"severity": severity, "title": title, "detail": detail,
                      "evidence": [(m, y) for m in metrics for y in (prev, year) if val(df, m, y) is not None]})

    debt_g = val(df.assign(g=_growth(df.total_debt)), "g", year)
    if debt_g is not None and debt_g > 20:
        flag("high" if debt_g > 40 else "medium", "Debt rising quickly",
             f"Borrowings grew {debt_g:.1f}% in FY{year}.", ["total_debt"])
    margin, margin_prev = val(r, "net_margin_pct", year), val(r, "net_margin_pct", prev)
    if margin is not None and margin_prev is not None and margin_prev - margin > 1:
        flag("high" if margin_prev - margin > 3 else "medium", "Net margin declining",
             f"Net margin fell from {margin_prev:.1f}% to {margin:.1f}%.", ["net_profit", "revenue"])
    profit = val(df, "net_profit", year)
    if profit is not None and profit < 0:
        flag("high", "Loss-making", f"Net loss in FY{year}.", ["net_profit"])
    de = val(r, "debt_to_equity", year)
    if de is not None and de > 1.5:
        flag("high", "High leverage", f"Debt to equity is {de:.2f}.", ["total_debt", "total_equity"])
    equity = val(df, "total_equity", year)
    if equity is not None and equity <= 0:
        flag("high", "Negative net worth", "Total equity is zero or negative.", ["total_equity"])
    cover = val(r, "interest_coverage", year)
    if cover is not None and cover < 2.5:
        flag("high" if cover < 1.5 else "medium", "Weak interest cover",
             f"Operating profit covers finance costs {cover:.1f} times.", ["profit_before_tax", "finance_cost"])
    current = val(r, "current_ratio", year)
    if current is not None and current < 1:
        flag("medium", "Liquidity pressure", f"Current ratio is {current:.2f}.",
             ["current_assets", "current_liabilities"])
    ocf = val(df, "operating_cash_flow", year)
    if profit is not None and profit > 0 and ocf is not None and ocf < 0.8 * profit:
        flag("high" if ocf < 0 else "medium", "Profit not turning into cash",
             f"Operating cash flow is {ocf:g} against net profit of {profit:g} (Rs crore).",
             ["operating_cash_flow", "net_profit"])
    rec_g = val(df.assign(g=_growth(df.trade_receivables)), "g", year)
    rev_g = val(r, "revenue_growth_pct", year)
    if rec_g is not None and rev_g is not None and rec_g - rev_g > 10:
        flag("medium", "Receivables growing faster than sales",
             f"Receivables grew {rec_g:.1f}% while revenue grew {rev_g:.1f}%.", ["trade_receivables", "revenue"])
    return sorted(flags, key=lambda f: f["severity"] != "high")


def clean(frame: pd.DataFrame) -> list[dict]:
    """DataFrame to JSON-safe records (NaN becomes None)."""
    return [{"year": int(y), **{k: None if pd.isna(v) else round(float(v), 2) for k, v in row.items()}}
            for y, row in frame.iterrows()]


def compare(a: pd.DataFrame, b: pd.DataFrame) -> dict:
    """Compare in the latest year both companies have, so periods match."""
    common = sorted(set(a.index) & set(b.index))
    if not common:
        raise ValueError("The two companies have no fiscal year in common.")
    year = int(common[-1])
    rows = {}
    for label, df in (("a", a), ("b", b)):
        r = ratios(df)
        values = {**df.loc[year].to_dict(), **r.loc[year].to_dict()}
        values["revenue_cagr_pct"] = cagr(df.revenue.loc[common])
        rows[label] = {k: None if v is None or pd.isna(v) else round(float(v), 2) for k, v in values.items()}
    return {"year": year, "years_used": [int(y) for y in common], **rows}
