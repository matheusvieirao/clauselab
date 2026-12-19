"""FastAPI application for the ClauseLab review workflow.

Run locally:
    uvicorn clauselab.api.app:app --reload --port 8000
"""

from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func, select
from sqlalchemy import text as sql_text
from sqlalchemy.exc import SQLAlchemyError

from .. import __version__
from ..baseline import BaselinePredictor
from ..categories import Category, load_categories
from ..dataset import ContractRecord, load_raw_cuad, parse_contracts
from ..llm import LLMExtractor, adapter_from_env, default_cache, make_demo_fake_adapter
from ..paths import CONFIG_DIR, PROJECT_ROOT, load_dotenv_file
from .db import Candidate, Decision, EvidenceRow, Review, init_db, make_engine, session_factory
from .schemas import (
    MAX_TEXT_CHARS,
    CandidateOut,
    CategoriesOut,
    CategoryOut,
    DecisionCreateRequest,
    DecisionOut,
    EvidenceOut,
    HealthOut,
    ReviewCreateRequest,
    ReviewListOut,
    ReviewOut,
    ReviewSummaryOut,
    SamplesOut,
)

logger = logging.getLogger("clauselab.api")
REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
MAX_BODY_BYTES = 3_000_000


@dataclass
class AppSettings:
    db_path: Path
    data_dir: Path
    categories_path: Path
    samples_path: Path
    raw_path: Path
    cors_origins: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> AppSettings:
        load_dotenv_file()
        data_dir = Path(os.environ.get("CLAUSELAB_DATA_DIR") or PROJECT_ROOT / "data").expanduser()
        if not data_dir.is_absolute():
            data_dir = PROJECT_ROOT / data_dir
        db_raw = os.environ.get("CLAUSELAB_DB_PATH")
        db_path = Path(db_raw) if db_raw else data_dir / "clauselab.db"
        if not db_path.is_absolute():
            db_path = PROJECT_ROOT / db_path
        origins = tuple(
            item.strip()
            for item in os.environ.get("CLAUSELAB_CORS_ORIGINS", "").split(",")
            if item.strip()
        )
        return cls(
            db_path=db_path,
            data_dir=data_dir.resolve(),
            categories_path=CONFIG_DIR / "categories.json",
            samples_path=data_dir / "samples" / "demo_samples.json",
            raw_path=data_dir / "raw" / "CUADv1.json",
            cors_origins=origins,
        )


class DocumentLookupError(KeyError):
    pass


class DocumentLookup:
    """Lazy lookup of CUAD document text by the stable document_id in the manifest."""

    def __init__(self, raw_path: Path, categories: tuple[Category, ...]):
        self.raw_path = raw_path
        self.categories = categories
        self._records: dict[str, ContractRecord] | None = None
        self._lock = threading.Lock()

    def _load(self) -> dict[str, ContractRecord]:
        if self._records is None:
            with self._lock:
                if self._records is None:
                    if not self.raw_path.exists():
                        raise DocumentLookupError(
                            "CUAD raw data is not available. Run scripts/fetch_cuad.py to enable document_id lookup."
                        )
                    raw = load_raw_cuad(self.raw_path)
                    self._records = {
                        r.document_id: r for r in parse_contracts(raw, self.categories)
                    }
        return self._records

    def get(self, document_id: str) -> ContractRecord:
        try:
            records = self._load()
        except DocumentLookupError:
            raise
        except Exception as exc:  # corrupt/missing raw data
            raise DocumentLookupError(
                f"Could not load CUAD raw data: {type(exc).__name__}"
            ) from exc
        record = records.get(document_id)
        if record is None:
            raise DocumentLookupError("Unknown document_id")
        return record


def _load_samples(settings: AppSettings) -> SamplesOut:
    if not settings.samples_path.exists():
        return SamplesOut(count=0, source="No samples file present", items=[])
    raw = json.loads(settings.samples_path.read_text(encoding="utf-8"))
    return SamplesOut.model_validate(raw)


