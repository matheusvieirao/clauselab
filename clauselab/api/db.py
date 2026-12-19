"""SQLite persistence for ClauseLab reviews, candidates, evidence and decisions."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import (
    JSON,
    Boolean,
    Engine,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship, sessionmaker


def now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds").replace("+00:00", "Z")


class Base(DeclarativeBase):
    pass


class Review(Base):
    __tablename__ = "reviews"

    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    document_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    title: Mapped[str | None] = mapped_column(String(500), nullable=True)
    source: Mapped[str] = mapped_column(String(20))  # cuad | text
    text: Mapped[str] = mapped_column(Text)
    text_sha256: Mapped[str] = mapped_column(String(64))
    text_length: Mapped[int] = mapped_column(Integer)
    predictor: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[str] = mapped_column(String(32), default=now_iso)

    candidates: Mapped[list[Candidate]] = relationship(
        back_populates="review",
        cascade="all, delete-orphan",
        order_by="Candidate.id",
    )
    decisions: Mapped[list[Decision]] = relationship(
        back_populates="review",
        cascade="all, delete-orphan",
        order_by="Decision.id",
    )


class Candidate(Base):
    __tablename__ = "candidates"
    __table_args__ = (
        UniqueConstraint("review_id", "category_id", name="uq_candidate_review_category"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"), index=True)
    category_id: Mapped[str] = mapped_column(String(60))
    present: Mapped[bool] = mapped_column(Boolean)
    abstain: Mapped[bool] = mapped_column(Boolean, default=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    rationale: Mapped[str | None] = mapped_column(Text, nullable=True)
    meta: Mapped[dict[str, Any]] = mapped_column("metadata_json", JSON, default=dict)
    created_at: Mapped[str] = mapped_column(String(32), default=now_iso)

    review: Mapped[Review] = relationship(back_populates="candidates")
    evidence: Mapped[list[EvidenceRow]] = relationship(
        back_populates="candidate",
        cascade="all, delete-orphan",
        order_by="EvidenceRow.start",
    )


class EvidenceRow(Base):
    __tablename__ = "evidence_spans"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    candidate_id: Mapped[int] = mapped_column(
        ForeignKey("candidates.id", ondelete="CASCADE"), index=True
    )
    quote: Mapped[str] = mapped_column(Text)
    start: Mapped[int] = mapped_column(Integer)
    end: Mapped[int] = mapped_column(Integer)
    confidence: Mapped[float] = mapped_column(Float)

    candidate: Mapped[Candidate] = relationship(back_populates="evidence")


class Decision(Base):
    __tablename__ = "decisions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    review_id: Mapped[str] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"), index=True)
    category_id: Mapped[str] = mapped_column(String(60))
    decision: Mapped[str] = mapped_column(String(16))  # confirm | reject
    reason: Mapped[str] = mapped_column(String(500))
    candidate_snapshot: Mapped[dict[str, Any]] = mapped_column(JSON)
    created_at: Mapped[str] = mapped_column(String(32), default=now_iso)

    review: Mapped[Review] = relationship(back_populates="decisions")


def make_engine(db_path: str | Path) -> Engine:
    """Create a SQLite engine; ensure the parent directory exists."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        "sqlite+pysqlite:///" + path.as_posix(),
        connect_args={"check_same_thread": False},
        future=True,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, connection_record):  # noqa: ANN001
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    return engine


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def session_factory(engine: Engine) -> sessionmaker:
    return sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
