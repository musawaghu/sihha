"""Tests for the MedGemma client.

The endpoint gate is tested across the config space, like the DUA gate in
test_config.py, because it is the other place a DUA violation could originate
in code. The HTTP behaviour runs against httpx.MockTransport -- no network.
"""

from __future__ import annotations

import json

import httpx
import pytest
from pydantic import BaseModel

from sihha.config import DataSource, Settings
from sihha.llm.client import EndpointNotAllowedError, LLMError, MedGemmaClient, check_endpoint


class Answer(BaseModel):
    value: int


def _settings(**overrides) -> Settings:
    defaults = {"llm_endpoint": "http://localhost:8000/v1", "data_source": DataSource.MIMIC}
    return Settings(**{**defaults, **overrides})


def _reply(content: str, finish_reason: str = "stop") -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": content}, "finish_reason": finish_reason}]},
    )


def _client(handler, **overrides) -> MedGemmaClient:
    return MedGemmaClient(
        _settings(**overrides),
        transport=httpx.MockTransport(handler),
        retry_backoff_seconds=0,
    )


# --- Where text may go -----------------------------------------------------

RESTRICTED = [DataSource.MIMIC, DataSource.N2C2, DataSource.OPENI, DataSource.CLIENT]
OUR_CLOUD_RUN = "medgemma-abc123-uc.a.run.app"


@pytest.mark.parametrize("source", RESTRICTED)
@pytest.mark.parametrize(
    "endpoint",
    [
        "http://localhost:11434/v1",
        "http://127.0.0.1:8000/v1",
        f"https://{OUR_CLOUD_RUN}/v1",
    ],
)
def test_self_hosted_endpoints_accept_restricted_data(source, endpoint):
    settings = _settings(data_source=source, llm_endpoint=endpoint, cloud_run_host=OUR_CLOUD_RUN)
    assert check_endpoint(settings) == endpoint


@pytest.mark.parametrize("source", RESTRICTED)
@pytest.mark.parametrize("configured", [None, "someone-else-xyz.a.run.app"])
def test_cloud_run_is_refused_unless_it_is_the_configured_host(source, configured):
    """Every Cloud Run service shares run.app, so the suffix alone proves nothing."""
    settings = _settings(
        data_source=source, llm_endpoint=f"https://{OUR_CLOUD_RUN}/v1", cloud_run_host=configured
    )
    with pytest.raises(EndpointNotAllowedError, match="SIHHA_CLOUD_RUN_HOST"):
        check_endpoint(settings)


def test_configured_host_is_matched_case_insensitively():
    endpoint = f"https://{OUR_CLOUD_RUN}/v1"
    settings = _settings(llm_endpoint=endpoint, cloud_run_host=OUR_CLOUD_RUN.upper())
    assert check_endpoint(settings) == endpoint


def test_cloud_run_host_setting_cannot_allow_a_third_party():
    """The setting narrows Cloud Run; it is not a general allowlist."""
    settings = _settings(
        llm_endpoint="https://api.openai.com/v1", cloud_run_host="api.openai.com"
    )
    with pytest.raises(EndpointNotAllowedError):
        check_endpoint(settings)


@pytest.mark.parametrize("source", RESTRICTED)
@pytest.mark.parametrize(
    "endpoint",
    [
        "https://api.openai.com/v1",
        "https://api.together.xyz/v1",
        "https://run.app.example.com/v1",  # suffix must be the real domain
        "https://evilrun.app/v1",
    ],
)
def test_third_party_endpoints_refuse_restricted_data(source, endpoint):
    with pytest.raises(EndpointNotAllowedError):
        check_endpoint(_settings(data_source=source, llm_endpoint=endpoint))


@pytest.mark.parametrize("source", RESTRICTED)
def test_opt_in_flag_cannot_open_third_party_endpoints_for_restricted_data(source):
    """Same rule as `allows_external_inference`: the flag cannot override a DUA."""
    settings = _settings(
        data_source=source,
        llm_endpoint="https://api.openai.com/v1",
        allow_external_llm_api=True,
    )
    with pytest.raises(EndpointNotAllowedError):
        check_endpoint(settings)


