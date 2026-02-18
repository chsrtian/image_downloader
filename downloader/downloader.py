from __future__ import annotations

import csv
import io
import json
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Optional
from urllib.parse import urlparse

import requests
from PIL import Image
from tqdm import tqdm

# Optional OCR watermark filtering
try:
    import pytesseract  # type: ignore
except Exception:  # pragma: no cover
    pytesseract = None

from downloader.config import AppConfig, ImageType, SafeSearch
from downloader.providers.bing import BingImageSearchClient
from downloader.providers.ddg import DuckDuckGoImageSearchClient
from downloader.utils import ensure_dir, sha256_bytes, slugify

# New imports for 4-layer deduplication
from downloader.duplicate_registry import DuplicateRegistry
from downloader.phash import compute_dhash
from downloader.quality import is_blurry, detect_watermark_ocr, validate_dimensions


@dataclass
class DownloadStats:
    requested: int = 0
    downloaded: int = 0
    skipped: int = 0
    failed: int = 0


def _is_allowed_ext(image_type: ImageType, fmt: Optional[str]) -> bool:
    if image_type == "any":
        return True
    if not fmt:
        return False
    fmt = fmt.lower()
    if image_type == "jpg":
        return fmt in {"jpeg", "jpg"}
    if image_type == "png":
        return fmt == "png"
    return True


def _choose_ext(fmt: Optional[str], fallback: str = "jpg") -> str:
    if not fmt:
        return fallback
    fmt = fmt.lower()
    if fmt in {"jpeg", "jpg"}:
        return "jpg"
    if fmt == "png":
        return "png"
    return fallback


def _validate_min_dimensions(img_bytes: bytes, min_w: int, min_h: int) -> bool:
    if min_w <= 0 and min_h <= 0:
        return True
    try:
        with Image.open(io.BytesIO(img_bytes)) as im:
            w, h = im.size
            return (w >= min_w) and (h >= min_h)
    except Exception:
        return False


