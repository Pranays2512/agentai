"""OpenAI API client (GPT-4o etc.)."""

import logging
log = logging.getLogger("llm.openai")


class OpenAIClient:

    def __init__(self, api_key: str, model: str = "gpt-4o", max_tokens: int = 1024):
        self.api_key    = api_key
        self.model      = model
        self.max_tokens = max_tokens
        self._client    = None

    def _get_client(self):
        if self._client is None:
            try:
                from openai import AsyncOpenAI
                self._client = AsyncOpenAI(api_key=self.api_key)
            except ImportError:
                raise RuntimeError("openai package not installed. Run: pip install openai")
        return self._client

    async def complete(self, system: str, prompt: str) -> str:
        client = self._get_client()
        resp = await client.chat.completions.create(
            model=self.model,
            max_tokens=self.max_tokens,
            messages=[
                {"role": "system", "content": system},
                {"role": "user",   "content": prompt},
            ],
        )
        return resp.choices[0].message.content
