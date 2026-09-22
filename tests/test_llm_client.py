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


@pytest.mark.parametrize("source", RESTRICTED)
@pytest.mark.parametrize(
    "endpoint",
    [
        "http://localhost:11434/v1",
        "http://127.0.0.1:8000/v1",
        "https://medgemma-abc123-uc.a.run.app/v1",
    ],
)
def test_self_hosted_endpoints_accept_restricted_data(source, endpoint):
    assert check_endpoint(_settings(data_source=source, llm_endpoint=endpoint)) == endpoint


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
    with pytest.raises(EndpointNotAllowedError, match="https"):
        check_endpoint(_settings(llm_endpoint="http://medgemma-abc.a.run.app/v1"))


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