def download_query(
    *,
    query: str,
    out_root: Path,
    cfg: AppConfig,
    provider: str = "ddg",
    api_key: str = "",
    limit: Optional[int] = None,
    safesearch: Optional[SafeSearch] = None,
    image_type: Optional[ImageType] = None,
    min_width: Optional[int] = None,
    min_height: Optional[int] = None,
    progress_cb=None,
    use_cache: bool = True,
    dataset_name: Optional[str] = None,
    cancel_cb=None,
) -> DownloadStats:
    """Download images with 4-layer deduplication + quality validation."""
    
    limit = int(limit if limit is not None else cfg.limit)
    safesearch = safesearch or cfg.safesearch
    image_type = image_type or cfg.image_type
    min_width = int(min_width if min_width is not None else cfg.min_width)
    min_height = int(min_height if min_height is not None else cfg.min_height)

    query_slug = slugify(dataset_name) if dataset_name else slugify(query)

    # If user accidentally passes an out_root that already ends with the query folder,
    # avoid creating a duplicate nested folder.
    if out_root.name.lower() == query_slug.lower():
        query_dir = out_root
    else:
        query_dir = out_root / query_slug
    ensure_dir(query_dir)

    provider = (provider or cfg.provider or "ddg").strip().lower()

    cache_dir = Path.cwd() / f".cache_{provider}" / query_slug
    ensure_dir(cache_dir)

    # ═══════════════════════════════════════════════════════════════
    #  LAYER 1-3: Initialize DuplicateRegistry (thread-safe)
    # ═══════════════════════════════════════════════════════════════
    enable_bktree = cfg.enable_bktree or len(list(query_dir.glob("*"))) > 10000
    registry = DuplicateRegistry(
        cache_dir=cache_dir,
        hamming_threshold=cfg.hamming_threshold,
        enable_bktree=enable_bktree
    )

    def iter_results() -> Iterable[tuple[str, Optional[str], Optional[int], Optional[int]]]:
        if provider == "bing":
            client = BingImageSearchClient(
                api_key=api_key,
                endpoint=cfg.bing.endpoint,
                market=cfg.bing.market,
                timeout_sec=cfg.timeout_sec,
            )

            # Bing API max count per request is typically 150.
            batch_size = 150

            remaining = limit
            offset = 0
            while remaining > 0:
                count = min(batch_size, remaining)
                for r in client.search(
                    query=query,
                    count=count,
                    offset=offset,
                    safesearch=safesearch,
                    image_type="Photo",
                ):
                    yield (r.content_url, r.encoding_format, r.width, r.height)
                offset += count
                remaining -= count
                if cfg.sleep_between_requests_sec:
                    time.sleep(cfg.sleep_between_requests_sec)
        else:
            # DDG has no official SafeSearch switch exposed in duckduckgo_search;
            # we keep the flag for CLI compatibility.
            client = DuckDuckGoImageSearchClient(timeout_sec=cfg.timeout_sec)

            # ddg max_results is a best-effort; request a bit more than limit for better yield.
            # Ask for more than limit because DDG links often fail or are filtered.
            for r in client.search(query=query, max_results=min(max(100, limit * 5), 2000)):
                # ddg doesn't provide reliable encoding format; infer later from bytes if needed.
                yield (r.image_url, None, r.width, r.height)

    session = requests.Session()
    adapter = requests.adapters.HTTPAdapter(pool_connections=cfg.concurrency, pool_maxsize=cfg.concurrency)
    session.mount("http://", adapter)
    session.mount("https://", adapter)

    stats = DownloadStats()

    blocked = {d.lower().lstrip(".") for d in (cfg.blocked_domains or [])}

    def _url_domain(url: str) -> str:
        try:
            host = (urlparse(url).hostname or "").lower()
        except Exception:
            return ""
        host = host.lstrip(".")
        if host.startswith("www."):
            host = host[4:]
        return host

    def _is_blocked(url: str) -> bool:
        host = _url_domain(url)
        if not host:
            return False
        for d in blocked:
            if host == d or host.endswith("." + d):
                return True
        return False

    def _domain_tag(url: str) -> str:
        host = _url_domain(url)
        if not host:
            return "src"
        parts = host.split(".")
        if len(parts) >= 2:
            base = parts[-2]
        else:
            base = parts[0]
        # keep safe characters
        base = "".join(ch for ch in base if ch.isalnum())
        return (base[:12] or "src")

    watermark_keywords = [k.lower() for k in (cfg.watermark_keywords or []) if str(k).strip()]

    sources_csv = query_dir / "sources.csv"

    def _append_source_row(filename: str, url: str, domain_tag: str, sha: str) -> None:
        try:
            new_file = not sources_csv.exists()
            with sources_csv.open("a", newline="", encoding="utf-8") as f:
                w = csv.writer(f)
                if new_file:
                    w.writerow(["filename", "domain_tag", "sha256", "url"])
                w.writerow([filename, domain_tag, sha, url])
        except Exception:
            pass

    # ═══════════════════════════════════════════════════════════════
    #  Modified fetch_one: Integrate all 4 layers
    # ═══════════════════════════════════════════════════════════════
    def fetch_one(idx: int, url: str, fmt: Optional[str]) -> tuple[bool, str]:
        """
        Download and validate single image with 4-layer pipeline.
        
        Returns:
            (success, reason) tuple
        """
        # Pre-check: blocked domain
        if _is_blocked(url):
            return (False, "blocked_domain")
        
        # ─────────────────────────────────────────────────────────
        #  LAYER 1: URL Deduplication (thread-safe)
        # ─────────────────────────────────────────────────────────
        if registry.is_url_seen(url):
            return (False, "seen_url")

        for attempt in range(cfg.retries + 1):
            try:
                resp = session.get(url, timeout=cfg.timeout_sec, stream=True)
                if resp.status_code >= 400:
                    raise requests.HTTPError(f"HTTP {resp.status_code}")
                content = resp.content
                if not content:
                    return (False, "empty")

                # ─────────────────────────────────────────────────────
                #  LAYER 2 + 3: Content Hash Deduplication (thread-safe)
                # ─────────────────────────────────────────────────────
                sha = sha256_bytes(content)
                dhash_val = compute_dhash(content)
                
                is_dup, dup_reason = registry.check_content(content, sha, dhash_val)
                if is_dup:
                    return (False, dup_reason)

                # Decode image (required for quality checks + format conversion)
                decoded_image = None
                detected_fmt = fmt
                try:
                    with Image.open(io.BytesIO(content)) as im:
                        decoded_image = im.copy()
                        detected_fmt = (im.format or "").lower() or None
                except Exception:
                    return (False, "decode_error")

                # ─────────────────────────────────────────────────────
                #  LAYER 4: Quality Validation
                # ─────────────────────────────────────────────────────
                
                # 4a. Dimension validation (with aspect ratio)
                aspect_ratio_range = (cfg.aspect_ratio_min, cfg.aspect_ratio_max) if cfg.aspect_ratio_min > 0 else None
                valid, reason = validate_dimensions(
                    content, 
                    min_width=min_width, 
                    min_height=min_height,
                    aspect_ratio_range=aspect_ratio_range
                )
                if not valid:
                    return (False, reason)
                
                # 4b. Blur detection (if enabled)
                if cfg.blur_detection_enabled:
                    if is_blurry(content, threshold=cfg.blur_threshold):
                        return (False, "blur_detected")
                
                # 4c. OCR watermark detection (if enabled - uses existing logic)
                if cfg.watermark_ocr_enabled and watermark_keywords:
                    if detect_watermark_ocr(
                        content, 
                        keywords=watermark_keywords,
                        tesseract_cmd=cfg.tesseract_cmd
                    ):
                        return (False, "watermark_ocr")

                # ─────────────────────────────────────────────────────
                #  Format Conversion (if needed)
                # ─────────────────────────────────────────────────────
                if image_type == "jpg":
                    try:
                        im = decoded_image
                        if im is None:
                            with Image.open(io.BytesIO(content)) as _im:
                                im = _im.copy()
                        if im.mode not in ("RGB", "L"):
                            im = im.convert("RGB")
                        out_bytes_io = io.BytesIO()
                        im.save(out_bytes_io, format="JPEG", quality=92, optimize=True)
                        content = out_bytes_io.getvalue()
                        detected_fmt = "jpeg"
                    except Exception:
                        return (False, "type_filter")
                elif image_type == "png":
                    if (detected_fmt or "").lower() != "png":
                        return (False, "type_filter")

                # ─────────────────────────────────────────────────────
                #  Save to Disk
                # ─────────────────────────────────────────────────────
                ext = _choose_ext(detected_fmt, fallback="jpg")

                # Monotonic counter for unique filenames
                counter_path = query_dir / ".counter"
                try:
                    n = int(counter_path.read_text(encoding="utf-8").strip())
                except Exception:
                    n = 0
                n += 1
                counter_path.write_text(str(n), encoding="utf-8")

                tag = _domain_tag(url)
                filename = f"{n:05d}_{tag}_{sha[:12]}.{ext}"
                out_path = query_dir / filename
                out_path.write_bytes(content)

                _append_source_row(filename=filename, url=url, domain_tag=tag, sha=sha)

                if progress_cb is not None:
                    try:
                        progress_cb({
                            "event": "downloaded",
                            "idx": idx,
                            "url": url,
                            "file": str(out_path),
                        })
                    except Exception:
                        pass

                return (True, "ok")
            
            except Exception as e:
                if attempt >= cfg.retries:
                    msg = f"{type(e).__name__}: {e}".strip()
                    return (False, f"error:{msg}" if msg else "error")
                time.sleep(0.4 * (attempt + 1))

        return (False, "error")

    # ═══════════════════════════════════════════════════════════════
    #  PHASE 1: Candidate Collection (over-provision 2-3x)
    # ═══════════════════════════════════════════════════════════════
    candidates: list[tuple[int, str, Optional[str]]] = []
    idx = 0
    
    # Adaptive multiplier based on cache size
    cache_stats = registry.get_stats()
    if cfg.strict_unique_count:
        if cache_stats["urls"] < 100:
            multiplier = 3.0  # Cold start: more buffer needed
        else:
            multiplier = 2.0  # Warm cache: less buffer needed
        desired_candidates = int(limit * multiplier)
    else:
        desired_candidates = limit
    
    max_scan = max(desired_candidates * 3, limit * 20, 1000)

    for (url, fmt, _w, _h) in iter_results():
        if cancel_cb is not None and cancel_cb():
            if progress_cb is not None:
                try:
                    progress_cb({"event": "cancelled"})
                except Exception:
                    pass
            break
        
        if not url:
            continue

        # Pre-filter blocked domains
        if _is_blocked(url):
            if progress_cb is not None:
                try:
                    progress_cb({"event": "item_done", "ok": False, "reason": "blocked_domain"})
                except Exception:
                    pass
            idx += 1
            if idx >= max_scan:
                break
            continue

        # Pre-filter seen URLs (check cache, don't add yet)
        if url in registry.url_cache:
            if progress_cb is not None:
                try:
                    progress_cb({"event": "item_done", "ok": False, "reason": "seen_url"})
                except Exception:
                    pass
            idx += 1
            if idx >= max_scan:
                break
            continue

        idx += 1
        candidates.append((idx, url, fmt))
        
        if len(candidates) >= desired_candidates:
            break
        if idx >= max_scan:
            break

    stats.requested = limit  # User's requested count

    # ═══════════════════════════════════════════════════════════════
    #  PHASE 2: Concurrent Download with Early Exit
    # ═══════════════════════════════════════════════════════════════
    downloaded_count = 0
    download_lock = threading.Lock()
    
    def should_continue() -> bool:
        """Check if we need more downloads."""
        if not cfg.strict_unique_count:
            return True
        with download_lock:
            return downloaded_count < limit

    with ThreadPoolExecutor(max_workers=cfg.concurrency) as ex:
        futures = {}
        
        # Submit all candidates
        for (i, u, f) in candidates:
            if not should_continue():
                break
            futures[ex.submit(fetch_one, i, u, f)] = (i, u)
        
        for fut in tqdm(as_completed(futures), total=len(futures), desc=f"Downloading ({query})"):
            if cancel_cb is not None and cancel_cb():
                if progress_cb is not None:
                    try:
                        progress_cb({"event": "cancelled"})
                    except Exception:
                        pass
                # Cancel remaining futures
                for f in futures:
                    f.cancel()
                break
            
            ok, reason = fut.result()
            
            if progress_cb is not None:
                try:
                    progress_cb({"event": "item_done", "ok": ok, "reason": reason})
                except Exception:
                    pass
            
            if ok:
                with download_lock:
                    downloaded_count += 1
                    stats.downloaded += 1
                
                # Early exit when target reached
                if cfg.strict_unique_count and downloaded_count >= limit:
                    # Cancel remaining futures
                    for f in futures:
                        f.cancel()
                    break
            else:
                if reason in {
                    "seen_url", "sha256_dup", "perceptual_dup", "dup_hash",
                    "type_filter", "min_width", "min_height", "aspect_ratio", "min_dim",
                    "blocked_domain", "watermark_ocr", "blur_detected", "decode_error"
                }:
                    stats.skipped += 1
                else:
                    stats.failed += 1

    # ═══════════════════════════════════════════════════════════════
    #  Persist Registry (atomic save)
    # ═══════════════════════════════════════════════════════════════
    if use_cache:
        registry.persist()

    return stats