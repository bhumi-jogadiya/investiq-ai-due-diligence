"""Dashboard. Run after the API: streamlit run ui/streamlit_app.py"""
import os
from html import escape

import httpx
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

API = os.getenv("API_URL", "http://127.0.0.1:8000")
st.set_page_config(page_title="InvestiQ", page_icon="📊", layout="wide")

st.markdown("""<style>
.block-container {padding-top: 3.5rem; max-width: 1250px;}
.hero {background: linear-gradient(120deg, #0F1B33, #1E3A6E); color: #fff; border-radius: 14px;
       padding: 22px 26px; margin-bottom: 8px;}
.hero h1 {color: #fff; font-size: 2rem; font-weight: 800; letter-spacing: -.02em; margin: 0; padding: 0;}
.hero p {color: #CBD5E1; margin: 6px 0 0; font-size: .95rem;}
[data-testid="stSidebar"] .muted {color: #94A3B8;}
button[data-baseweb="tab"] p, [data-testid="stTab"] p {font-size: 1.02rem; font-weight: 600;}
[data-testid="stPlotlyChart"] {background: #fff; border: 1px solid #CBD5E1; border-radius: 12px; overflow: hidden;
                               padding: 4px;}
[data-testid="stForm"], [data-testid="stExpander"] details {border-radius: 12px;}
.block-container [data-testid="stForm"], .block-container [data-testid="stExpander"] details {background: #fff;}
.brand {font-size: 1.5rem; font-weight: 700; line-height: 1.2;}
.muted {color: #64748B; font-size: .85rem;}
.card {background: #fff; border: 1px solid #CBD5E1; border-radius: 12px; padding: 16px 18px;
       margin-bottom: 12px; box-shadow: 0 4px 12px rgba(15,23,42,.08);}
.kpi {font-size: 1.7rem; font-weight: 700; margin-right: 8px;}
.badge {display: inline-block; border-radius: 999px; padding: 2px 10px; font-size: .75rem; font-weight: 600;}
.good {background: #DCFCE7; color: #166534;}  .bad {background: #FEE2E2; color: #991B1B;}
.warn {background: #FEF3C7; color: #92400E;}  .flat {background: #F1F5F9; color: #475569;}
.file {padding: 6px 0; font-size: .88rem;}
table.grid {width: 100%; border-collapse: collapse; font-size: .88rem; margin-top: 8px;}
table.grid th, table.grid td {border-bottom: 1px solid #E2E8F0; padding: 8px 10px; text-align: left;}
table.grid th {background: #F8FAFC; color: #475569;}
details.card summary {cursor: pointer; font-weight: 600;}
.banner {border-radius: 12px; padding: 14px 18px; margin-bottom: 14px; font-weight: 600;}
</style>""", unsafe_allow_html=True)


def html(text):
    st.markdown(text, unsafe_allow_html=True)


def call(method, path, **kwargs):
    try:
        r = httpx.request(method, API + path, timeout=300, **kwargs)
    except httpx.HTTPError:
        st.error(f"Cannot reach the API at {API}. Start it with: uvicorn app.main:app")
        st.stop()
    if r.is_error:
        try:
            st.error(r.json().get("detail", r.text))
        except ValueError:
            st.error(r.text)
        return None
    if r.status_code == 204:
        return True
    return r.json() if "json" in r.headers.get("content-type", "") else r.text


def money(v):
    return "not found" if v is None or pd.isna(v) else f"₹{v:,.0f} Cr"


def badge(text, tone):
    return f'<span class="badge {tone}">{escape(text)}</span>'


def table(headers, rows):
    """Cells must already be HTML-safe."""
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>" for row in rows)
    return f'<table class="grid"><tr>{head}</tr>{body}</table>'


def style(fig, height, title):
    fig.update_layout(height=height, title=title, margin=dict(l=55, r=25, t=50, b=45),
                      paper_bgcolor="white", plot_bgcolor="white", legend=dict(orientation="h", y=-0.15))
    fig.update_yaxes(gridcolor="#E2E8F0", automargin=True)
    fig.update_xaxes(automargin=True)
    return fig


