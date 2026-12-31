"""Claude access. The rest of the application depends on the `LLM` protocol, never on the SDK."""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

import anthropic
from pydantic import BaseModel, ValidationError

from ..core.config import get_settings

log = logging.getLogger(__name__)
T = TypeVar("T", bound=BaseModel)
MAX_TOKENS = 16_000
FALLBACK_BETA = "server-side-fallback-2026-07-01"


class LLMError(Exception):
    """The model could not give a usable answer. Callers fall back to the rules engine and say so."""


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    schema: type[BaseModel]
    run: Callable[[Any], str]

    def definition(self) -> dict[str, Any]:
        return {"name": self.name, "description": self.description, "input_schema": self.schema.model_json_schema()}


@dataclass(frozen=True)
class Usage:
    agent: str
    model: str
    ok: bool
    input_tokens: int
    output_tokens: int
    duration_ms: int
    error: str | None = None


UsageSink = Callable[[Usage], None]


class LLM(Protocol):
    def structured(self, agent: str, system: str, content: list[dict[str, Any]], schema: type[T]) -> T: ...
    def run_tools(self, agent: str, system: str, prompt: str, tools: list[Tool]) -> str: ...


def model_for(agent: str) -> str:
    s = get_settings()
    return getattr(s, f"ai_model_{agent}", None) or s.ai_model


class ClaudeLLM:
    def __init__(self, on_usage: UsageSink | None = None, client: anthropic.Anthropic | None = None) -> None:
        s = get_settings()
        if client is None:
            if s.anthropic_api_key is None:
                raise LLMError("Claude is not configured")
            client = anthropic.Anthropic(api_key=s.anthropic_api_key.get_secret_value(), timeout=180)
        self._client = client
        self._on_usage = on_usage or (lambda _u: None)

    def _create(self, agent: str, **kwargs: Any) -> Any:
        s = get_settings()
        model = model_for(agent)
        output_config = {"effort": s.ai_effort, **kwargs.pop("output_config", {})}
        if s.ai_refusal_fallbacks:
            kwargs |= {"betas": [FALLBACK_BETA], "fallbacks": "default"}
        start = time.monotonic()

        def record(ok: bool, tokens: tuple[int, int] = (0, 0), error: str | None = None) -> None:
            self._on_usage(Usage(agent, model, ok, tokens[0], tokens[1], int((time.monotonic() - start) * 1000), error))

        request: dict[str, Any] = {"model": model, "max_tokens": MAX_TOKENS, "output_config": output_config, "cache_control": {"type": "ephemeral"}, **kwargs}
        create: Callable[..., Any] = self._client.beta.messages.create
        try:
            resp = create(**request)
        except anthropic.RateLimitError as exc:
            record(False, error="rate_limited")
            raise LLMError("Claude is busy right now") from exc
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as exc:
            record(False, error="credentials")
            raise LLMError("Claude rejected the configured credentials") from exc
        except anthropic.APIStatusError as exc:
            record(False, error=f"http_{exc.status_code}")
            raise LLMError(f"Claude returned an error ({exc.status_code})") from exc
        except anthropic.APIConnectionError as exc:
            record(False, error="connection")
            raise LLMError("Claude could not be reached") from exc
        u = resp.usage
        read = (u.input_tokens or 0) + (getattr(u, "cache_creation_input_tokens", 0) or 0) + (getattr(u, "cache_read_input_tokens", 0) or 0)
        record(resp.stop_reason not in ("refusal", "schema_enforcement_failed"), (read, u.output_tokens or 0), None if resp.stop_reason in ("end_turn", "tool_use") else str(resp.stop_reason))
        return resp

    def structured(self, agent: str, system: str, content: list[dict[str, Any]], schema: type[T]) -> T:
        json_schema = anthropic.transform_schema(schema)
        for attempt in range(2):
            resp = self._create(agent, system=system, messages=[{"role": "user", "content": content}], output_config={"format": {"type": "json_schema", "schema": json_schema}})
            if resp.stop_reason == "schema_enforcement_failed" and attempt == 0:
                continue
            if resp.stop_reason != "end_turn":
                raise LLMError(f"Claude stopped without a usable answer ({resp.stop_reason})")
            texts = [b.text for b in resp.content if b.type == "text"]
            try:
                return schema.model_validate_json(texts[-1])
            except (IndexError, ValidationError) as exc:
                raise LLMError("Claude's answer did not match the expected format") from exc
        raise LLMError("Claude's answer did not match the expected format")

    def run_tools(self, agent: str, system: str, prompt: str, tools: list[Tool]) -> str:
        """Append-only manual loop. Tools are re-validated here, and authorization lives inside each tool."""
        by_name = {t.name: t for t in tools}
        definitions = [t.definition() for t in tools]
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        for _ in range(get_settings().ai_max_agent_turns):
            resp = self._create(agent, system=system, messages=messages, tools=definitions)
            if resp.stop_reason == "end_turn":
                return "\n".join(b.text for b in resp.content if b.type == "text").strip()
            if resp.stop_reason != "tool_use":
                raise LLMError(f"Claude stopped early ({resp.stop_reason})")
            messages.append({"role": "assistant", "content": resp.content})
            results = []
            for block in resp.content:
                if block.type != "tool_use":
                    continue
                text, is_error = _call(by_name.get(block.name), block.input)
                results.append({"type": "tool_result", "tool_use_id": block.id, "content": text, "is_error": is_error})
            messages.append({"role": "user", "content": results})
        raise LLMError("The agent reached its step limit")


def _call(tool: Tool | None, raw: Any) -> tuple[str, bool]:
    if tool is None:
        return "This tool is not available to you.", True
    try:
        args = tool.schema.model_validate(raw)
    except ValidationError as exc:
        return f"Invalid input: {exc.errors(include_url=False, include_input=False)}", True
    try:
        return tool.run(args), False
    except Exception as exc:  # noqa: BLE001 - the agent gets a neutral error, the log gets the detail
        log.exception("agent tool failed", extra={"data": {"tool": tool.name}})
        return f"The tool failed: {type(exc).__name__}", True
