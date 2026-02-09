from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from ddgs import DDGS


@dataclass(frozen=True)
class DDGImageResult:
    image_url: str
    source: Optional[str] = None
    title: Optional[str] = None
    width: Optional[int] = None
    height: Optional[int] = None


class DuckDuckGoImageSearchClient:
    """No-key DuckDuckGo image search.

    Note: This relies on the public website and may rate-limit or change over time.
    """

    def __init__(self, timeout_sec: int = 20):
        self.timeout_sec = timeout_sec

    def search(self, query: str, max_results: int = 200) -> Iterable[DDGImageResult]:
        # DDGS is a context manager in recent versions.
        with DDGS(timeout=self.timeout_sec) as ddgs:
            for item in ddgs.images(query, max_results=max_results) or []:
                # Typical keys: image, thumbnail, url, height, width, title, source
                url = item.get("image") or item.get("url")
                if not url:
                    continue
                yield DDGImageResult(
                    image_url=url,
                    source=item.get("source"),
                    title=item.get("title"),
                    width=item.get("width"),
                    height=item.get("height"),
                )
