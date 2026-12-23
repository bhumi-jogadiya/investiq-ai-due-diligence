# InvestiQ: AI Due Diligence Copilot

Upload annual reports (text PDFs), get extracted financials, ratios, warning signs,
cited answers, a company comparison and a due diligence report.
The sample companies are fictional.

## Run (Python 3.13 tested)

    python -m venv .venv
    source .venv/bin/activate          # Windows: .venv\Scripts\activate
    pip install -r requirements.txt
    cp .env.example .env               # Windows: copy .env.example .env
    python scripts/make_sample_data.py
    python -m scripts.load_sample
    uvicorn app.main:app               # terminal 1, API docs at http://127.0.0.1:8000/docs
    streamlit run ui/streamlit_app.py  # terminal 2 (activate .venv here too)

Add GEMINI_API_KEY to .env for written answers. Without it, the Ask tab shows matching passages.
The first question downloads the embedding and reranker models.

## Test and measure

    pytest
    python -m scripts.evaluate

## PostgreSQL (optional; SQLite is the default)

    docker compose up -d
    # then set DATABASE_URL in .env (see .env.example)
## Screenshots

### Performance
![Performance](screenshots/dashboard.png)

### Risk detection
![Risks](screenshots/risks.png)

### Ask questions
![Ask](screenshots/ask.png)

### Company comparison
![Compare](screenshots/compare.png)
## Limits

- No OCR: scanned PDFs are rejected.
- Extraction is rule based and expects year columns and common line item names.
- No login. Keep it on your own computer.
