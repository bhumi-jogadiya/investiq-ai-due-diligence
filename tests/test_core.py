import pandas as pd
import pytest

from app import analysis
from app.llm import invalid_citations
from app.metrics import extract_metrics, header_years, split_row
from app.retrieval import HybridIndex


def test_header_formats():
    assert header_years("Particulars FY2025 FY2024") == [2025, 2024]
    assert header_years("Particulars Note 2024-25 2023-24") == [2025, 2024]
    assert header_years("As at 31 March 2025 31 March 2024") == [2025, 2024]
    assert header_years("We expect strong demand to continue between FY2025 and FY2027 across all markets") == []


def test_row_with_note_number_negative_and_blank():
    assert split_row("Revenue from operations 21 1,720 (600)", 2) == ("revenue from operations", [1720.0, -600.0])
    assert split_row("Borrowings - 40", 2) == ("borrowings", [None, 40.0])


def test_units_converted_to_crore_and_debt_summed():
    page = "Rs. in lakh\nParticulars FY2025 FY2024\nBorrowings 500 300\nBorrowings 200 100"
    got = {(f.name, f.year): f.value for f in extract_metrics([page])}
    assert got == {("total_debt", 2025): 7.0, ("total_debt", 2024): 4.0}


def test_consolidated_beats_standalone_and_override_beats_both():
    base = {"name": "revenue", "year": 2025, "page": 1, "report_year": 2025, "unit_assumed": False, "document": "d"}
    rows = [{**base, "value": 100, "basis": "consolidated"}, {**base, "value": 80, "basis": "standalone"}]
    assert analysis.select_values(rows, [])[0][("revenue", 2025)]["value"] == 100
    fixed = analysis.select_values(rows, [{"name": "revenue", "year": 2025, "value": 101}])[0]
    assert fixed[("revenue", 2025)]["value"] == 101


def frame(**values):
    chosen = {(name, 2024 + i): {"value": v} for name, series in values.items()
              for i, v in enumerate(series) if v is not None}
    return analysis.to_frame(chosen)


def test_flags():
    df = frame(revenue=[600, 720], net_profit=[55, 48], total_debt=[150, 220])
    assert {f["title"] for f in analysis.risk_flags(df)} == {"Debt rising quickly", "Net margin declining"}


def test_missing_data_gives_no_flags_and_no_growth():
    df = frame(revenue=[600, None])
    assert analysis.risk_flags(df) == []
    assert pd.isna(analysis.ratios(df).debt_to_equity.iloc[0])


def test_cagr():
    assert analysis.cagr(pd.Series([100, 121], index=[2023, 2025])) == pytest.approx(10)
    assert analysis.cagr(pd.Series([-5, 10], index=[2024, 2025])) is None


def test_search_finds_relevant_text():
    index = HybridIndex(["We will build a new factory to expand capacity.",
                         "Steel price volatility is a key risk.",
                         "The board met six times during the year."])
    assert index.search("steel price risk", k=1) == [1]
    assert index.search("zzzz", k=3) == []


def test_citation_check():
    assert invalid_citations("Grew [1] and fell [7], see [1, 2] [calc]", 3) == [7]
