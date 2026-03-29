"""
Perception Module — captures current browser/screen state.
Returns a structured dict the Java orchestrator and LLM can reason over.
"""

import logging
from typing import Optional

log = logging.getLogger("perception.dom")


class DOMParser:

    def __init__(self, debug=False):
        self.debug = debug
        self._page = None

    def set_page(self, page):
        self._page = page

    async def capture(self) -> dict:
        """Capture full page state as structured dict."""
        if self._page is None:
            return self._mock_state()

        try:
            url   = self._page.url
            title = await self._page.title()
            text  = await self._extract_text()
            elems = await self._extract_elements()

            return {
                "url":      url,
                "title":    title,
                "text":     text[:3000],
                "elements": elems,
                "error":    None,
            }
        except Exception as e:
            log.error(f"Capture failed: {e}")
            return {"url": "error", "title": "", "text": "", "elements": [], "error": str(e)}

    async def _extract_text(self) -> str:
        """Get visible text content from page."""
        try:
            # Remove script/style noise, get readable text
            text = await self._page.evaluate("""() => {
                const clone = document.body.cloneNode(true);
                clone.querySelectorAll('script,style,nav,footer,header').forEach(e => e.remove());
                return clone.innerText.replace(/\\s+/g, ' ').trim();
            }""")
            return text
        except Exception:
            return ""

    async def _extract_elements(self) -> list:
        """Extract interactable elements as a structured list."""
        try:
            elements = await self._page.evaluate("""() => {
                const results = [];
                const selectors = 'a,button,input,select,textarea,[role=button],[role=link]';
                const nodes = document.querySelectorAll(selectors);
                let ref = 1;
                nodes.forEach(el => {
                    if (results.length >= 30) return;
                    const rect = el.getBoundingClientRect();
                    if (rect.width === 0 || rect.height === 0) return;
                    results.push({
                        ref:       '@e' + ref++,
                        tag:       el.tagName.toLowerCase(),
                        text:      (el.innerText || el.placeholder || el.value || el.getAttribute('aria-label') || '').trim().slice(0, 80),
                        role:      el.getAttribute('role') || el.tagName.toLowerCase(),
                        type:      el.type || '',
                        clickable: el.tagName !== 'INPUT' || el.type === 'submit' || el.type === 'button',
                        editable:  el.tagName === 'INPUT' || el.tagName === 'TEXTAREA' || el.tagName === 'SELECT',
                        x:         Math.round(rect.x),
                        y:         Math.round(rect.y),
                    });
                });
                return results;
            }""")
            return elements
        except Exception:
            return []

    def _mock_state(self) -> dict:
        return {
            "url":      "about:blank",
            "title":    "No page loaded",
            "text":     "",
            "elements": [],
            "error":    None,
        }
