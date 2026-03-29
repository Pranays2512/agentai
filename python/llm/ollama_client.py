"""
Ollama client — local LLM inference. No API key needed.
Start: ollama serve
Pull:  ollama pull llama3.2
       ollama pull llava        (for vision)
       ollama pull mistral      (for fallback)
"""

import json
import logging
import asyncio
import urllib.request
import urllib.error
from typing import Optional

log = logging.getLogger("llm.ollama")


class OllamaClient:

    def __init__(self, host: str = "http://localhost:11434",
                 model: str = "llama3.2", fallback: str = "mistral"):
        self.host     = host.rstrip("/")
        self.model    = model
        self.fallback = fallback

    async def complete(self, system: str, prompt: str) -> str:
        """Text completion — uses /api/generate."""
        full_prompt = f"{system}\n\n{prompt}"
        try:
            return await self._call_generate(self.model, full_prompt)
        except Exception as e:
            log.warning(f"Model '{self.model}' failed ({e}), trying fallback '{self.fallback}'")
            return await self._call_generate(self.fallback, full_prompt)

    async def complete_vision(self, system: str, prompt: str, image_b64: str) -> str:
        """Vision completion — sends base64 image to a vision model."""
        full_prompt = f"{system}\n\n{prompt}"
        try:
            return await self._call_generate(self.model, full_prompt, image_b64=image_b64)
        except Exception as e:
            log.warning(f"Vision model '{self.model}' failed: {e}")
            raise

    async def _call_generate(self, model: str, prompt: str,
                              image_b64: Optional[str] = None) -> str:
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(
            None, self._sync_generate, model, prompt, image_b64
        )

    def _sync_generate(self, model: str, prompt: str,
                       image_b64: Optional[str] = None) -> str:
        payload: dict = {
            "model":  model,
            "prompt": prompt,
            "stream": False,
            "options": {"temperature": 0.2, "num_predict": 1024},
        }
        if image_b64:
            payload["images"] = [image_b64]

        body = json.dumps(payload).encode("utf-8")
        req  = urllib.request.Request(
            f"{self.host}/api/generate",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read())
                return data.get("response", "")
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="ignore")
            raise RuntimeError(
                f"Ollama HTTP {e.code} for model '{model}': {detail}\n"
                f"→ Make sure the model is pulled: ollama pull {model}"
            )
        except urllib.error.URLError as e:
            raise RuntimeError(
                f"Cannot reach Ollama at {self.host}: {e.reason}\n"
                f"→ Start it with: ollama serve"
            )

    async def list_models(self) -> list[str]:
        """Return names of all locally available models."""
        loop = asyncio.get_event_loop()
        try:
            def _fetch():
                req = urllib.request.Request(f"{self.host}/api/tags")
                with urllib.request.urlopen(req, timeout=5) as r:
                    return json.loads(r.read()).get("models", [])
            models = await loop.run_in_executor(None, _fetch)
            return [m["name"] for m in models]
        except Exception:
            return []

    async def is_available(self) -> bool:
        return len(await self.list_models()) >= 0