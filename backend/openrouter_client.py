"""
OpenRouter generation client (OpenAI-compatible).
Reads the API key and model from environment variables.
Exposes generate_reply() which sends a system prompt, the recent chat
and the newest message, and returns the model's text response.
"""

import os
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

_api_key = os.getenv("OPENROUTER_API_KEY")
_model = os.getenv("OPENROUTER_MODEL", "openai/gpt-oss-20b:free")

if not _api_key or _api_key.startswith("your-"):
    raise RuntimeError(
        "OPENROUTER_API_KEY is not set. Put your key in backend/.env when "
        "running locally, or in your host's environment settings when deployed."
    )

# A free model can stall. Give up after 45 seconds and one retry, so a
# stuck call ends in a logged error instead of a silent wait of minutes.
_client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=_api_key,
    timeout=45,
    max_retries=1,
)


def generate_reply(
    system_prompt: str, user_message: str, history: list[dict] | None = None
) -> str:
    """
    Send a system prompt, the recent chat (history) and the newest message
    to the model and return the reply text. history is a list of
    {"role": "user" | "assistant", "content": "..."} turns, oldest first.
    Raises on API errors so the caller can decide how to handle failures.
    """
    messages = [{"role": "system", "content": system_prompt}]
    messages += history or []
    messages.append({"role": "user", "content": user_message})
    response = _client.chat.completions.create(
        model=_model,
        messages=messages,
        temperature=0.6,  # a little variety so replies don't repeat themselves
    )
    return response.choices[0].message.content.strip()
