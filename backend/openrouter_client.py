"""
OpenRouter generation client (OpenAI-compatible).
Reads the API key and model from environment variables.
Exposes generate_reply() which sends a system + user prompt
and returns the model's text response.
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

_client = OpenAI(
    base_url="https://openrouter.ai/api/v1",
    api_key=_api_key,
)


def generate_reply(system_prompt: str, user_message: str) -> str:
    """
    Send a system prompt + user message to the model and return the reply text.
    Raises on API errors so the caller can decide how to handle failures.
    """
    response = _client.chat.completions.create(
        model=_model,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ],
        temperature=0.3,  # low temp = more consistent, rule-following replies
    )
    return response.choices[0].message.content.strip()