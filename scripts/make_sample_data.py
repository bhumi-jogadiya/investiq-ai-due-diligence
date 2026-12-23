"""Create annual report PDFs for two FICTIONAL companies, so the project runs with no real data."""
from pathlib import Path

import pymupdf

YEARS = [2022, 2023, 2024, 2025]
# revenue, expenses, finance cost, PBT, net profit, debt (non-current, current), equity,
# current assets, current liabilities, receivables, operating cash flow, capex
COMPANIES = {
    "aarav_motors": ("Aarav Motors Limited (fictional)", {
        2022: (430, 372, 7, 58, 42, 55, 30, 260, 170, 100, 52, 50, 30),
        2023: (500, 434, 9, 66, 50, 65, 35, 300, 190, 115, 60, 55, 45),
        2024: (600, 527, 14, 73, 55, 100, 50, 345, 230, 160, 82, 45, 70),
        2025: (720, 657, 26, 63, 48, 150, 70, 380, 270, 240, 125, 30, 95)}),
    "nilgiri_auto": ("Nilgiri Auto Limited (fictional)", {
        2022: (380, 338, 6, 42, 31, 40, 20, 250, 150, 90, 40, 38, 20),
        2023: (420, 370, 5, 50, 37, 35, 20, 280, 170, 95, 43, 46, 22),
        2024: (468, 410, 5, 58, 43, 30, 18, 315, 190, 100, 47, 52, 25),
        2025: (525, 458, 4, 67, 50, 25, 15, 355, 215, 110, 52, 61, 28)}),
}
TEXT = {
    "aarav_motors": {
        "outlook": "Management plans future expansion through a new electric vehicle assembly plant at Sanand, "
                   "expected to add capacity of 40,000 units. The company sees growth opportunities in electric "
                   "commercial vehicles and in exports to Southeast Asia.",
        "risks": "Key risks include volatility in steel and lithium prices, rising borrowing costs on debt taken "
                 "for the new plant, intense competition, and longer credit periods given to dealers."},
    "nilgiri_auto": {
        "outlook": "Management intends to grow through aftermarket services and a wider rural dealer network. "
                   "Expansion will be funded mainly from internal accruals.",
        "risks": "Key risks include dependence on rural demand and monsoon conditions, regulatory changes in "
                 "emission norms, and concentration of suppliers."},
}


def write_page(doc, title, lines, table=None):
    page = doc.new_page()
    page.insert_text((50, 60), title, fontsize=14, fontname="hebo")
    y = 90
    for line in lines:
        rect = pymupdf.Rect(50, y, 545, y + 80)
        page.insert_textbox(rect, line, fontsize=10)
        y += 70
    for row in table or []:
        page.insert_text((50, y), row[0], fontsize=10)
        for x, value in zip((380, 470), row[1:]):
            page.insert_text((x, y), str(value), fontsize=10)
        y += 18


def make_report(path: Path, name: str, key: str, data: dict, year: int):
    cur, prev = data[year], data[year - 1]
    head = ("Particulars", f"FY{year}", f"FY{year - 1}")
    unit = "Consolidated. Rs. in crore."

    def row(label, i):
        return (label, cur[i], prev[i])

    doc = pymupdf.open()
    write_page(doc, f"{name} - Annual Report FY{year}",
               ["This is made-up data created to demonstrate the InvestiQ project.",
                f"Revenue from operations for the year was Rs {cur[0]} crore."])
    write_page(doc, "Management Discussion and Analysis", [TEXT[key]["outlook"]])
    write_page(doc, "Risk Management", [TEXT[key]["risks"]])
    write_page(doc, "Statement of Profit and Loss", [unit],
               [head, row("Revenue from operations", 0), row("Total expenses", 1), row("Finance costs", 2),
                row("Profit before tax", 3), row("Profit for the year", 4)])
    write_page(doc, "Balance Sheet", [unit],
               [head, row("Total equity", 7), ("Non-current liabilities",), row("Borrowings", 5),
                ("Current liabilities",), row("Borrowings", 6), row("Total current liabilities", 9),
                row("Trade receivables", 10), row("Total current assets", 8)])
    write_page(doc, "Statement of Cash Flows", [unit],
               [head, row("Net cash from operating activities", 11),
                ("Purchase of property, plant and equipment", f"({cur[12]})", f"({prev[12]})")])
    doc.save(path)


def main(out: Path = Path("sample_data")):
    for key, (name, data) in COMPANIES.items():
        folder = out / key
        folder.mkdir(parents=True, exist_ok=True)
        for year in YEARS[1:]:
            make_report(folder / f"{key}_FY{year}.pdf", name, key, data, year)
    print(f"Sample reports written to {out}/")


if __name__ == "__main__":
    main()