def test_cloud_run_over_plain_http_is_refused():
    """Clinical text crossing the network must be encrypted in transit (FR-13)."""
    settings = _settings(llm_endpoint=f"http://{OUR_CLOUD_RUN}/v1", cloud_run_host=OUR_CLOUD_RUN)
    with pytest.raises(EndpointNotAllowedError, match="https"):
        check_endpoint(settings)


def test_missing_endpoint_is_refused():
    with pytest.raises(EndpointNotAllowedError, match="not set"):
        check_endpoint(_settings(llm_endpoint=None))


def test_third_party_endpoint_allowed_only_for_opted_in_synthetic_data():
    third_party = "https://api.together.xyz/v1"
    with pytest.raises(EndpointNotAllowedError):
        check_endpoint(_settings(data_source=DataSource.SYNTHETIC, llm_endpoint=third_party))
    opted_in = _settings(
        data_source=DataSource.SYNTHETIC, llm_endpoint=third_party, allow_external_llm_api=True
    )
    assert check_endpoint(opted_in) == third_party


def test_client_refuses_to_start_against_a_disallowed_endpoint():
    """The check runs at construction, before any request can be sent."""
    with pytest.raises(EndpointNotAllowedError):
        MedGemmaClient(_settings(llm_endpoint="https://api.openai.com/v1"))


# --- Request -----------------------------------------------------------------


def test_request_is_deterministic_and_schema_constrained():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["body"] = json.loads(request.content)
        return _reply('{"value": 7}')

    _client(handler).complete_json("system", "user", Answer)

    body = seen["body"]
    assert seen["url"] == "http://localhost:8000/v1/chat/completions"
    assert body["temperature"] == 0.0  # FR-23
    assert body["response_format"]["json_schema"]["schema"] == Answer.model_json_schema()
    assert [m["role"] for m in body["messages"]] == ["system", "user"]


def test_api_key_is_sent_as_bearer_and_hidden_from_repr():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["auth"] = request.headers.get("Authorization")
        return _reply('{"value": 1}')

    settings = _settings(llm_api_key="s3cret-key")
    MedGemmaClient(settings, transport=httpx.MockTransport(handler)).complete_json(
        "s", "u", Answer
    )
    assert seen["auth"] == "Bearer s3cret-key"
    assert "s3cret-key" not in repr(settings)


# --- Response ----------------------------------------------------------------


def test_valid_json_is_parsed_into_the_schema():
    result = _client(lambda r: _reply('{"value": 42}')).complete_json("s", "u", Answer)
    assert result == Answer(value=42)


def test_markdown_fenced_json_is_accepted():
    """Servers without constrained decoding often wrap JSON in a fence."""
    result = _client(lambda r: _reply('```json\n{"value": 3}\n```')).complete_json(
        "s", "u", Answer
    )
    assert result.value == 3


def test_invalid_output_gets_one_repair_attempt_without_echoing_it():
    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        requests.append(json.loads(request.content))
        return _reply("not json" if len(requests) == 1 else '{"value": 5}')

    result = _client(handler).complete_json("system", "user", Answer)

    assert result.value == 5
    assert len(requests) == 2
    retry = requests[1]["messages"]
    assert "could not be parsed" in retry[0]["content"]
    # The failed output is never fed back: it may carry text from the note.
    assert all("not json" not in m["content"] for m in retry)


def test_invalid_output_twice_raises():
    with pytest.raises(LLMError, match="validation twice"):
        _client(lambda r: _reply('{"value": "seven"}')).complete_json("s", "u", Answer)


def test_truncated_output_raises_without_retry():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return _reply('{"val', finish_reason="length")

    with pytest.raises(LLMError, match="llm_max_tokens"):
        _client(handler).complete_json("s", "u", Answer)
    assert len(calls) == 1


def test_cold_start_503_is_retried():
    responses = iter([httpx.Response(503), httpx.Response(503), _reply('{"value": 9}')])
    result = _client(lambda r: next(responses)).complete_json("s", "u", Answer)
    assert result.value == 9


def test_persistent_unavailability_raises_after_bounded_attempts():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(503)

    with pytest.raises(LLMError, match="unavailable"):
        _client(handler).complete_json("s", "u", Answer)
    assert len(calls) == 3


