"""Client for the self-hosted MedGemma endpoint (FR-22, FR-23).

Speaks the OpenAI-compatible chat completions API, which vLLM, Ollama and
llama.cpp all serve, so the same code runs against Cloud Run and against a
local server for smoke tests. No SDK and no framework: one POST, one parse.

Two things here carry weight beyond plumbing:

*Where text may go.* `check_endpoint` refuses to send a DUA-governed corpus
anywhere but a loopback address or a Cloud Run service. A config typo pointing
at a third-party API is the realistic way MIMIC leaves the environment, and
once it has left it cannot be recalled, so the check runs before the first
request rather than being left to deployment discipline.

*What comes back.* Model output is untrusted -- it is derived from a note that
may contain injected instructions. It is parsed into a fixed Pydantic schema
and nothing else: never executed, never used to build a query, never echoed
into a later prompt.

Where this fits: `pipeline/run.py` creates one `MedGemmaClient`, and both
`stages/extract.py` and `coding/assign.py` call its `complete_json()`. Today
the model is Ollama on an L4 VM, reached through an SSH tunnel at localhost;
`deploy/medgemma/` is the Cloud Run version for when GPU quota is granted.
"""

from __future__ import annotations

import json
import re
import time
from collections.abc import Callable
from typing import Protocol, TypeVar
from urllib.parse import urlparse

import httpx
from pydantic import BaseModel, ValidationError

from sihha.config import Settings

T = TypeVar("T", bound=BaseModel)

_LOOPBACK_HOSTS = {"localhost", "127.0.0.1", "::1"}
# GCP Cloud Run -- the single approved remote host for DUA-governed data, chosen
# so there is exactly one place clinical text can be sent (implementation plan,
# step 1). The suffix alone is not enough: every Cloud Run service has it, so
# the host must also be the one named in `Settings.cloud_run_host`. A custom
# domain in front of it would need adding here deliberately.
_CLOUD_RUN_SUFFIX = ".run.app"

# Transient failures worth retrying: rate limiting, and the 5xx a scaled-to-zero
# Cloud Run service returns while it is still loading the model.
_RETRYABLE_STATUS = {429, 500, 502, 503, 504}
_MAX_ATTEMPTS = 3

# Appended to the system prompt for the single repair attempt. At temperature 0
# an identical retry returns identical output, so the retry has to change the
# input. The failed output is deliberately not echoed back: it may carry text
# lifted from the note.
_JSON_REMINDER = (
    "\n\nYour previous reply could not be parsed. Reply with a single JSON object "
    "that matches the schema exactly. No prose, no markdown fences."
)

# Models without constrained decoding often wrap JSON in a markdown fence.
_FENCE = re.compile(r"^\s*```(?:json)?\s*(.*?)\s*```\s*$", re.DOTALL)


class LLMError(Exception):
    """The model gave no usable response. The caller routes the document to review."""


class EndpointNotAllowedError(ValueError):
    """The configured endpoint may not receive this data source's text."""


# Called as the reply streams in, with the text so far and whether the token
# limit has just cut it off. Returns None to let the reply carry on (or, when
# truncated, to give up), or a complete JSON document to use instead.
Guard = Callable[[str, bool], str | None]

# How many streamed chunks between guard checks. Ollama streams about one token
# per chunk, so a loop is caught within a few mentions of starting.
_GUARD_EVERY = 16


class JSONCompleter(Protocol):
    """What pipeline stages need from a model. Tests substitute a fake."""

    def complete_json(
        self,
        system: str,
        user: str,
        schema: type[T],
        *,
        frequency_penalty: float | None = None,
        guard: Guard | None = None,
    ) -> T:
        """Send one prompt and return the reply parsed into `schema`."""
        ...


def check_endpoint(settings: Settings) -> str:
    """Return the endpoint if this data source's text may be sent to it.

    Allowed: loopback, or your own Cloud Run service (`Settings.cloud_run_host`)
    over https. Anything else is
    allowed only for synthetic data with third-party APIs explicitly enabled
    (`Settings.allows_external_inference`), since synthetic text carries no
    agreement to breach.
    """
    endpoint = settings.llm_endpoint
    if not endpoint:
        raise EndpointNotAllowedError("SIHHA_LLM_ENDPOINT is not set")

    parsed = urlparse(endpoint)
    host = (parsed.hostname or "").lower()
    if parsed.scheme not in ("http", "https") or not host:
        raise EndpointNotAllowedError(f"not an http(s) URL: {endpoint!r}")

    if settings.allows_external_inference:
        return endpoint
    if host in _LOOPBACK_HOSTS:
        return endpoint
    if host.endswith(_CLOUD_RUN_SUFFIX):
        if host != (settings.cloud_run_host or "").lower():
            raise EndpointNotAllowedError(
                f"{host!r} is not the configured Cloud Run host; set SIHHA_CLOUD_RUN_HOST "
                "to your own service's host to allow it"
            )
        # Clinical text crosses the network here, so it must be encrypted in
        # transit (FR-13).
        if parsed.scheme != "https":
            raise EndpointNotAllowedError(f"Cloud Run endpoint must use https: {endpoint!r}")
        return endpoint
    raise EndpointNotAllowedError(
        f"{host!r} is not a self-hosted endpoint, and {settings.data_source.value!r} "
        "text may only go to localhost or Cloud Run (FR-22)"
    )


