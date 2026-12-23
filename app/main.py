"""FastAPI backend. Run: uvicorn app.main:app --reload  (docs at /docs)"""
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, UploadFile
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import analysis, config, service
from .db import Company, Override, SessionLocal, init_db
from .metrics import ALIASES
from .report import build_report


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(title="InvestiQ", version="1.0", lifespan=lifespan)


def get_db():
    with SessionLocal() as db:
        yield db


def get_company(company_id: int, db=Depends(get_db)) -> Company:
    company = db.get(Company, company_id)
    if not company:
        raise HTTPException(404, "Company not found")
    return company


class CompanyIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)


class Question(BaseModel):
    question: str = Field(min_length=3, max_length=1000)


class Correction(BaseModel):
    name: str
    year: int = Field(ge=1990, le=2100)
    value: float = Field(allow_inf_nan=False)


@app.post("/companies", status_code=201)
def create_company(body: CompanyIn, db=Depends(get_db)):
    company = Company(name=body.name.strip())
    db.add(company)
    try:
        db.commit()
    except IntegrityError:
        raise HTTPException(409, "A company with this name already exists")
    return {"id": company.id, "name": company.name}


@app.get("/companies")
def list_companies(db=Depends(get_db)):
    return [{"id": c.id, "name": c.name, "documents": [d.filename for d in c.documents],
             "pages": [d.pages for d in c.documents]}
            for c in db.scalars(select(Company).order_by(Company.name))]


@app.delete("/companies/{company_id}", status_code=204)
def delete_company(company=Depends(get_company), db=Depends(get_db)):
    db.delete(db.merge(company))
    db.commit()


@app.post("/companies/{company_id}/documents", status_code=201)
def upload(file: UploadFile, company=Depends(get_company), db=Depends(get_db)):
    limit = config.MAX_UPLOAD_MB * 1024 * 1024
    data = file.file.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, f"File is larger than {config.MAX_UPLOAD_MB} MB")
    if not data.startswith(b"%PDF"):
        raise HTTPException(415, "Only PDF files are accepted")
    try:
        return service.add_document(db, company, (file.filename or "document.pdf")[-300:], data)
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    except Exception:
        raise HTTPException(422, "The PDF could not be read")


@app.get("/companies/{company_id}/analysis")
def get_analysis(company=Depends(get_company), db=Depends(get_db)):
    return service.analyse(db, company.id)


@app.put("/companies/{company_id}/metrics")
def correct_metric(body: Correction, company=Depends(get_company), db=Depends(get_db)):
    if body.name not in ALIASES:
        raise HTTPException(422, f"Unknown metric. Choose from {sorted(ALIASES)}")
    row = db.scalar(select(Override).where(Override.company_id == company.id,
                                           Override.name == body.name, Override.year == body.year))
    if row:
        row.value = body.value
    else:
        db.add(Override(company_id=company.id, **body.model_dump()))
    db.commit()
    return {"saved": True}


@app.post("/companies/{company_id}/ask")
def ask(body: Question, company=Depends(get_company), db=Depends(get_db)):
    return service.ask(db, company.id, body.question)


@app.get("/companies/{company_id}/report", response_class=PlainTextResponse)
def report(company=Depends(get_company), db=Depends(get_db)):
    return build_report(db, company)


@app.get("/compare")
def compare(a: int, b: int, db=Depends(get_db)):
    first, second = get_company(a, db), get_company(b, db)
    try:
        result = analysis.compare(service.financials(db, a)[0], service.financials(db, b)[0])
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    result["names"] = [first.name, second.name]
    result["flags"] = [[f["title"] for f in service.analyse(db, i)["flags"]] for i in (a, b)]
    return result
