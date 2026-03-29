"""
LLM Router — Ollama only, human-like navigation.
Fixes:
  - _task_is_just_open now catches order/buy/book intent
  - EXTRACT waits for page to settle before reading
  - Multi-step shortcut handles open+interact pattern cleanly
"""

import json
import re
import logging
import yaml
import asyncio
from pathlib import Path

from llm.ollama_client import OllamaClient

log = logging.getLogger("llm.router")

PLANNING_SYSTEM = """You control a web browser. Respond with ONE JSON action only.

Format (reply with this exact structure, no extra text):
{"action_type":"...","description":"...","target":"...","value":"...","answer":"..."}

action_type must be exactly one of:
NAVIGATE, CLICK, TYPE, PRESS, SCROLL, EXTRACT, DONE, FAIL

Rules:
- NAVIGATE: open a URL. target = full URL like https://swiggy.com
- TYPE: type into an input. target = CSS selector, value = text
- CLICK: click an element. target = visible text of the button or link
- PRESS: press a keyboard key. value = key name like Enter
- SCROLL: scroll the page. target = down or up
- EXTRACT: read the current page text
- DONE: task complete. answer = what to tell the user
- FAIL: cannot complete. description = why

If already on the right page, do NOT navigate again. Use CLICK or TYPE.
After typing a message, PRESS Enter to send it.
After pressing Enter, wait then EXTRACT to read the response.
Common input selectors:
  ChatGPT: #prompt-textarea
  Swiggy search: input[placeholder*="Search"]
  Generic: textarea, input[type="text"]
"""

CHAT_SYSTEM = "You are a helpful assistant. Answer clearly and concisely."
VISION_SYSTEM = "Describe or answer questions about the image clearly."

KNOWN_URLS = {
    "chatgpt":     "https://chatgpt.com",
    "chat gpt":    "https://chatgpt.com",
    "gemini":      "https://gemini.google.com",
    "claude":      "https://claude.ai",
    "google":      "https://google.com",
    "gmail":       "https://mail.google.com",
    "youtube":     "https://youtube.com",
    "github":      "https://github.com",
    "wikipedia":   "https://wikipedia.org",
    "reddit":      "https://reddit.com",
    "twitter":     "https://x.com",
    "x":           "https://x.com",
    "perplexity":  "https://perplexity.ai",
    "notion":      "https://notion.so",
    "discord":     "https://discord.com",
    "spotify":     "https://spotify.com",
    "netflix":     "https://netflix.com",
    "linkedin":    "https://linkedin.com",
    "instagram":   "https://instagram.com",
    "amazon":      "https://amazon.com",
    "swiggy":      "https://www.swiggy.com",
    "zomato":      "https://www.zomato.com",
    "flipkart":    "https://www.flipkart.com",
    "ollama":      "https://ollama.com",
}

# All words that mean "do something after opening" — these block the early DONE shortcut
ACTION_INTENT_WORDS = {
    "ask", "type", "click", "search", "find", "fill", "write", "send",
    "message", "tell", "make", "create", "get", "order", "buy", "book",
    "add", "select", "choose", "place", "purchase", "reserve", "download",
    "upload", "submit", "login", "sign", "pay", "checkout", "deliver",
    "schedule", "set", "change", "update", "delete", "share", "post",
    "comment", "like", "follow", "subscribe", "play", "watch", "read",
}

VALID_ACTIONS = {
    "NAVIGATE", "CLICK", "TYPE", "PRESS",
    "SCROLL", "EXTRACT", "DONE", "FAIL"
}