class MedGemmaClient:
    """Sends one prompt, returns one validated object."""

    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.BaseTransport | None = None,
        retry_backoff_seconds: float = 2.0,
    ) -> None:
        """Refuse a disallowed endpoint, then open one HTTP connection to the model server."""
        endpoint = check_endpoint(settings)
        headers = {}
        if settings.llm_api_key is not None:
            headers["Authorization"] = f"Bearer {settings.llm_api_key.get_secret_value()}"
        self._settings = settings
        self._backoff = retry_backoff_seconds
        self._http = httpx.Client(
            base_url=endpoint,
            headers=headers,
            timeout=settings.llm_timeout_seconds,
            transport=transport,
        )

    def close(self) -> None:
        """Close the HTTP connection."""
        self._http.close()

    def complete_json(
        self,
        system: str,
        user: str,
        schema: type[T],
        *,
        frequency_penalty: float | None = None,
        guard: Guard | None = None,
    ) -> T:
        """Ask the model for an object matching `schema`.

        One repair attempt on unparseable output, then `LLMError`. Retrying
        harder than that just delays the review queue.

        With a `guard` the reply is streamed, and the guard may cut it short:
        see `Guard`. `frequency_penalty` is sent only when given.
        """
        # Step 1: ask once, and return the reply if it fits the schema.
        content = self._chat(system, user, schema, frequency_penalty, guard)
        try:
            return _parse(content, schema)
        except ValidationError:
            pass
        # Step 2: one repair attempt with a reminder added; if that fails too, give up.
        content = self._chat(system + _JSON_REMINDER, user, schema, frequency_penalty, guard)
        try:
            return _parse(content, schema)
        except ValidationError as exc:
            raise LLMError(
                f"output failed {schema.__name__} validation twice "
                f"({exc.error_count()} errors)"
            ) from None

    def _chat(
        self,
        system: str,
        user: str,
        schema: type[BaseModel],
        frequency_penalty: float | None = None,
        guard: Guard | None = None,
    ) -> str:
        """Send one chat request and return the raw reply text, retrying transient failures."""
        # Step 1: the request body, in the OpenAI chat-completions format.
        body: dict = {
            "model": self._settings.llm_model,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user},
            ],
            "temperature": self._settings.llm_temperature,
            "max_tokens": self._settings.llm_max_tokens,
            # Constrained decoding where the server supports it (vLLM, Ollama,
            # llama.cpp). Validation below still runs either way.
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
            },
        }

        if frequency_penalty is not None:
            body["frequency_penalty"] = frequency_penalty

        # Step 2: send it, waiting 2 s then 4 s between attempts when the server
        # is busy or still loading. With a guard the reply is streamed.
        failure = ""
        for attempt in range(_MAX_ATTEMPTS):
            if attempt:
                time.sleep(self._backoff * 2 ** (attempt - 1))
            try:
                return self._post(body) if guard is None else self._stream(body, guard)
            except _RetryableError as exc:
                failure = str(exc)

        raise LLMError(f"inference server unavailable after {_MAX_ATTEMPTS} attempts ({failure})")

    def _post(self, body: dict) -> str:
        """Send the request without streaming and return the whole reply."""
        try:
            response = self._http.post("chat/completions", json=body)
        except httpx.TransportError as exc:
            raise _RetryableError(type(exc).__name__) from None
        _check_status(response)
        return _content(response)

    def _stream(self, body: dict, guard: Guard) -> str:
        """Stream the reply, letting `guard` stop it early or rescue a truncated one.

        Leaving the stream early closes the connection, which also stops the
        server generating: a looping model is not left running to the budget.
        """
        content, finish, chunks = "", None, 0
        try:
            request = {**body, "stream": True}
            with self._http.stream("POST", "chat/completions", json=request) as response:
                _check_status(response)
                # The server sends one "data: {...}" line per few characters of the
                # reply; append each to `content`, and every 16 let the guard look.
                for line in response.iter_lines():
                    if not line.startswith("data: ") or line == "data: [DONE]":
                        continue
                    try:
                        choice = json.loads(line[6:])["choices"][0]
                        content += (choice.get("delta") or {}).get("content") or ""
                    except (ValueError, KeyError, IndexError, TypeError):
                        raise LLMError("inference server returned a malformed response") from None
                    finish = choice.get("finish_reason") or finish
                    chunks += 1
                    if chunks % _GUARD_EVERY == 0 and (cut := guard(content, False)) is not None:
                        return cut
        except httpx.TransportError as exc:
            raise _RetryableError(type(exc).__name__) from None
        # The reply ran out of tokens: the guard keeps the mentions that were
        # finished, or the call fails.
        if finish == "length":
            cut = guard(content, True)
            if cut is None:
                raise LLMError("output hit llm_max_tokens before finishing; raise the budget")
            return cut
        if not content:
            raise LLMError("inference server returned no text")
        return content


class _RetryableError(Exception):
    """A transient failure (a 5xx while loading, a dropped connection): try again."""


def _check_status(response: httpx.Response) -> None:
    """Raise for an HTTP error: retryable for busy or loading, final for anything else."""
    if response.status_code in _RETRYABLE_STATUS:
        raise _RetryableError(f"HTTP {response.status_code}")
    if response.is_error:
        # 4xx is a request or config problem; retrying cannot fix it.
        # The response body is not included: it can echo the prompt.
        raise LLMError(f"inference server rejected the request: HTTP {response.status_code}")


def _content(response: httpx.Response) -> str:
    """The reply text from a non-streamed response, or `LLMError` if there is none."""
    try:
        choice = response.json()["choices"][0]
        content = choice["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError):
        raise LLMError("inference server returned a malformed response") from None
    if choice.get("finish_reason") == "length":
        # Truncated JSON is never valid, and the same budget truncates again.
        raise LLMError("output hit llm_max_tokens before finishing; raise the budget")
    if not isinstance(content, str):
        raise LLMError("inference server returned no text")
    return content


def _parse(content: str, schema: type[T]) -> T:
    """Validate the reply against `schema`, unwrapping a ```json fence if there is one."""
    fenced = _FENCE.match(content)
    return schema.model_validate_json(fenced.group(1) if fenced else content)
