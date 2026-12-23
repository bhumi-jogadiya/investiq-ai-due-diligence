"""Database tables. Works on SQLite (default) and PostgreSQL."""
from sqlalchemy import ForeignKey, String, Text, UniqueConstraint, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker

from . import config


class Base(DeclarativeBase):
    pass


class Company(Base):
    __tablename__ = "companies"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True)
    documents: Mapped[list["Document"]] = relationship(cascade="all, delete-orphan")
    overrides: Mapped[list["Override"]] = relationship(cascade="all, delete-orphan")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (UniqueConstraint("company_id", "sha256"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    filename: Mapped[str] = mapped_column(String(300))
    sha256: Mapped[str] = mapped_column(String(64))
    pages: Mapped[int]
    chunks: Mapped[list["Chunk"]] = relationship(cascade="all, delete-orphan")
    metrics: Mapped[list["Metric"]] = relationship(cascade="all, delete-orphan")


class Chunk(Base):
    __tablename__ = "chunks"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    page: Mapped[int]
    text: Mapped[str] = mapped_column(Text)


class Metric(Base):
    """One value found in one document. All money values are in Rs crore."""
    __tablename__ = "metrics"
    id: Mapped[int] = mapped_column(primary_key=True)
    document_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), index=True)
    name: Mapped[str] = mapped_column(String(50))
    year: Mapped[int]
    value: Mapped[float]
    page: Mapped[int]
    basis: Mapped[str] = mapped_column(String(20))       # consolidated / standalone / unspecified
    report_year: Mapped[int]                              # latest year column in that statement
    unit_assumed: Mapped[bool]


class Override(Base):
    """A value the analyst corrected by hand. Always wins over extraction."""
    __tablename__ = "overrides"
    __table_args__ = (UniqueConstraint("company_id", "name", "year"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"))
    name: Mapped[str] = mapped_column(String(50))
    year: Mapped[int]
    value: Mapped[float]


connect_args = {"check_same_thread": False} if config.DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(config.DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(engine, expire_on_commit=False)


def init_db() -> None:
    Base.metadata.create_all(engine)