companies = call("GET", "/companies") or []

with st.sidebar:
    html('<div class="brand">📊 InvestiQ</div><div class="muted">AI Due Diligence Copilot</div>')
    st.divider()
    # Select a just-added company (must be set before the selectbox is drawn).
    if "next_cid" in st.session_state:
        st.session_state.cid = st.session_state.pop("next_cid")
    with st.expander("➕ Add a new company", expanded=True):
        with st.form("new", clear_on_submit=True, border=False):
            name = st.text_input("Company name", placeholder="e.g. Tata Motors")
            if st.form_submit_button("Add company", type="primary", width="stretch") and name.strip():
                created = call("POST", "/companies", json={"name": name})
                if created:
                    st.session_state.next_cid = created["id"]
                    st.rerun()
    company = None
    if companies:
        by_id = {c["id"]: c for c in companies}
        if st.session_state.get("cid") not in by_id:
            st.session_state.pop("cid", None)
        chosen = st.selectbox("Selected company", list(by_id), format_func=lambda i: by_id[i]["name"], key="cid")
        company = by_id[chosen]
    if company:
        cid = company["id"]
        files = st.file_uploader("Annual reports (PDF)", type="pdf", accept_multiple_files=True, key=f"up{cid}")
        if st.button("Process files", type="primary", disabled=not files, width="stretch"):
            ok = True
            for f in files:
                with st.spinner(f"Reading {f.name}"):
                    res = call("POST", f"/companies/{cid}/documents",
                               files={"file": (f.name, f.getvalue(), "application/pdf")})
                ok = ok and bool(res)
            if ok:
                st.rerun()
        pages = company.get("pages") or [None] * len(company["documents"])
        for doc, n in zip(company["documents"], pages):
            count = f" · {n} pages" if n else ""
            html(f'<div class="file">✅ {escape(doc)}<div class="muted">Indexed{count}</div></div>')
    st.divider()
    html('<div class="muted">Search: BM25 + FAISS hybrid</div>')

if not company:
    html('<div class="hero"><h1>InvestiQ: AI Due Diligence Copilot</h1></div>')
    st.info("Add a company in the sidebar to begin.")
    st.stop()

data = call("GET", f"/companies/{cid}/analysis") or {"metrics": [], "ratios": [], "flags": [], "warnings": []}
flags = data["flags"]
html(f'<div class="hero"><h1>InvestiQ: AI Due Diligence Copilot</h1><p>Target: <b>{escape(company["name"])}</b> · '
     f'{len(company["documents"])} files indexed · {len(flags)} warning signs</p></div>')

performance, risks, ask_tab, compare_tab, report_tab = st.tabs(
    ["📈 Performance", f"⚠️ Risks ({len(flags)})", "💬 Ask", "⇄ Compare", "📄 Report"])

