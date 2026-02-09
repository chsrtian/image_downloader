from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

import requests

from downloader.config import SafeSearch


@dataclass(frozen=True)
class BingImageResult:
    content_url: str
    host_page_url: Optional[str]
    name: Optional[str]
    encoding_format: Optional[str]
    width: Optional[int]
    height: Optional[int]


class BingImageSearchClient:
    def __init__(self, api_key: str, endpoint: str, market: str = "en-US", timeout_sec: int = 25):
        self.api_key = api_key
        self.endpoint = endpoint
        self.market = market
        self.timeout_sec = timeout_sec

    def search(
        self,
        query: str,
        count: int = 150,
        offset: int = 0,
        safesearch: SafeSearch = "Moderate",
        image_type: str = "Photo",
    ) -> Iterable[BingImageResult]:
        headers = {"Ocp-Apim-Subscription-Key": self.api_key}
        params = {
            "q": query,
            "mkt": self.market,
            "count": count,
            "offset": offset,
            "safeSearch": safesearch,
            "imageType": image_type,
        }

        resp = requests.get(self.endpoint, headers=headers, params=params, timeout=self.timeout_sec)
        resp.raise_for_status()
        payload = resp.json() or {}
        for item in payload.get("value", []) or []:
            yield BingImageResult(
                content_url=item.get("contentUrl"),
                host_page_url=item.get("hostPageUrl"),
                name=item.get("name"),
                encoding_format=item.get("encodingFormat"),
                width=item.get("width"),
                height=item.get("height"),
            )