def _optional_float_env(name: str) -> float | None:
    raw = os.environ.get(name)
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        return None


def _decision_out(decision: Decision) -> DecisionOut:
    return DecisionOut(
        id=decision.id,
        category_id=decision.category_id,
        decision=decision.decision,
        reason=decision.reason,
        created_at=decision.created_at,
        candidate_snapshot=decision.candidate_snapshot,
    )


def _review_status(review: Review) -> str:
    if not review.decisions:
        return "new"
    decided = {d.category_id for d in review.decisions}
    if all(c.category_id in decided for c in review.candidates):
        return "reviewed"
    return "in_review"


def _candidate_out(
    candidate: Candidate, category_name: str, latest: Decision | None, count: int
) -> CandidateOut:
    return CandidateOut(
        id=candidate.id,
        category_id=candidate.category_id,
        category_name=category_name,
        present=candidate.present,
        abstain=candidate.abstain,
        confidence=candidate.confidence,
        rationale=candidate.rationale,
        evidence=[
            EvidenceOut(quote=e.quote, start=e.start, end=e.end, confidence=e.confidence)
            for e in candidate.evidence
        ],
        metadata=candidate.meta or {},
        latest_decision=_decision_out(latest) if latest is not None else None,
        decision_count=count,
    )


def _review_out(review: Review, categories: tuple[Category, ...]) -> ReviewOut:
    names = {c.id: c.name for c in categories}
    by_cat: dict[str, list[Decision]] = {}
    for decision in review.decisions:
        by_cat.setdefault(decision.category_id, []).append(decision)
    candidates = []
    for candidate in review.candidates:
        decs = by_cat.get(candidate.category_id, [])
        candidates.append(
            _candidate_out(
                candidate,
                names.get(candidate.category_id, candidate.category_id),
                decs[-1] if decs else None,
                len(decs),
            )
        )
    return ReviewOut(
        id=review.id,
        document_id=review.document_id,
        title=review.title,
        source=review.source,
        predictor=review.predictor,
        created_at=review.created_at,
        text=review.text,
        text_sha256=review.text_sha256,
        text_length=review.text_length,
        status=_review_status(review),
        candidates=candidates,
        decisions=[_decision_out(d) for d in review.decisions],
    )


def _review_summary(review: Review) -> ReviewSummaryOut:
    decided = {d.category_id for d in review.decisions}
    return ReviewSummaryOut(
        id=review.id,
        document_id=review.document_id,
        title=review.title,
        source=review.source,
        predictor=review.predictor,
        created_at=review.created_at,
        status=_review_status(review),
        candidate_count=len(review.candidates),
        decided_count=len(decided & {c.category_id for c in review.candidates}),
    )


def _predictions_for(
    predictor_name: str, text: str, categories: list[Category], baseline: BaselinePredictor
):
    if predictor_name == "baseline":
        return [baseline.predict(text, category) for category in categories]
    if predictor_name == "fake":
        extractor = LLMExtractor(make_demo_fake_adapter())
        return [extractor.extract(text, category) for category in categories]
    if predictor_name == "live":
        adapter = adapter_from_env()
        if adapter is None:
            raise HTTPException(
                status_code=409,
                detail="Live LLM predictor is not configured. Set CLAUSELAB_LLM_API_KEY and CLAUSELAB_LLM_MODEL.",
            )
        extractor = LLMExtractor(
            adapter,
            cache=default_cache(),
            input_usd_per_1m=_optional_float_env("CLAUSELAB_LLM_INPUT_USD_PER_1M"),
            output_usd_per_1m=_optional_float_env("CLAUSELAB_LLM_OUTPUT_USD_PER_1M"),
        )
        return [extractor.extract(text, category) for category in categories]
    raise HTTPException(status_code=422, detail="Unknown predictor")


