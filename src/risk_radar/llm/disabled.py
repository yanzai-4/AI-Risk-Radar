"""Structured-output port used when no OpenAI key is configured."""

from __future__ import annotations

from collections.abc import Sequence

from risk_radar.core.errors import LLMUnavailableError
from risk_radar.llm.base import LLMMessage, OutputValidator, StructuredResult, TModel


class DisabledStructuredOutput:
    """A StructuredOutputPort that is never available and always raises LLMUnavailableError."""

    @property
    def available(self) -> bool:
        """Return False: callers must use their offline fallbacks."""
        return False

    def run(
        self,
        *,
        purpose: str,
        schema: type[TModel],
        messages: Sequence[LLMMessage],
        validators: Sequence[OutputValidator[TModel]] = (),
        use_cache: bool = True,
    ) -> StructuredResult[TModel]:
        """Raise LLMUnavailableError because the LLM is disabled."""
        raise LLMUnavailableError(
            "LLM disabled: OPENAI_API_KEY is not set",
            details={"purpose": purpose},
            retryable=False,
        )
