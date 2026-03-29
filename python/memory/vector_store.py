"""
Vector Memory Store — local semantic memory using sentence-transformers.
All data stays on disk. No cloud calls.

Usage:
    store = VectorStore("memory/vectors")
    await store.add("The user prefers dark mode", {"source": "preference"})
    results = await store.search("color theme preference", top_k=3)
"""

import json
import os
import logging
import asyncio
import numpy as np
from pathlib import Path
from typing import Optional

log = logging.getLogger("memory.vector")


class VectorStore:

    def __init__(self, storage_dir: str = "memory/vectors"):
        self.storage_dir = Path(storage_dir)
        self.storage_dir.mkdir(parents=True, exist_ok=True)
        self._model      = None
        self._entries    = []   # list of {"text": str, "embedding": list, "meta": dict}
        self._index_file = self.storage_dir / "index.json"
        self._load()

    def _get_model(self):
        if self._model is None:
            try:
                from sentence_transformers import SentenceTransformer
                self._model = SentenceTransformer("all-MiniLM-L6-v2")
                log.info("Loaded embedding model: all-MiniLM-L6-v2")
            except ImportError:
                log.warning("sentence-transformers not installed — vector search disabled. "
                            "Install: pip install sentence-transformers")
        return self._model

    def _load(self):
        if self._index_file.exists():
            try:
                with open(self._index_file) as f:
                    self._entries = json.load(f)
                log.info(f"Loaded {len(self._entries)} vector entries")
            except Exception as e:
                log.warning(f"Could not load vector index: {e}")

    def _save(self):
        try:
            with open(self._index_file, "w") as f:
                json.dump(self._entries, f)
        except Exception as e:
            log.warning(f"Could not save vector index: {e}")

    async def add(self, text: str, meta: dict = None):
        """Add a text entry with its embedding."""
        loop = asyncio.get_event_loop()
        model = self._get_model()
        if model is None:
            return

        embedding = await loop.run_in_executor(
            None, lambda: model.encode(text).tolist()
        )
        self._entries.append({
            "text":      text,
            "embedding": embedding,
            "meta":      meta or {},
        })
        self._save()

    async def search(self, query: str, top_k: int = 5) -> list[dict]:
        """Return top_k most relevant entries for a query."""
        model = self._get_model()
        if model is None or not self._entries:
            return []

        loop = asyncio.get_event_loop()
        q_emb = await loop.run_in_executor(
            None, lambda: model.encode(query)
        )

        def cosine_sim(a, b):
            a, b = np.array(a), np.array(b)
            return float(np.dot(a, b) / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))

        scored = [
            (cosine_sim(q_emb, e["embedding"]), e)
            for e in self._entries
        ]
        scored.sort(key=lambda x: x[0], reverse=True)

        return [
            {"text": e["text"], "meta": e["meta"], "score": round(score, 3)}
            for score, e in scored[:top_k]
            if score > 0.3
        ]

    def count(self) -> int:
        return len(self._entries)

    def clear(self):
        self._entries = []
        self._save()
