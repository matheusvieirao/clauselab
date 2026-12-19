from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from clauselab.api.app import AppSettings, create_app

ROOT = Path(__file__).resolve().parents[1]

TEXT = (
    "1. Governing Law. This Agreement shall be governed by the laws of the State of New York, "
    "without regard to conflicts of law. 2. Assignment. Neither party may assign this Agreement "
    "without the prior written consent of the other party."
)


@pytest.fixture()
def client(tmp_path):
    settings = AppSettings(
        db_path=tmp_path / "api.db",
        data_dir=ROOT / "data",
        categories_path=ROOT / "config" / "categories.json",
        samples_path=ROOT / "data" / "samples" / "demo_samples.json",
        raw_path=ROOT / "data" / "raw" / "CUADv1.json",
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


def _create(client, **overrides):
    payload = {
        "text": TEXT,
        "categories": ["governing_law", "non_compete"],
        "predictor": "baseline",
        "title": "Test contract",
    }
    payload.update(overrides)
    return client.post("/api/v1/reviews", json=payload)


def test_health_and_request_id(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["status"] == "ok" and r.json()["database"] == "ok"
    assert r.headers.get("x-request-id")
    assert client.get("/api/v1/health").status_code == 200

    r2 = client.get("/healthz", headers={"X-Request-ID": "my-request_123"})
    assert r2.headers["x-request-id"] == "my-request_123"
    r3 = client.get("/healthz", headers={"X-Request-ID": "bad id with spaces !!"})
    assert r3.headers["x-request-id"] != "bad id with spaces !!"


def test_categories_and_samples_endpoints(client):
    r = client.get("/api/v1/categories")
    assert r.status_code == 200
    body = r.json()
    assert body["count"] == 10
    assert len(body["items"]) == 10
    assert {c["id"] for c in body["items"]} == {
        "governing_law",
        "anti_assignment",
        "change_of_control",
        "exclusivity",
        "non_compete",
        "cap_on_liability",
        "termination_for_convenience",
        "notice_period_to_terminate_renewal",
        "most_favored_nation",
        "warranty_duration",
    }
    s = client.get("/api/v1/samples")
    assert s.status_code == 200
    sb = s.json()
    assert sb["count"] == len(sb["items"]) >= 3
    assert any(x["kind"] == "synthetic" for x in sb["items"])
    assert "CC BY 4.0" in sb["source"]
    assert all(x["attribution"] for x in sb["items"])


def test_create_review_get_and_confirm_reject_audit_trail(client):
    r = _create(client)
    assert r.status_code == 201, r.text
    review = r.json()
    assert review["title"] == "Test contract"
    assert review["source"] == "text" and review["document_id"] is None
    assert review["status"] == "new"
    assert len(review["candidates"]) == 2
    assert review["disclaimer"] == "Research/portfolio demo; not legal advice."

    gl = next(c for c in review["candidates"] if c["category_id"] == "governing_law")
    assert gl["category_name"] == "Governing Law"
    assert gl["present"] is True
    assert gl["evidence"], "positive candidate must carry evidence"
    for ev in gl["evidence"]:
        assert TEXT[ev["start"] : ev["end"]] == ev["quote"]
    assert gl["metadata"]["score"] >= gl["metadata"]["threshold"]

    rid = review["id"]
    detail = client.get(f"/api/v1/reviews/{rid}")
    assert detail.status_code == 200
    assert detail.json()["id"] == rid
    assert detail.json()["text"] == TEXT
    assert detail.json()["text_length"] == len(TEXT)

    d1 = client.post(
        f"/api/v1/reviews/{rid}/decisions",
        json={
            "category_id": "governing_law",
            "decision": "confirm",
            "reason": "  Checked section 1  ",
        },
    )
    assert d1.status_code == 200, d1.text
    d1j = d1.json()
    assert d1j["status"] == "in_review"
    gl1 = next(c for c in d1j["candidates"] if c["category_id"] == "governing_law")
    assert gl1["latest_decision"]["decision"] == "confirm"
    assert gl1["latest_decision"]["reason"] == "Checked section 1"
    assert gl1["decision_count"] == 1
    assert gl1["latest_decision"]["candidate_snapshot"]["present"] is True
    assert len(d1j["decisions"]) == 1

    d2 = client.post(
        f"/api/v1/reviews/{rid}/decisions",
        json={"category_id": "governing_law", "decision": "reject", "reason": "Second look"},
    )
    assert d2.status_code == 200
    gl2 = next(c for c in d2.json()["candidates"] if c["category_id"] == "governing_law")
    assert gl2["latest_decision"]["decision"] == "reject"
    assert gl2["decision_count"] == 2
    assert [x["decision"] for x in d2.json()["decisions"]] == ["confirm", "reject"]

    d3 = client.post(
        f"/api/v1/reviews/{rid}/decisions",
        json={"category_id": "non_compete", "decision": "confirm", "reason": "Agreed"},
    )
    assert d3.status_code == 200
    assert d3.json()["status"] == "reviewed"


def test_review_list_pagination_and_status_counts(client):
    one = _create(client).json()
    two = _create(client, title="Second", categories=["governing_law"]).json()
    r = client.get("/api/v1/reviews?limit=1&offset=0")
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2 and body["limit"] == 1 and body["offset"] == 0
    assert len(body["items"]) == 1
    assert set(body["items"][0]) >= {"id", "status", "candidate_count", "decided_count"}
    client.post(
        f"/api/v1/reviews/{one['id']}/decisions",
        json={"category_id": "governing_law", "decision": "confirm", "reason": "ok"},
    )
    r2 = client.get("/api/v1/reviews?limit=10&offset=0").json()
    assert r2["total"] == 2
    assert {x["id"] for x in r2["items"]} == {one["id"], two["id"]}
    # out of range offset returns empty page, not an error
    r3 = client.get("/api/v1/reviews?limit=10&offset=999").json()
    assert r3["items"] == [] and r3["total"] == 2


def test_request_validation_is_clear(client):
    assert client.post("/api/v1/reviews", json={}).status_code == 422
    assert (
        client.post("/api/v1/reviews", json={"text": TEXT, "document_id": "cuad_x"}).status_code
        == 422
    )
    assert client.post("/api/v1/reviews", json={"text": "too short"}).status_code == 422
    assert client.post("/api/v1/reviews", json={"text": TEXT, "categories": []}).status_code == 422
    assert (
        client.post(
            "/api/v1/reviews", json={"text": TEXT, "categories": ["not_a_category"]}
        ).status_code
        == 422
    )
    assert (
        client.post("/api/v1/reviews", json={"text": TEXT, "predictor": "nope"}).status_code == 422
    )
    assert _create(client, categories=["governing_law"]).status_code == 201


def test_unknown_review_and_bad_decision_are_rejected(client):
    assert client.get("/api/v1/reviews/does-not-exist").status_code == 404
    assert (
        client.post(
            "/api/v1/reviews/does-not-exist/decisions",
            json={"category_id": "governing_law", "decision": "confirm", "reason": "x"},
        ).status_code
        == 404
    )
    review = _create(client).json()
    rid = review["id"]
    assert (
        client.post(
            f"/api/v1/reviews/{rid}/decisions",
            json={"category_id": "governing_law", "decision": "maybe", "reason": "x"},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/reviews/{rid}/decisions",
            json={"category_id": "governing_law", "decision": "confirm", "reason": "   "},
        ).status_code
        == 422
    )
    assert (
        client.post(
            f"/api/v1/reviews/{rid}/decisions",
            json={"category_id": "nope", "decision": "confirm", "reason": "x"},
        ).status_code
        == 422
    )


def test_fake_predictor_runs_the_demo_without_an_api_key(client, monkeypatch):
    for name in ("CLAUSELAB_LLM_API_KEY", "OPENAI_API_KEY", "KIMI_API_KEY"):
        monkeypatch.delenv(name, raising=False)
    r = _create(client, predictor="fake", categories=["governing_law"])
    assert r.status_code == 201, r.text
    c = r.json()["candidates"][0]
    assert c["metadata"]["predictor"] == "llm_fake"
    assert c["metadata"]["model"] == "clauselab-fake-baseline-v1"
    assert c["metadata"]["prompt_version"] == "clauselab-llm-extractor-v1"


def test_live_predictor_without_configuration_is_409(client, monkeypatch):
    for name in ("CLAUSELAB_LLM_API_KEY", "OPENAI_API_KEY", "KIMI_API_KEY", "CLAUSELAB_LLM_MODEL"):
        monkeypatch.delenv(name, raising=False)
    r = _create(client, predictor="live", categories=["governing_law"])
    assert r.status_code == 409
    assert "not configured" in r.json()["detail"].lower()


def test_unknown_document_id_is_404(client):
    r = client.post(
        "/api/v1/reviews",
        json={"document_id": "cuad_does_not_exist", "categories": ["governing_law"]},
    )
    assert r.status_code == 404


def test_document_id_lookup_uses_validated_cuad_text(client):
    raw_path = ROOT / "data" / "raw" / "CUADv1.json"
    if not raw_path.exists():
        pytest.skip("CUAD raw not downloaded locally")
    manifest = json.loads(
        (ROOT / "data" / "manifests" / "split_manifest.json").read_text(encoding="utf-8")
    )
    doc = manifest["documents"][0]
    r = client.post(
        "/api/v1/reviews",
        json={
            "document_id": doc["document_id"],
            "categories": ["governing_law"],
            "predictor": "baseline",
        },
    )
    assert r.status_code == 201, r.text
    j = r.json()
    assert j["document_id"] == doc["document_id"]
    assert j["source"] == "cuad"
    assert j["text_length"] == doc["text_length"]
    ev = j["candidates"][0]["evidence"]
    if ev:
        assert j["text"][ev[0]["start"] : ev[0]["end"]] == ev[0]["quote"]
    assert j["text_sha256"] == doc["text_sha256"]