with performance:
    if not data["metrics"]:
        st.info("Next step: in the sidebar, upload this company's annual report PDFs and click **Process files**.")
    else:
        df = pd.DataFrame(data["metrics"]).set_index("year")
        rat = pd.DataFrame(data["ratios"]).set_index("year")
        year = int(df.index[-1])
        labels = [f"FY{y}" for y in df.index]

        def change(series, higher_is_good):
            """Year-on-year change badge. Nothing is shown if the previous year is missing or not positive."""
            now, before = series.get(year), series.get(year - 1)
            if now is None or before is None or pd.isna(now) or pd.isna(before) or before <= 0:
                return badge("no prior year", "flat")
            pct = (now - before) / before * 100
            tone = "flat" if pct == 0 else "good" if (pct > 0) == higher_is_good else "bad"
            return badge(f"{pct:+.1f}% YoY", tone)

        margin, before = rat.net_margin_pct.get(year), rat.net_margin_pct.get(year - 1)
        margin_badge = badge("no prior year", "flat")
        if pd.notna(margin) and before is not None and pd.notna(before):
            margin_badge = badge(f"{margin - before:+.1f} points", "good" if margin >= before else "warn")
        cards = [("Revenue", money(df.revenue.get(year)), change(df.revenue, True)),
                 ("Net profit", money(df.net_profit.get(year)), change(df.net_profit, True)),
                 ("Total debt", money(df.total_debt.get(year)), change(df.total_debt, False)),
                 ("Net profit margin", "not found" if pd.isna(margin) else f"{margin:.1f}%", margin_badge)]
        for col, (label, value, tag) in zip(st.columns(4), cards):
            with col:
                html(f'<div class="card" style="min-height:128px"><div class="muted">{label} (FY{year})</div>'
                     f'<span class="kpi">{value}</span>{tag}</div>')

        fig = go.Figure()
        for key, label, colour in [("revenue", "Revenue", "#2563EB"), ("net_profit", "Net profit", "#14B8A6"),
                                   ("operating_cash_flow", "Operating cash flow", "#BFDBFE")]:
            fig.add_bar(x=labels, y=df[key], name=label, marker_color=colour)
        fig.add_scatter(x=labels, y=df.total_debt, name="Total debt", mode="lines+markers+text",
                        line=dict(color="#EF4444", width=3), textposition="top center",
                        text=["" if pd.isna(v) else f"₹{v:,.0f}" for v in df.total_debt])
        st.plotly_chart(style(fig, 380, "Multi-year financials (₹ crore)"), theme=None)

        def trend(series, title, suffix, colour):
            line = go.Figure(go.Scatter(
                x=labels, y=series, mode="lines+markers+text", line=dict(color=colour), textposition="top center",
                text=["" if pd.isna(v) else f"{v:.2f}".rstrip("0").rstrip(".") + suffix for v in series]))
            line.update_traces(cliponaxis=False)
            line.update_yaxes(visible=False, rangemode="tozero")
            if series.notna().any() and series.min() >= 0 and series.max() > 0:
                line.update_yaxes(range=[0, series.max() * 1.25])
            return style(line, 260, title)

        left, right = st.columns(2)
        left.plotly_chart(trend(rat.net_margin_pct, "Net margin %", "%", "#2563EB"), theme=None)
        right.plotly_chart(trend(rat.debt_to_equity, "Debt to equity (flag above 1.5x)", "x", "#F59E0B"), theme=None)

        with st.expander("All extracted values and ratios"):
            st.dataframe(df.T.rename(columns=lambda y: f"FY{y}"))
            st.dataframe(rat.T.rename(columns=lambda y: f"FY{y}"))
        with st.expander("Where each number came from"):
            st.dataframe(pd.DataFrame(data["sources"]), hide_index=True)
        with st.expander("Correct a value"):
            with st.form("fix"):
                metric = st.selectbox("Metric", list(df.columns))
                fix_year = st.number_input("Fiscal year", 1990, 2100, year)
                value = st.number_input("Value (₹ crore)", value=0.0)
                if st.form_submit_button("Save"):
                    if call("PUT", f"/companies/{cid}/metrics",
                            json={"name": metric, "year": fix_year, "value": value}):
                        st.rerun()

with risks:
    for w in data["warnings"]:
        st.warning(w)
    if flags:
        high = sum(f["severity"] == "high" for f in flags)
        html(f'<div class="banner bad">⚠️ {high} high and {len(flags) - high} medium risk signals for '
             f'{escape(company["name"])}</div>')
    elif data["metrics"]:
        st.success("No rule was triggered. This does not prove there is no risk.")
    for f in flags:
        rows = [[escape(e["metric"].replace("_", " ").capitalize()), f"FY{e['year']}", money(e["value"]),
                 escape(e["document"]), f"Page {e['page']}" if e["page"] else "Manual"] for e in f["evidence"]]
        tone = "bad" if f["severity"] == "high" else "warn"
        opened = " open" if f["severity"] == "high" else ""
        html(f'<details class="card"{opened}><summary>{badge(f["severity"].upper() + " RISK", tone)} '
             f'{escape(f["title"])}</summary><div class="muted">{escape(f["detail"])}</div>'
             f'{table(["Metric", "Fiscal year", "Value", "Source document", "Page"], rows)}</details>')

