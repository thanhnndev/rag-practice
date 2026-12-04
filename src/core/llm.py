"""Single place that maps a chat model name to its OpenAI-compatible provider."""
from src.core import config


def provider_settings(model: str) -> dict:
    """Return the client kwargs (api_key, base_url) for a chat model."""
    name = model.lower()
    if name.startswith("deepseek"):
        return {"api_key": config.DEEPSEEK_API_KEY, "base_url": config.DEEPSEEK_ENDPOINT}
    if name.startswith("gpt"):
        return {"api_key": config.OPENAI_API_KEY}
    return {"api_key": config.DASHSCOPE_API_KEY, "base_url": config.DASHSCOPE_ENDPOINT}


def completion_options(model: str) -> dict:
    """Extra chat.completions arguments required by a provider.

    DeepSeek enables "thinking" by default, which requires echoing reasoning_content
    back during tool-call loops. The agent does not do that, so it is disabled.
    """
    if model.lower().startswith("deepseek"):
        return {"extra_body": {"thinking": {"type": "disabled"}}}
    return {}
