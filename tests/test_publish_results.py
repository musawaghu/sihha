"""Publishing results to the private review dashboard.

This is the one script that sends pipeline output to a third party (Supabase
Storage), so what must hold is tested here: only synthetic and Brazilian sepsis
results ever leave, restricted corpora are refused before anything is sent,
the service key travels only in a header and is never printed, and the upload
lands in the private bucket. Storage is faked with httpx.MockTransport.
"""

from __future__ import annotations

import json
import random
import sys

import httpx
import pytest

from scripts import publish_results
from sihha.config import get_settings
from tests.test_readmission import _corpus, _row

pytestmark = pytest.mark.filterwarnings("ignore")

KEY = "service-role-secret-for-tests"
URL = "https://project.supabase.co"


def _record(doc_id: str, source: str | None) -> dict:
    record = {
        "document_id": doc_id, "text": "AAAA", "summary": None, "entities": [],
        "phi_spans": [], "review_items": [], "processing_seconds": 1.0,
    }
    if source is not None:
        record["data_source"] = source
    return record


@pytest.fixture(autouse=True)
def isolated(monkeypatch):
    # Never read the developer's real .env, and never reuse cached settings.
    monkeypatch.setattr(publish_results, "_ENV_FILE", None)
    monkeypatch.setenv("SUPABASE_URL", URL)
    monkeypatch.setenv("SUPABASE_SERVICE_ROLE_KEY", KEY)
    monkeypatch.delenv("SIHHA_DATA_SOURCE", raising=False)
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


@pytest.fixture
def storage(monkeypatch):
    """Requests the script sends, and the response each one gets."""
    sent: list[httpx.Request] = []
    state = {"status": 200, "body": '{"Key": "results/x.json"}'}

    def handler(request: httpx.Request) -> httpx.Response:
        sent.append(request)
        return httpx.Response(state["status"], text=state["body"])

    monkeypatch.setattr(
        publish_results, "_client", lambda: httpx.Client(transport=httpx.MockTransport(handler))
    )
    return sent, state


def _run(monkeypatch, tmp_path, records, *extra) -> int:
    results = tmp_path / "results.jsonl"
    results.write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")
    rng = random.Random(7)
    rows = [
        _row(patient_nbr=str(n), number_inpatient=(i := rng.randint(0, 4)),
             time_in_hospital=rng.randint(1, 12), diag_1=rng.choice(["428", "486"]),
             readmitted="<30" if i >= 3 and rng.random() < 0.8 else "NO")
        for n in range(150)
    ]
    monkeypatch.setattr(sys, "argv", [
        "publish_results.py", "--results", str(results), "--data", str(_corpus(tmp_path, rows)),
        "--examples", "3", *extra,
    ])
    return publish_results.main()


def test_a_sepsis_br_run_lands_in_the_private_bucket(monkeypatch, tmp_path, storage, capsys):
    sent, _ = storage
    assert _run(monkeypatch, tmp_path, [_record("a", "sepsis_br"), _record("b", "sepsis_br")]) == 0

    (request,) = sent
    assert request.method == "POST"
    assert str(request.url) == f"{URL}/storage/v1/object/results/sepsis_br.json"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert request.headers["x-upsert"] == "true"
    bundle = json.loads(request.content)
    assert [d["document_id"] for d in bundle["documents"]] == ["a", "b"]
    assert bundle["provenance"]["corpus"].startswith("2 Brazilian sepsis discharge summaries")
    assert set(bundle) == {"generated_at", "provenance", "documents", "risk"}
    printed = capsys.readouterr()
    assert "published sepsis_br.json" in printed.out
    assert KEY not in printed.out + printed.err


@pytest.mark.parametrize("source", ["n2c2", "openi", "mimic", "client"])
def test_restricted_corpora_are_refused_before_anything_is_sent(
    monkeypatch, tmp_path, storage, capsys, source
):
    sent, _ = storage
    assert _run(monkeypatch, tmp_path, [_record("a", "synthetic"), _record("b", source)]) == 2
    assert sent == []
    assert f"b is {source} data" in capsys.readouterr().out


def test_an_unstamped_record_needs_a_synthetic_shell(monkeypatch, tmp_path, storage):
    sent, _ = storage
    monkeypatch.setenv("SIHHA_DATA_SOURCE", "n2c2")
    get_settings.cache_clear()
    assert _run(monkeypatch, tmp_path, [_record("a", None)]) == 2
    assert sent == []


def test_one_result_set_holds_one_source(monkeypatch, tmp_path, storage, capsys):
    sent, _ = storage
    assert _run(monkeypatch, tmp_path, [_record("a", "synthetic"), _record("b", "sepsis_br")]) == 2
    assert sent == []
    assert "mixes" in capsys.readouterr().out


def test_missing_credentials_are_named_and_nothing_is_sent(monkeypatch, tmp_path, storage, capsys):
    sent, _ = storage
    monkeypatch.delenv("SUPABASE_SERVICE_ROLE_KEY")
    assert _run(monkeypatch, tmp_path, [_record("a", "synthetic")]) == 2
    assert sent == []
    assert "SUPABASE_SERVICE_ROLE_KEY" in capsys.readouterr().out


def test_the_key_only_travels_over_https(monkeypatch, tmp_path, storage):
    sent, _ = storage
    monkeypatch.setenv("SUPABASE_URL", "http://project.supabase.co")
    assert _run(monkeypatch, tmp_path, [_record("a", "synthetic")]) == 2
    assert sent == []


@pytest.mark.parametrize("name", ["../public/x", "results/x", "x y", ""])
def test_a_set_name_cannot_leave_its_folder(monkeypatch, tmp_path, storage, name):
    sent, _ = storage
    assert _run(monkeypatch, tmp_path, [_record("a", "synthetic")], "--name", name) == 2
    assert sent == []


def test_a_rejected_upload_reports_the_status_without_echoing_the_body(
    monkeypatch, tmp_path, storage, capsys
):
    _, state = storage
    state["status"], state["body"] = 403, f"denied for key {KEY}"
    assert _run(monkeypatch, tmp_path, [_record("a", "synthetic")]) == 1
    printed = capsys.readouterr()
    assert "HTTP 403" in printed.out
    assert KEY not in printed.out + printed.err