def test_transport_errors_are_retried():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ConnectError("refused")
        return _reply('{"value": 2}')

    assert _client(handler).complete_json("s", "u", Answer).value == 2


def test_client_errors_are_not_retried_and_do_not_leak_the_body():
    calls = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append(request)
        return httpx.Response(400, text="bad request: <echo of the clinical note>")

    with pytest.raises(LLMError) as excinfo:
        _client(handler).complete_json("s", "u", Answer)
    assert len(calls) == 1
    assert "clinical note" not in str(excinfo.value)


def test_malformed_server_response_raises():
    with pytest.raises(LLMError, match="malformed"):
        _client(lambda r: httpx.Response(200, json={"unexpected": True})).complete_json(
            "s", "u", Answer
        )


# --- Penalty and streaming with a guard --------------------------------------


def _sse(content: str, finish_reason: str = "stop", pieces: int = 40) -> httpx.Response:
    """A streamed reply: `content` split into `pieces` chunks, as Ollama sends it."""
    size = max(1, -(-len(content) // pieces))
    chunks = [content[i : i + size] for i in range(0, len(content), size)]
    events = [{"choices": [{"delta": {"content": c}, "finish_reason": None}]} for c in chunks]
    events.append({"choices": [{"delta": {}, "finish_reason": finish_reason}]})
    body = "".join(f"data: {json.dumps(e)}\n\n" for e in events) + "data: [DONE]\n\n"
    return httpx.Response(200, text=body, headers={"content-type": "text/event-stream"})


def test_frequency_penalty_is_sent_only_when_set():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return _reply('{"value": 1}')

    _client(handler).complete_json("s", "u", Answer)
    _client(handler).complete_json("s", "u", Answer, frequency_penalty=0.3)
    assert "frequency_penalty" not in bodies[0]
    assert bodies[1]["frequency_penalty"] == 0.3


def test_a_guarded_call_streams_and_parses_the_finished_output():
    bodies = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return _sse('{"value": 12}')

    result = _client(handler).complete_json("s", "u", Answer, guard=lambda c, t: None)
    assert result.value == 12
    assert bodies[0]["stream"] is True and bodies[0]["temperature"] == 0.0


def test_the_guard_can_stop_the_stream_and_its_salvage_is_used():
    seen = []

    def guard(content: str, truncated: bool) -> str | None:
        seen.append((len(content), truncated))
        return '{"value": 1}' if len(content) >= 16 else None

    padded = '{"value": ' + " " * 60 + "99}"
    result = _client(lambda r: _sse(padded)).complete_json("s", "u", Answer, guard=guard)
    assert result.value == 1
    assert all(not truncated for _, truncated in seen)  # stopped mid-stream, not at the end


def test_a_stream_cut_by_the_token_limit_goes_to_the_guard():
    calls = []

    def guard(content: str, truncated: bool) -> str | None:
        calls.append(truncated)
        return '{"value": 5}' if truncated else None

    result = _client(lambda r: _sse('{"val', finish_reason="length", pieces=2)).complete_json(
        "s", "u", Answer, guard=guard
    )
    assert result.value == 5
    assert calls[-1] is True


def test_a_stream_cut_by_the_token_limit_with_nothing_to_salvage_raises():
    with pytest.raises(LLMError, match="llm_max_tokens"):
        _client(lambda r: _sse('{"val', finish_reason="length", pieces=2)).complete_json(
            "s", "u", Answer, guard=lambda c, t: None
        )


def test_a_streamed_cold_start_503_is_retried():
    responses = iter([httpx.Response(503), _sse('{"value": 4}')])
    result = _client(lambda r: next(responses)).complete_json(
        "s", "u", Answer, guard=lambda c, t: None
    )
    assert result.value == 4


def test_a_streamed_client_error_does_not_leak_the_body():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(400, text="bad request: <echo of the clinical note>")

    with pytest.raises(LLMError) as excinfo:
        _client(handler).complete_json("s", "u", Answer, guard=lambda c, t: None)
    assert "clinical note" not in str(excinfo.value)
