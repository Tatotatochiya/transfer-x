"""LiteLLM wrapper — provider-agnostic chat completion."""
from __future__ import annotations

import logging
import uuid

import litellm

from app.config import settings

litellm.suppress_debug_info = True
logger = logging.getLogger(__name__)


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
    """The model for squad fit: ANALYSIS_LLM_MODEL, or LLM_MODEL while the
    first has no key, so the feature works before the key is added."""
    if _resolve_api_key(settings.analysis_llm_model):
        return settings.analysis_llm_model
    logger.info("No key for %s: using %s for analysis", settings.analysis_llm_model, settings.llm_model)
    return settings.llm_model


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


async def chat(
    messages: list[dict],
    user_id: uuid.UUID | None = None,
    endpoint: str = "unknown",
    model: str | None = None,
    **kwargs,
) -> str:
    """Send messages to `model` (LLM_MODEL by default) and return the response text."""
    model = model or settings.llm_model
    response = await litellm.acompletion(
        model=model,
        messages=messages,
        api_key=_resolve_api_key(model),
        **model_options(model),
        **kwargs,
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
        **kwargs,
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
