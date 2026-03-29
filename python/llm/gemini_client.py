"""Google Gemini API client."""

import logging
log = logging.getLogger("llm.gemini")


class GeminiClient:

    def __init__(self, api_key: str, model: str = "gemini-1.5-pro", max_tokens: int = 1024):
        self.api_key    = api_key
        self.model      = model
        self.max_tokens = max_tokens
        self._client    = None

    def _get_client(self):
        if self._client is None:
            try:
                import google.generativeai as genai
                genai.configure(api_key=self.api_key)
                self._client = genai.GenerativeModel(self.model)
            except ImportError:
                raise RuntimeError(
                    "google-generativeai package not installed. "
                    "Run: pip install google-generativeai"
                )
        return self._client

    async def complete(self, system: str, prompt: str) -> str:
        import asyncio
        client = self._get_client()
        full_prompt = f"{system}\n\n{prompt}"
        # Gemini's Python SDK is sync — run in executor
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: client.generate_content(
                full_prompt,
                generation_config={"max_output_tokens": self.max_tokens},
            )
        )
        return response.text