class LLMRouter:

    def __init__(self, config_path: str = "config/config.yaml"):
        cfg = self._load_config(config_path)
        ollama_cfg = cfg.get("models", {}).get("ollama", {})

        self.host     = ollama_cfg.get("host", "http://localhost:11434")
        self.fallback = ollama_cfg.get("fallback_model", "llama3.2")

        self.chat_model     = ollama_cfg.get("chat_model",     "llama3.2")
        self.planning_model = ollama_cfg.get("planning_model", "llama3.2")
        self.vision_model   = ollama_cfg.get("vision_model",   "llava")

        self._chat     = OllamaClient(self.host, self.chat_model,     self.fallback)
        self._planning = OllamaClient(self.host, self.planning_model, self.fallback)
        self._vision   = OllamaClient(self.host, self.vision_model,   self.fallback)

        self.mode = "local"
        log.info(f"Router ready — chat={self.chat_model}  "
                 f"planning={self.planning_model}  vision={self.vision_model}")

    def _load_config(self, path: str) -> dict:
        p = Path(path)
        if not p.exists():
            for parent in Path(__file__).parents:
                candidate = parent / "config" / "config.yaml"
                if candidate.exists():
                    p = candidate
                    break
        try:
            with open(p) as f:
                return yaml.safe_load(f) or {}
        except Exception as e:
            log.warning(f"Could not load config ({e}), using defaults")
            return {}

    async def plan(self, task: str, state: dict, history: list,
                   memory_context: str, model_mode: str, step: int) -> dict:

        role = self._detect_role(task, state, history)
        log.info(f"[step {step}] role={role}")

        # ── Pure chat ──────────────────────────────────────────────────────
        if role == "chat":
            try:
                answer = await self._chat.complete(CHAT_SYSTEM, task)
                return {"action_type": "DONE", "description": "Chat",
                        "target": "", "value": "", "answer": answer.strip(),
                        "model_used": self.chat_model}
            except Exception as e:
                return {"action_type": "FAIL", "description": str(e),
                        "target": "", "value": "", "answer": "", "model_used": self.chat_model}

        # ── Vision ─────────────────────────────────────────────────────────
        if role == "vision":
            try:
                answer = await self._vision.complete(VISION_SYSTEM, task)
                return {"action_type": "DONE", "description": "Vision",
                        "target": "", "value": "", "answer": answer.strip(),
                        "model_used": self.vision_model}
            except Exception as e:
                return {"action_type": "FAIL", "description": str(e),
                        "target": "", "value": "", "answer": "", "model_used": self.vision_model}

        # ── Deterministic shortcuts ────────────────────────────────────────
        shortcut = self._shortcut(task, state, history, step)
        if shortcut:
            shortcut["model_used"] = "shortcut"
            return shortcut

        # ── Loop detection ─────────────────────────────────────────────────
        if len(history) >= 2:
            a, b = history[-2], history[-1]
            if (a.get("action") == b.get("action")
                    and a.get("target") == b.get("target")
                    and not b.get("success", True)):
                return {"action_type": "FAIL",
                        "description": f"'{b.get('action')}' on '{b.get('target')}' failed twice.",
                        "target": "", "value": "", "answer": "",
                        "model_used": self.planning_model}

        # ── LLM planning ───────────────────────────────────────────────────
        prompt = self._build_prompt(task, state, history, step)
        try:
            raw    = await self._planning.complete(PLANNING_SYSTEM, prompt)
            action = self._parse_action(raw)

            # Block navigating to a page we're already on
            if action["action_type"] == "NAVIGATE":
                if self._same_site(state.get("url", ""), action["target"]):
                    log.info("Blocked redundant NAVIGATE")
                    reprompt = (
                        f"You are already on {state.get('url','')}.\n"
                        f"Task: {task}\n"
                        f"Do NOT use NAVIGATE. Use TYPE, CLICK, or SCROLL.\n"
                        f"ONE JSON action only:"
                    )
                    raw2   = await self._planning.complete(PLANNING_SYSTEM, reprompt)
                    action = self._parse_action(raw2)

            action["model_used"] = self.planning_model
            return action

        except Exception as e:
            log.error(f"Planning failed: {e}")
            return {"action_type": "FAIL", "description": str(e),
                    "target": "", "value": "", "answer": "",
                    "model_used": self.planning_model}

    # ── Shortcut engine ────────────────────────────────────────────────────

    def _shortcut(self, task: str, state: dict, history: list, step: int) -> dict | None:
        t               = task.lower()
        url             = state.get("url", "")
        history_actions = [h.get("action") for h in history]

        # ── "open X and [do Y]" — phase 1: navigate ───────────────────────
        open_then = re.match(
            r'(?:now\s+)?open\s+([\w\s]+?)\s+and\s+(?:then\s+)?(.+)',
            t, re.IGNORECASE
        )
        if open_then:
            site_name = open_then.group(1).strip()
            rest      = open_then.group(2).strip()
            site_url  = self._lookup_url(site_name)
            if site_url and not self._same_site(url, site_url):
                # Not there yet — navigate first
                return {"action_type": "NAVIGATE",
                        "description": f"Go to {site_name}",
                        "target": site_url, "value": "", "answer": ""}
            # Already there — fall through to LLM to handle the "do Y" part

        # ── Just navigated successfully, and task is ONLY "open X" ─────────
        if (history
                and history[-1].get("action") == "NAVIGATE"
                and history[-1].get("success")
                and self._task_is_just_open(t)):
            return {"action_type": "DONE", "description": "Opened",
                    "target": "", "value": "",
                    "answer": f"Opened {state.get('title','')} ({url})"}

        # ── Just typed → press Enter ───────────────────────────────────────
        if (history
                and history[-1].get("action") == "TYPE"
                and history[-1].get("success")
                and "PRESS" not in history_actions):
            return {"action_type": "PRESS", "description": "Send the message",
                    "target": "", "value": "Enter", "answer": ""}

        # ── Just pressed Enter → extract (with delay so page can respond) ──
        if (len(history) >= 2
                and history[-1].get("action") == "PRESS"
                and history[-1].get("success")
                and "EXTRACT" not in history_actions):
            # Only do the auto-extract shortcut for simple chat tasks
            # For complex tasks like ordering, let LLM decide what to do next
            if self._is_simple_ask_task(t):
                return {"action_type": "EXTRACT", "description": "Read the response",
                        "target": "", "value": "", "answer": ""}

        # ── Just extracted → done ──────────────────────────────────────────
        if (history
                and history[-1].get("action") == "EXTRACT"
                and history[-1].get("success")
                and self._is_simple_ask_task(t)):
            output = history[-1].get("output", "")
            # Clean up navigation chrome from extracted text
            clean = self._clean_extract(output)
            return {"action_type": "DONE", "description": "Got response",
                    "target": "", "value": "",
                    "answer": clean[:2000] if clean else "Done."}

        return None

    def _is_simple_ask_task(self, t: str) -> bool:
        """True if task is just asking a question on a page, not a multi-action workflow."""
        complex_words = {
            "order", "buy", "book", "purchase", "checkout", "pay", "add to cart",
            "reserve", "schedule", "sign up", "login", "create account",
            "fill form", "upload", "download", "submit form",
        }
        return not any(k in t for k in complex_words)

    def _clean_extract(self, text: str) -> str:
        """Remove common browser chrome from extracted page text."""
        if not text:
            return ""
        # Remove lines that are clearly navigation/cookie noise
        noise = ["skip to content", "cookie", "accept all", "reject",
                 "manage cookies", "privacy policy", "terms of service",
                 "we use cookies", "chat history"]
        lines = text.split(".")
        clean = [l for l in lines if not any(n in l.lower() for n in noise)]
        return ". ".join(clean).strip()

    def _task_is_just_open(self, t: str) -> bool:
        """True only if the task has NO action intent beyond opening a page."""
        words = set(re.findall(r'\w+', t))
        return not bool(words & ACTION_INTENT_WORDS)

    def _chat_selector(self, url: str) -> str:
        u = url.lower()
        if "chatgpt.com"       in u: return "#prompt-textarea"
        if "claude.ai"         in u: return 'div[contenteditable="true"]'
        if "gemini.google.com" in u: return 'rich-textarea div[contenteditable="true"]'
        if "perplexity.ai"     in u: return 'textarea[placeholder]'
        return "textarea"

    def _lookup_url(self, name: str) -> str | None:
        return KNOWN_URLS.get(name.strip().lower())

    # ── Role detection ─────────────────────────────────────────────────────

    def _detect_role(self, task: str, state: dict, history: list) -> str:
        t   = task.lower()
        url = state.get("url", "")

        if any(k in t for k in ["look at screen", "what's on screen", "read image"]):
            return "vision"

        interaction = ["ask it", "ask chatgpt", "ask claude", "ask gemini",
                       "type", "click", "send", "message", "fill", "submit",
                       "on the page", "in chatgpt", "in claude", "tell it",
                       "order", "buy", "book", "add to cart", "checkout"]
        if url and url not in ("about:blank", "") and any(k in t for k in interaction):
            return "planning"

        browser = ["open", "go to", "navigate", "browse", "visit",
                   ".com", ".org", ".app", ".io", "http"]
        chat_kw = ["what is", "who is", "explain", "tell me about", "how does",
                   "define", "summarize", "hello", "hi", "hey", "thanks",
                   "what are", "help me understand"]

        if any(k in t for k in chat_kw) and not any(k in t for k in browser):
            return "chat"

        return "planning"

    # ── Helpers ────────────────────────────────────────────────────────────

    def _same_site(self, url1: str, url2: str) -> bool:
        def domain(u):
            u = re.sub(r'^https?://', '', u.lower()).strip('/')
            return u.split('/')[0].replace('www.', '')
        try:
            return bool(url1) and bool(url2) and domain(url1) == domain(url2)
        except Exception:
            return False

    def _build_prompt(self, task, state, history, step) -> str:
        parts = [f"Task: {task}\n"]

        if history:
            parts.append("Already done:")
            for h in history:
                ok  = "OK" if h.get("success") else "FAIL"
                out = str(h.get("output", ""))[:120]
                parts.append(f"  [{ok}] {h.get('action','')} '{h.get('target','')}'"
                             + (f" → {out}" if out else ""))
            parts.append("")

        parts.append(f"Browser: {state.get('url','about:blank')} — {state.get('title','')}")

        text = state.get("text", "").strip()
        if text:
            parts.append(f"Page text: {text[:800]}")

        elements = state.get("elements", [])
        if elements:
            parts.append("Elements:")
            for el in elements[:15]:
                parts.append(f"  <{el.get('tag','?')}> '{el.get('text','')[:60]}'")

        parts.append(f"\nStep {step}/15. ONE JSON action:")
        return "\n".join(parts)

    def _parse_action(self, raw: str) -> dict:
        raw = raw.strip()
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.MULTILINE)
        raw = re.sub(r"\s*```\s*$",       "", raw, flags=re.MULTILINE)
        raw = raw.strip()
        try:
            return self._normalise(json.loads(raw))
        except json.JSONDecodeError:
            pass
        match = re.search(r'\{.*?\}', raw, re.DOTALL)
        if match:
            try:
                return self._normalise(json.loads(match.group()))
            except Exception:
                pass
        log.warning(f"Non-JSON: {raw[:200]}")
        return {"action_type": "FAIL",
                "description": f"LLM returned non-JSON: {raw[:80]}",
                "target": "", "value": "", "answer": ""}

    def _normalise(self, d: dict) -> dict:
        action = str(d.get("action_type", "FAIL")).upper().strip()
        if "|" in action:
            action = action.split("|")[0].strip()
        if action not in VALID_ACTIONS:
            log.warning(f"Invalid action '{action}' — defaulting to FAIL")
            action = "FAIL"
        return {
            "action_type": action,
            "description": str(d.get("description", "")),
            "target":      str(d.get("target", "")),
            "value":       str(d.get("value", "")),
            "answer":      str(d.get("answer", "")),
        }

    def get_model_config(self) -> dict:
        return {"chat": self.chat_model, "planning": self.planning_model,
                "vision": self.vision_model, "host": self.host}

    async def list_available_models(self) -> list[str]:
        return await self._chat.list_models()