"""Single place that maps a chat model name to its OpenAI-compatible provider."""
from pydantic_ai.models import Model
from pydantic_ai.models.deepseek import DeepSeekChatModel
from pydantic_ai.models.openai import OpenAIChatModel
from pydantic_ai.providers.deepseek import DeepSeekProvider
from pydantic_ai.providers.openai import OpenAIProvider

from src.core import config


def _is_deepseek(model: str) -> bool:
    return model.lower().startswith("deepseek")


def provider_settings(model: str) -> dict:
    """Return the client kwargs (api_key, base_url) for a chat model."""
    if _is_deepseek(model):
        return {"api_key": config.DEEPSEEK_API_KEY, "base_url": config.DEEPSEEK_ENDPOINT}
    return {"api_key": config.OPENAI_API_KEY}


def completion_options(model: str) -> dict:
    """Extra chat.completions arguments required by a provider.

    DeepSeek enables "thinking" by default, which requires echoing reasoning_content
    back during tool-call loops. Chat history is not stored with it, so it is disabled.
    """
    if _is_deepseek(model):
        return {"extra_body": {"thinking": {"type": "disabled"}}}
    return {}


def build_chat_model(model: str) -> Model:
    """Return the Pydantic AI model for a chat model name."""
    settings = provider_settings(model)
    if not settings["api_key"]:
        raise ValueError(f"API key is not configured for model {model}.")
    if _is_deepseek(model):
        return DeepSeekChatModel(model, provider=DeepSeekProvider(**settings))
    return OpenAIChatModel(model, provider=OpenAIProvider(**settings))


def agent_model_settings(model: str) -> dict:
    """Pydantic AI model settings for the chat agent."""
    options = {"temperature": 0.5, **completion_options(model)}
    if _is_deepseek(model):
        # Also tell Pydantic AI that thinking is off, so it shapes history accordingly.
        options["thinking"] = False
    return options
