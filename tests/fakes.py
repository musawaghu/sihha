"""Test doubles shared across the pipeline tests."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


class FakeClient:
    """Stands in for MedGemmaClient: scripted replies, recorded prompts.

    `replies` maps an output schema to what the model "returns" for it: an
    instance, an exception to raise, or a function of the user prompt. A
    schema with no reply fails the test, so an unexpected model call is loud.
    """

    def __init__(self, replies: dict[type, Any]) -> None:
        self.replies = replies
        self.prompts: list[tuple[str, str]] = []

    def complete_json(self, system: str, user: str, schema: type) -> Any:
        self.prompts.append((system, user))
        reply = self.replies[schema]
        if isinstance(reply, Exception):
            raise reply
        if isinstance(reply, Callable) and not isinstance(reply, type):
            return reply(user)
        return reply
