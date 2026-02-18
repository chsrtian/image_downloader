from __future__ import annotations

import re
from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, Field


SafeSearch = Literal["Off", "Moderate", "Strict"]
ImageType = Literal["jpg", "png", "any"]


class BingConfig(BaseModel):
    endpoint: str = "https://api.bing.microsoft.com/v7.0/images/search"
    market: str = "en-US"


class AppConfig(BaseModel):
    provider: str = "ddg"
    out_dir: str = str(Path.cwd() / "images")

    # Domain blocklist to reduce watermarked/stock-preview images.
    blocked_domains: list[str] = []

    # OCR-based watermark filtering (requires Tesseract installed on Windows + pytesseract).
    watermark_ocr_enabled: bool = False
    watermark_keywords: list[str] = [
        "shutterstock",
        "getty",
        "gettyimages",
        "istock",
        "alamy",
        "dreamstime",
        "depositphotos",
        "123rf",
        "adobe stock",
        "stock",
        "preview",
        "watermark",
    ]

    # Optional: set if tesseract.exe is not on PATH.
    # Example: C:/Program Files/Tesseract-OCR/tesseract.exe
    tesseract_cmd: Optional[str] = None

    limit: int = 250
    concurrency: int = 12
    timeout_sec: int = 25
    retries: int = 3
    sleep_between_requests_sec: float = 0.0

    image_type: ImageType = "jpg"
    min_width: int = 0
    min_height: int = 0
    safesearch: SafeSearch = "Moderate"

    bing: BingConfig = Field(default_factory=BingConfig)
    
    # ──────────────────────────────────────────────────────────────
    #  NEW: Deduplication + Quality Settings
    # ──────────────────────────────────────────────────────────────
    
    # Perceptual hash threshold (3=strict, 5=balanced, 7=lenient)
    hamming_threshold: int = 5
    
    # Blur detection settings
    blur_detection_enabled: bool = False  # Set to True to enable
    blur_threshold: float = 100.0  # 50=strict, 100=balanced, 200=lenient
    
    # Aspect ratio range (reject extreme panoramas/banners)
    aspect_ratio_min: float = 0.5  # Reject if width/height < 0.5
    aspect_ratio_max: float = 2.0  # Reject if width/height > 2.0
    
    # Guarantee exactly N unique images (over-provision candidates)
    strict_unique_count: bool = True
    
    # Enable BK-tree for large datasets (>10K images)
    enable_bktree: bool = False  # Auto-enabled if dataset exceeds threshold


def load_config(path: Path) -> AppConfig:
    if not path.exists():
        return AppConfig()
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return AppConfig.model_validate(data)


_msys_drive_re = re.compile(r"^/([a-zA-Z])/(.*)")
_win_drive_re = re.compile(r"^[a-zA-Z]:/")


def _normalize_windows_path(p: str) -> str:
    """Normalize common Git-Bash/MSYS paths to Windows paths.

    - MSYS style: /c/laragon/www -> C:/laragon/www
    - Windows style should remain Windows style: C:\laragon\www -> C:/laragon/www

    Important: Do NOT treat paths like 'C:/...' as MSYS '/c/...'.
    """
    p = p.strip().replace("\\", "/")

    # Already a Windows drive path (C:/something)
    if _win_drive_re.match(p):
        return p

    # MSYS drive path (/c/something)
    m = _msys_drive_re.match(p)
    if m:
        drive = m.group(1).upper()
        rest = m.group(2)
        return f"{drive}:/{rest}"

    return p


def resolve_out_dir(out_dir: Optional[str], cfg: AppConfig) -> Path:
    raw = out_dir if out_dir else cfg.out_dir
    raw = _normalize_windows_path(str(raw))
    base = Path(raw)
    return base.expanduser().resolve()