from __future__ import annotations

import itertools
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional

from downloader.config import AppConfig, ImageType, SafeSearch
from downloader.downloader import download_query
from downloader.utils import slugify


@dataclass
class FillResult:
    target: int
    downloaded_total: int
    runs: list[dict]


def build_query_variations(query: str) -> list[str]:
    q = query.strip()
    if not q:
        return []

    suffixes = [
        "",
        "plant",
        "photo",
        "close up",
        "macro",
        "high resolution",
        "wallpaper",
        "in nature",
        "habitat",
        "leaf",
        "flower",
        "fruit",
        "seed",
        "stem",
    ]

    vars_: list[str] = []
    for s in suffixes:
        s = s.strip()
        vars_.append(q if not s else f"{q} {s}")

    # de-dupe while preserving order
    seen = set()
    out = []
    for v in vars_:
        k = v.lower()
        if k in seen:
            continue
        seen.add(k)
        out.append(v)
    return out


def fill_to_target(
    *,
    query: str,
    out_root: Path,
    cfg: AppConfig,
    provider: str,
    api_key: str = "",
    target: int,
    safesearch: Optional[SafeSearch] = None,
    image_type: Optional[ImageType] = None,
    min_width: Optional[int] = None,
    min_height: Optional[int] = None,
    use_cache: bool = True,
    progress_cb=None,
    cancel_cb=None,
) -> FillResult:
    """Try multiple query variations until we reach `target` downloads.

    Notes:
    - Works best with provider=ddg.
    - Uses the existing caching/dedup so the folder accumulates unique images.
    """

    target = int(target)
    if target <= 0:
        raise ValueError("target must be > 0")

    safesearch = safesearch or cfg.safesearch
    image_type = image_type or cfg.image_type
    min_width = int(min_width if min_width is not None else cfg.min_width)
    min_height = int(min_height if min_height is not None else cfg.min_height)

    variations = build_query_variations(query)
    if not variations:
        raise ValueError("query is required")

    downloaded_total = 0
    runs: list[dict] = []

    for i, qv in enumerate(variations, start=1):
        if cancel_cb is not None and cancel_cb():
            break
        remaining = target - downloaded_total
        if remaining <= 0:
            break

        if progress_cb is not None:
            try:
                progress_cb({
                    "event": "variant_start",
                    "variant": qv,
                    "variant_idx": i,
                    "variants_total": len(variations),
                    "remaining": remaining,
                })
            except Exception:
                pass

        stats = download_query(
            query=qv,
            out_root=out_root,
            cfg=cfg,
            provider=provider,
            api_key=api_key,
            limit=remaining,
            safesearch=safesearch,
            image_type=image_type,
            min_width=min_width,
            min_height=min_height,
            use_cache=use_cache,
            progress_cb=progress_cb,
            dataset_name=query,
            cancel_cb=cancel_cb,
        )

        downloaded_total += stats.downloaded
        runs.append({
            "query": qv,
            "requested": stats.requested,
            "downloaded": stats.downloaded,
            "skipped": stats.skipped,
            "failed": stats.failed,
        })

        if progress_cb is not None:
            try:
                progress_cb({
                    "event": "variant_done",
                    "variant": qv,
                    "downloaded_total": downloaded_total,
                    "target": target,
                })
            except Exception:
                pass

    return FillResult(target=target, downloaded_total=downloaded_total, runs=runs)
