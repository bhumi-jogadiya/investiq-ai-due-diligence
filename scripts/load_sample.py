"""Load the sample companies into the database (run make_sample_data.py first)."""
from pathlib import Path

from sqlalchemy import select

from app import service
from app.db import Company, SessionLocal, init_db

NAMES = {"aarav_motors": "Aarav Motors (fictional)", "nilgiri_auto": "Nilgiri Auto (fictional)"}

init_db()
with SessionLocal() as db:
    for key, name in NAMES.items():
        company = db.scalar(select(Company).where(Company.name == name))
        if not company:
            company = Company(name=name)
            db.add(company)
            db.commit()
        for pdf in sorted(Path("sample_data", key).glob("*.pdf")):
            try:
                print(pdf.name, service.add_document(db, company, pdf.name, pdf.read_bytes()))
            except ValueError as exc:
                print(pdf.name, "skipped:", exc)
