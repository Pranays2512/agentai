#!/usr/bin/env python3
"""
Python IPC Server — opens a SEPARATE Chrome window for automation.
The user's existing Chrome tabs are NEVER touched.

Strategy:
  - Launch a second Chrome instance using a dedicated temp profile
  - This opens as a new visible window alongside the user's existing Chrome
  - All automation happens in that window only
  - When the agent stops, the automation window closes
  - User's Chrome session is completely untouched throughout
"""

import asyncio
import json
import argparse
import logging
import sys
import re
import subprocess
import os
import platform
import time
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from llm.router import LLMRouter
from perception.dom_parser import DOMParser

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
log = logging.getLogger("server")

SYSTEM = platform.system()

CHROME_PATHS = {
    "Darwin": [
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Chromium.app/Contents/MacOS/Chromium",
    ],
    "Linux": [
        "/usr/bin/google-chrome",
        "/usr/bin/chromium-browser",
        "/usr/bin/chromium",
        "/snap/bin/chromium",
    ],
    "Windows": [
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    ],
}

# Dedicated profile dir for the automation window — completely separate from the user's profile
AGENT_PROFILE_DIR = Path(tempfile.gettempdir()) / "agentai_automation_profile"
AGENT_DEBUG_PORT  = 9223  # Use 9223 so we never conflict with any existing CDP session


def find_chrome() -> str | None:
    for path in CHROME_PATHS.get(SYSTEM, []):
        if os.path.exists(path):
            return path
    return None


def launch_agent_chrome(chrome_path: str) -> subprocess.Popen:
    """
    Launch a SEPARATE Chrome window just for the agent.
    Uses its own profile dir and debug port — completely isolated from the user's Chrome.
    The user's existing Chrome window stays open and untouched.
    """
    AGENT_PROFILE_DIR.mkdir(parents=True, exist_ok=True)

    args = [
        chrome_path,
        f"--remote-debugging-port={AGENT_DEBUG_PORT}",
        f"--user-data-dir={AGENT_PROFILE_DIR}",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-popup-blocking",
        "--disable-translate",
        "--disable-features=Translate",
        "--window-size=1280,800",
        "--window-position=100,100",   # offset so it doesn't overlap user's Chrome exactly
        "--new-window",                # force open as a new window
    ]

    proc = subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    log.info(f"Agent Chrome window launched (PID {proc.pid}, port {AGENT_DEBUG_PORT})")
    log.info(f"Agent profile: {AGENT_PROFILE_DIR}")
    log.info("User's Chrome is untouched.")
    return proc


async def wait_for_cdp(port: int, timeout: int = 15) -> bool:
    import urllib.request
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            urllib.request.urlopen(f"http://localhost:{port}/json", timeout=1)
            return True
        except Exception:
            await asyncio.sleep(0.4)
    return False