def create_app(settings: AppSettings | None = None) -> FastAPI:
    settings = settings or AppSettings.from_env()
    categories = load_categories(settings.categories_path)
    by_id = {c.id: c for c in categories}
    engine = make_engine(settings.db_path)
    init_db(engine)
    SessionLocal = session_factory(engine)
    baseline = BaselinePredictor()
    lookup = DocumentLookup(settings.raw_path, categories)
    samples = _load_samples(settings)

    app = FastAPI(
        title="ClauseLab API",
        version=__version__,
        description="Evidence-first contract-clause review and evaluation harness. Research/portfolio demo; not legal advice.",
    )
    app.state.settings = settings
    app.state.categories = categories
    app.state.session_factory = SessionLocal
    app.state.engine = engine

    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_methods=["*"],
            allow_headers=["*"],
            expose_headers=["X-Request-ID"],
        )

    @app.middleware("http")
    async def request_id_and_access_log(request: Request, call_next):
        incoming = request.headers.get("x-request-id")
        request_id = (
            incoming if incoming and REQUEST_ID_RE.fullmatch(incoming) else uuid.uuid4().hex
        )
        request.state.request_id = request_id
        length_header = request.headers.get("content-length")
        if length_header and length_header.isdigit() and int(length_header) > MAX_BODY_BYTES:
            response: Any = JSONResponse(
                status_code=413,
                content={"detail": "Request body too large", "request_id": request_id},
            )
            response.headers["X-Request-ID"] = request_id
            return response
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:  # fail without echoing bodies or secrets
            logger.error(
                "unhandled_error request_id=%s error_type=%s", request_id, type(exc).__name__
            )
            response = JSONResponse(
                status_code=500,
                content={"detail": "Internal server error", "request_id": request_id},
            )
        response.headers["X-Request-ID"] = request_id
        logger.info(
            json.dumps(
                {
                    "event": "http_request",
                    "request_id": request_id,
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": round((time.perf_counter() - started) * 1000, 2),
                }
            )
        )
        return response

    @app.get("/healthz", response_model=HealthOut)
    def healthz():
        try:
            with engine.connect() as connection:
                connection.execute(sql_text("SELECT 1"))
        except SQLAlchemyError as exc:
            raise HTTPException(status_code=503, detail="Database unavailable") from exc
        return HealthOut(status="ok", database="ok")

    @app.get("/api/v1/health", response_model=HealthOut, include_in_schema=False)
    def api_health():
        return healthz()

    @app.get("/api/v1/categories", response_model=CategoriesOut)
    def get_categories():
        return CategoriesOut(
            count=len(categories),
            items=[
                CategoryOut(
                    id=c.id,
                    name=c.name,
                    cuad_label=c.cuad_label,
                    definition=c.definition,
                    answer_format=c.answer_format,
                )
                for c in categories
            ],
        )

    @app.get("/api/v1/samples", response_model=SamplesOut)
    def get_samples():
        return samples

    @app.post("/api/v1/reviews", response_model=ReviewOut, status_code=201)
    def create_review(payload: ReviewCreateRequest):
        if payload.categories is None:
            selected = list(categories)
        else:
            invalid = [cid for cid in payload.categories if cid not in by_id]
            if invalid:
                raise HTTPException(status_code=422, detail=f"Unknown category_id: {invalid[0]}")
            selected = [by_id[cid] for cid in payload.categories]

        if payload.document_id is not None:
            try:
                record = lookup.get(payload.document_id)
            except DocumentLookupError as exc:
                raise HTTPException(status_code=404, detail=str(exc)) from exc
            text = record.text
            title = payload.title or record.title
            document_id = record.document_id
            source = "cuad"
        else:
            assert payload.text is not None
            text = payload.text
            title = payload.title or "Pasted contract"
            document_id = None
            source = "text"
        if len(text) > MAX_TEXT_CHARS:
            raise HTTPException(status_code=422, detail="Contract text exceeds the maximum length")

        try:
            predictions = _predictions_for(payload.predictor, text, selected, baseline)
        except HTTPException:
            raise
        except Exception as exc:
            logger.error(
                "predictor_error request_id=%s error_type=%s",
                getattr(payload, "id", None),
                type(exc).__name__,
            )
            raise HTTPException(status_code=500, detail="Predictor failed") from exc

        review_id = uuid.uuid4().hex
        text_sha256 = __import__("hashlib").sha256(text.encode("utf-8")).hexdigest()
        review = Review(
            id=review_id,
            document_id=document_id,
            title=title,
            source=source,
            text=text,
            text_sha256=text_sha256,
            text_length=len(text),
            predictor=payload.predictor,
        )
        for category, prediction in zip(selected, predictions, strict=True):
            if prediction.category_id != category.id:
                raise HTTPException(status_code=500, detail="Predictor category mismatch")
            candidate = Candidate(
                category_id=category.id,
                present=prediction.present,
                abstain=prediction.abstain,
                confidence=prediction.confidence,
                rationale=prediction.rationale,
                meta=dict(prediction.metadata),
            )
            candidate.evidence = [
                EvidenceRow(quote=e.quote, start=e.start, end=e.end, confidence=e.confidence)
                for e in prediction.evidence
            ]
            review.candidates.append(candidate)
        with SessionLocal() as session:
            session.add(review)
            session.commit()
            return _review_out(review, categories)

    @app.get("/api/v1/reviews", response_model=ReviewListOut)
    def list_reviews(limit: int = Query(20, ge=1, le=100), offset: int = Query(0, ge=0)):
        with SessionLocal() as session:
            total = session.scalar(select(func.count()).select_from(Review)) or 0
            reviews = session.scalars(
                select(Review)
                .order_by(Review.created_at.desc(), Review.id.desc())
                .limit(limit)
                .offset(offset)
            ).all()
            return ReviewListOut(
                items=[_review_summary(r) for r in reviews],
                total=int(total),
                limit=limit,
                offset=offset,
            )

    @app.get("/api/v1/reviews/{review_id}", response_model=ReviewOut)
    def get_review(review_id: str):
        with SessionLocal() as session:
            review = session.get(Review, review_id)
            if review is None:
                raise HTTPException(status_code=404, detail="Review not found")
            return _review_out(review, categories)

    @app.post("/api/v1/reviews/{review_id}/decisions", response_model=ReviewOut)
    def record_decision(review_id: str, payload: DecisionCreateRequest):
        if payload.category_id not in by_id:
            raise HTTPException(status_code=422, detail="Unknown category_id")
        with SessionLocal() as session:
            review = session.get(Review, review_id)
            if review is None:
                raise HTTPException(status_code=404, detail="Review not found")
            candidate = next(
                (c for c in review.candidates if c.category_id == payload.category_id), None
            )
            if candidate is None:
                raise HTTPException(
                    status_code=404, detail="Category has no candidate in this review"
                )
            snapshot = {
                "candidate_id": candidate.id,
                "category_id": candidate.category_id,
                "present": candidate.present,
                "abstain": candidate.abstain,
                "confidence": candidate.confidence,
                "rationale": candidate.rationale,
                "evidence": [
                    {"quote": e.quote, "start": e.start, "end": e.end, "confidence": e.confidence}
                    for e in candidate.evidence
                ],
                "metadata": candidate.meta or {},
            }
            decision = Decision(
                review_id=review.id,
                category_id=payload.category_id,
                decision=payload.decision,
                reason=payload.reason,
                candidate_snapshot=snapshot,
            )
            review.decisions.append(decision)
            session.add(decision)
            session.commit()
            return _review_out(review, categories)

    web_dist = PROJECT_ROOT / "web" / "dist"
    if (web_dist / "index.html").is_file():
        app.mount("/", StaticFiles(directory=str(web_dist), html=True), name="web")
    else:

        @app.get("/", include_in_schema=False)
        def root():
            return {
                "service": "ClauseLab",
                "docs": "/docs",
                "health": "/healthz",
                "message": "Build the frontend (cd web && npm run build) to serve the review workspace here.",
            }

    return app


# Uvicorn entry point: uvicorn clauselab.api.app:app --port 8000
app = create_app()