with ask_tab:
    st.markdown("**Suggested questions**")
    prompts = ["Is the company's debt increasing?", "What does management say about future expansion?",
               "What are the major financial risks?"]
    picked = None
    for col, text in zip(st.columns(3), prompts):
        if col.button(text, width="stretch"):
            picked = text
    with st.form("ask"):
        typed = st.text_input("Your question", placeholder="Ask about the uploaded reports")
        if st.form_submit_button("Ask Copilot", type="primary") and typed.strip():
            picked = typed
    if picked:
        with st.spinner("Searching the reports"):
            res = call("POST", f"/companies/{cid}/ask", json={"question": picked})
        if res:
            st.session_state[f"answer{cid}"] = (picked, res)
    if f"answer{cid}" in st.session_state:
        question, res = st.session_state[f"answer{cid}"]
        with st.chat_message("user"):
            st.text(question)
        with st.chat_message("assistant"):
            written = res["mode"] == "gemini"
            html(badge("Written by Gemini" if written else "Matching passages, no AI answer",
                       "good" if written else "flat") + " " + badge(f"{len(res['sources'])} sources", "flat"))
            for w in res["warnings"]:
                st.warning(w)
            if written:
                st.markdown(res["answer"].replace("$", "\\$"))
        st.markdown("**Retrieved sources**")
        for i, s in enumerate(res["sources"], 1):
            with st.expander(f"[{i}] {s['document']} · page {s['page']}", expanded=i == 1):
                st.text(s["text"])

with compare_tab:
    others = [c for c in companies if c["id"] != cid]
    if not others:
        st.info("Add a second company to compare.")
    else:
        other = st.selectbox("Compare with", others, format_func=lambda c: c["name"])
        res = call("GET", "/compare", params={"a": cid, "b": other["id"]})
        if res:
            st.caption(f"Fiscal year FY{res['year']}. Money in ₹ crore.")
            # (key, label, is money, which direction is better: 1 higher, -1 lower, 0 neither)
            spec = [("revenue", "Revenue", True, 1), ("total_expenses", "Total expenses", True, 0),
                    ("finance_cost", "Finance cost", True, -1), ("net_profit", "Net profit", True, 1),
                    ("total_debt", "Total debt", True, -1), ("total_equity", "Total equity", True, 0),
                    ("trade_receivables", "Trade receivables", True, 0),
                    ("net_margin_pct", "Net margin %", False, 1), ("debt_to_equity", "Debt to equity", False, -1),
                    ("interest_coverage", "Interest cover", False, 1)]
            rows = []
            for key, label, is_money, better in spec:
                a, b = res["a"].get(key), res["b"].get(key)
                cells = [money(v) if is_money else "not found" if v is None else f"{v:.2f}" for v in (a, b)]
                note = badge("not available", "flat")
                if a is not None and b is not None:
                    gap = a - b
                    tone = "flat" if not better or gap == 0 else "good" if (gap > 0) == (better > 0) else "bad"
                    if is_money and b > 0:
                        text = f"{gap / b * 100:+.1f}%"
                    else:
                        text = f"{gap:+.2f}"
                    note = badge(text, tone)
                rows.append([label, *cells, note])
            first, second = res["names"]
            html(f'<div class="card">{table(["Metric", first, second, "Difference"], rows)}</div>')
            for col, name, found in zip(st.columns(2), res["names"], res["flags"]):
                items = "".join(f"<li>{escape(t)}</li>" for t in found) or "<li>No rule triggered</li>"
                with col:
                    html(f'<div class="card {"warn" if found else "good"}"><b>{escape(name)}: {len(found)} '
                         f'warning signs</b><ul>{items}</ul></div>')

with report_tab:
    text = call("GET", f"/companies/{cid}/report")
    if text:
        st.download_button("⬇ Download report (.md)", text, "due_diligence_report.md", type="primary")
        with st.container(border=True):
            st.markdown(text.replace("$", "\\$"))