class AgentServer:

    def __init__(self, host="127.0.0.1", port=7700, debug=False):
        self.host         = host
        self.port         = port
        self.debug        = debug
        self.router       = LLMRouter(config_path="../config/config.yaml")
        self.perception   = DOMParser(debug=debug)
        self._page        = None
        self._chrome_proc = None

    async def start(self):
        await self._start_browser()
        server = await asyncio.start_server(self._handle_client, self.host, self.port)
        log.info(f"Python IPC server on {self.host}:{self.port}")
        print(f"[server] Listening on {self.host}:{self.port}", flush=True)
        async with server:
            try:
                await server.serve_forever()
            finally:
                await self._cleanup()

    async def _start_browser(self):
        """
        Open a dedicated agent Chrome window.
        Never touches the user's existing Chrome.
        """
        chrome_path = find_chrome()

        if not chrome_path:
            log.warning("Chrome not found — using headless Playwright fallback")
            await self._start_headless()
            return

        log.info(f"Chrome found: {chrome_path}")
        print("[agent] Opening a dedicated automation Chrome window...", flush=True)
        print("[agent] Your existing Chrome tabs are untouched.", flush=True)

        self._chrome_proc = launch_agent_chrome(chrome_path)

        log.info("Waiting for agent Chrome to be ready...")
        ready = await wait_for_cdp(AGENT_DEBUG_PORT, timeout=15)

        if not ready:
            log.warning("Agent Chrome not ready in time — falling back to headless")
            await self._start_headless()
            return

        try:
            from playwright.async_api import async_playwright
            self._pw = await async_playwright().start()
            self._browser = await self._pw.chromium.connect_over_cdp(
                f"http://localhost:{AGENT_DEBUG_PORT}"
            )

            # Use the default context/page that Chrome opened
            contexts = self._browser.contexts
            if contexts and contexts[0].pages:
                self._page = contexts[0].pages[0]
            else:
                ctx        = await self._browser.new_context()
                self._page = await ctx.new_page()

            self.perception.set_page(self._page)

            # Start on a blank page — ready for instructions
            await self._page.goto("about:blank", wait_until="commit")
            log.info("Agent Chrome window ready — connected via CDP")
            print("[agent] Automation Chrome window is open and ready.", flush=True)

        except Exception as e:
            log.warning(f"CDP connect failed ({e}) — falling back to headless")
            await self._start_headless()

    async def _start_headless(self):
        """Fallback headless browser — used if Chrome isn't found."""
        try:
            from playwright.async_api import async_playwright
            self._pw      = await async_playwright().start()
            self._browser = await self._pw.chromium.launch(
                headless=True,
                args=["--no-sandbox", "--disable-dev-shm-usage"],
            )
            ctx        = await self._browser.new_context(viewport={"width": 1280, "height": 800})
            self._page = await ctx.new_page()
            self.perception.set_page(self._page)
            await self._page.goto("about:blank", wait_until="commit")
            log.info("Headless browser ready (fallback)")
        except Exception as e:
            log.error(f"Headless browser also failed: {e}")

    async def _cleanup(self):
        """Close the agent Chrome window when the server stops."""
        if self._chrome_proc:
            log.info("Closing agent Chrome window...")
            self._chrome_proc.terminate()
            try:
                self._chrome_proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self._chrome_proc.kill()

    async def _handle_client(self, reader, writer):
        addr = writer.get_extra_info("peername")
        log.info(f"Java connected from {addr}")
        leftover = ""
        try:
            while True:
                chunk = await reader.read(4096)
                if not chunk:
                    break
                leftover += chunk.decode("utf-8", errors="replace")
                while "\n" in leftover:
                    line, leftover = leftover.split("\n", 1)
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        msg = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    response = await self._dispatch(msg)
                    writer.write((json.dumps(response) + "\n").encode())
                    await writer.drain()
        except Exception as e:
            log.error(f"Client error: {e}")
        finally:
            writer.close()

    async def _dispatch(self, msg: dict) -> dict:
        t = msg.get("type", "")
        try:
            if t == "get_state": return await self._get_state()
            if t == "plan":      return await self._plan(msg)
            if t == "execute":   return await self._execute(msg)
            return {"success": False, "error": f"Unknown type: {t}"}
        except Exception as e:
            log.error(f"Dispatch error ({t}): {e}")
            return {"success": False, "error": str(e)}

    async def _get_state(self) -> dict:
        return await self.perception.capture()

    async def _plan(self, msg: dict) -> dict:
        return await self.router.plan(
            task=msg.get("task", ""),
            state=msg.get("state", {}),
            history=msg.get("history", []),
            memory_context=msg.get("memory_context", ""),
            model_mode=msg.get("model_mode", "auto"),
            step=msg.get("step", 1),
        )

    async def _execute(self, msg: dict) -> dict:
        action = msg.get("action_type", "").upper()
        target = msg.get("target", "").strip()
        value  = msg.get("value",  "").strip()

        if self._page is None:
            return {"success": True, "output": f"[mock] {action} '{target}'"}

        try:
            if action == "NAVIGATE":
                url = self._resolve_url(target)
                if not url:
                    return {"success": False, "error": f"Cannot resolve URL: '{target}'"}
                log.info(f"Navigating to: {url}")
                await self._page.goto(url, wait_until="domcontentloaded", timeout=20000)
                await asyncio.sleep(0.8)
                title = await self._page.title()
                return {"success": True,
                        "output": f"Navigated to {self._page.url} — title: '{title}'"}

            elif action == "SEARCH_GOOGLE":
                await self._page.goto("https://www.google.com", wait_until="domcontentloaded")
                await asyncio.sleep(0.4)
                await self._page.fill('textarea[name="q"], input[name="q"]', target)
                await asyncio.sleep(0.2)
                await self._page.keyboard.press("Enter")
                await self._page.wait_for_load_state("domcontentloaded")
                await asyncio.sleep(0.6)
                return {"success": True,
                        "output": f"Searched '{target}' — {await self._page.title()}"}

            elif action == "CLICK":
                clicked = False
                for strategy in [
                    lambda: self._page.get_by_text(target, exact=False).first.click(timeout=3000),
                    lambda: self._page.get_by_role("link", name=re.compile(target, re.I)).first.click(timeout=3000),
                    lambda: self._page.click(target, timeout=3000),
                ]:
                    try:
                        await strategy()
                        clicked = True
                        break
                    except Exception:
                        continue
                if not clicked:
                    return {"success": False, "error": f"Could not click: '{target}'"}
                await asyncio.sleep(0.5)
                try:
                    await self._page.wait_for_load_state("domcontentloaded", timeout=5000)
                except Exception:
                    pass
                return {"success": True, "output": f"Clicked '{target}'"}

            elif action == "TYPE":
                await self._page.fill(target, value)
                return {"success": True, "output": f"Typed '{value}' into {target}"}

            elif action == "PRESS":
                key = value if value else target
                await self._page.keyboard.press(key)
                await asyncio.sleep(0.3)
                return {"success": True, "output": f"Pressed {key}"}

            elif action == "SCROLL":
                delta = 500 if target.lower() == "down" else -500
                await self._page.evaluate(
                    f"window.scrollBy({{top:{delta},behavior:'smooth'}})")
                await asyncio.sleep(0.3)
                return {"success": True, "output": f"Scrolled {target}"}

            elif action == "EXTRACT":
                content = await self._page.evaluate("""() => {
                    const c = document.body.cloneNode(true);
                    c.querySelectorAll('script,style,nav,footer,header,[aria-hidden]')
                     .forEach(e => e.remove());
                    return c.innerText.replace(/\\s+/g,' ').trim();
                }""")
                if not content.strip():
                    return {"success": False, "error": "Page appears empty"}
                return {"success": True, "output": content[:3000]}

            elif action == "BACK":
                await self._page.go_back(wait_until="domcontentloaded")
                return {"success": True, "output": "Went back"}

            else:
                return {"success": False, "error": f"Unknown action: {action}"}

        except Exception as e:
            return {"success": False, "error": str(e)}

    def _resolve_url(self, raw: str) -> str:
        if not raw:
            return ""
        raw = raw.strip().strip('"').strip("'")
        if re.match(r'^https?://', raw):
            return raw
        if re.match(r'^[\w\-]+\.(com|org|net|io|app|ai|dev|co|uk|de|fr|gov|edu)', raw):
            return "https://" + raw
        if re.match(r'^[\w\-]+$', raw):
            return "https://" + raw + ".com"
        return ""


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--host",  default="127.0.0.1")
    parser.add_argument("--port",  default=7700, type=int)
    parser.add_argument("--debug", action="store_true")
    args = parser.parse_args()
    await AgentServer(host=args.host, port=args.port, debug=args.debug).start()

if __name__ == "__main__":
    asyncio.run(main())