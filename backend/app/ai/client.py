"""LiteLLM wrapper — provider-agnostic chat completion."""
from __future__ import annotations

import json
import logging
import uuid

import litellm

from app.config import settings

litellm.suppress_debug_info = True
logger = logging.getLogger(__name__)

# Seconds. DeepSeek answers in one to six; LiteLLM's own limit is ten minutes.
TIMEOUT = 45


class BadAnswer(ValueError):
    """The model's answer isn't the object we asked for."""


def parse_object(raw: str | None) -> dict:
    """The JSON object in a model's answer, whatever is around it."""
    text = raw or ""
    try:
        return json.loads(text[text.index("{"):text.rindex("}") + 1])
    except ValueError as exc:
        raise BadAnswer("The assistant's answer wasn't usable") from exc


def _resolve_api_key(model: str | None = None) -> str | None:
    m = (model or settings.llm_model).lower()
    if "claude" in m or "anthropic" in m:
        return settings.anthropic_api_key
    if "gpt" in m or "openai" in m:
        return settings.openai_api_key
    if "deepseek" in m:
        return settings.deepseek_api_key
    return None


def analysis_model() -> str:
    """The model for squad fit: LLM_MODEL, unless ANALYSIS_LLM_MODEL names
    another one that has a key."""
    other = settings.analysis_llm_model
    return other if other and _resolve_api_key(other) else settings.llm_model


def model_options(model: str) -> dict:
    """DeepSeek's V4 models think unless told not to, inside max_tokens. Most
    of our calls allow a few hundred, so they'd come back empty. Squad
    fit has room, but took 30 seconds and read no better (2026-12-25)."""
    if _detect_provider(model) == "deepseek":
        return {"extra_body": {"thinking": {"type": "disabled"}}}
    return {}


def _detect_provider(model: str | None = None) -> str:
    m = (model or settings.llm_model).lower()
    if "claude" in m or "anthropic" in m:
        return "anthropic"
    if "gpt" in m or "openai" in m:
        return "openai"
    if "deepseek" in m:
        return "deepseek"
    return "unknown"


def _settings_for(model: str, kwargs: dict) -> dict:
    """The call's own settings, with our limits. Low temperature: the same
    facts should read the same way. Claude's current models refuse one."""
    out = {"timeout": TIMEOUT, "temperature": 0.2, **kwargs}
    if _detect_provider(model) == "anthropic":
        out.pop("temperature")
    return out


def json_options(model: str) -> dict:
    """JSON mode, where the provider has it: nothing around the object, and
    no fence. (Claude is only told to in the prompt.)"""
    return {"response_format": {"type": "json_object"}} if _detect_provider(model) in ("deepseek", "openai") else {}


async def chat(
    messages: list[dict],
    user_id: uuid.UUID | None = None,
    endpoint: str = "unknown",
    model: str | None = None,
    **kwargs,
) -> str:
    """Send messages to `model` (LLM_MODEL by default) and return its answer,
    a JSON object: every prompt that comes through here asks for one."""
    model = model or settings.llm_model
    response = await litellm.acompletion(
        model=model,
        messages=messages,
        api_key=_resolve_api_key(model),
        **model_options(model),
        **json_options(model),
        **_settings_for(model, kwargs),
    )

    if user_id is not None and response.usage:
        from app.ai.usage import record
        record(
            user_id=user_id,
            endpoint=endpoint,
            prompt_tokens=response.usage.prompt_tokens or 0,
            completion_tokens=response.usage.completion_tokens or 0,
            provider=_detect_provider(model),
            model=model,
        )

    return response.choices[0].message.content


async def chat_with_tools(
    messages: list[dict],
    tools: list[dict],
    user_id: uuid.UUID | None = None,
    endpoint: str = "unknown",
    tool_choice: str | dict = "auto",
    **kwargs,
):
    """One model turn that may call tools (OpenAI-style function schemas,
    which LiteLLM maps to each provider). Returns the message: its
    `content`, and `tool_calls` with `.id`, `.function.name` and
    `.function.arguments` (a JSON string)."""
    response = await litellm.acompletion(
        model=settings.llm_model,
        messages=messages,
        tools=tools,
        tool_choice=tool_choice,
        api_key=_resolve_api_key(),
        **model_options(settings.llm_model),
        **_settings_for(settings.llm_model, kwargs),
    )
    if user_id is not None and response.usage:
        from app.ai.usage import record
        record(
            user_id=user_id,
            endpoint=endpoint,
            prompt_tokens=response.usage.prompt_tokens or 0,
            completion_tokens=response.usage.completion_tokens or 0,
            provider=_detect_provider(),
            model=settings.llm_model,
        )
    return response.choices[0].message
