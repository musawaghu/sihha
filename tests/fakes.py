"""Test doubles shared across the pipeline tests."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from sihha.llm.client import LLMError


class FakeClient:
    """Stands in for MedGemmaClient: scripted replies, recorded prompts.

    `replies` maps an output schema to what the model "returns" for it: an
    instance, an exception to raise, or a function of the user prompt. A
    string is raw output streamed into the token limit: the call's guard
    decides what survives, as the real client does. A schema with no reply
    fails the test, so an unexpected model call is loud.
    """

    def __init__(self, replies: dict[type, Any]) -> None:
        self.replies = replies
        self.prompts: list[tuple[str, str]] = []
        self.calls: list[tuple[type, dict[str, Any]]] = []

    def complete_json(self, system: str, user: str, schema: type, **options: Any) -> Any:
        self.prompts.append((system, user))
        self.calls.append((schema, options))
        reply = self.replies[schema]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, str):
            salvaged = options["guard"](reply, True)
            if salvaged is None:
                raise LLMError("output hit llm_max_tokens before finishing; raise the budget")
            return schema.model_validate_json(salvaged)
        if isinstance(reply, Callable) and not isinstance(reply, type):
            return reply(user)
        return reply
