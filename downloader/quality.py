"""
Image quality validation for ML dataset preparation.
Detects blur, watermarks, and dimensional issues.
"""

from __future__ import annotations

import io
from typing import Optional, Tuple

from PIL import Image

# Optional dependencies
try:
    import cv2
    import numpy as np
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

try:
    import pytesseract  # type: ignore
    HAS_PYTESSERACT = True
except ImportError:
    HAS_PYTESSERACT = False


def is_blurry(img_bytes: bytes, threshold: float = 100.0) -> bool:
    """Detect blurry images using Laplacian variance."""
    if not HAS_CV2:
        return False  # If opencv not installed, don't reject
    
    try:
        img = Image.open(io.BytesIO(img_bytes)).convert("L")
        img_array = np.array(img)
        
        # Compute Laplacian variance
        laplacian = cv2.Laplacian(img_array, cv2.CV_64F)
        variance = laplacian.var()
        
        return variance < threshold
    except Exception:
        return False


def detect_watermark_ocr(
    img_bytes: bytes, 
    keywords: list[str],
    tesseract_cmd: Optional[str] = None
) -> bool:
    """Detect watermarks using OCR text extraction."""
    if not HAS_PYTESSERACT:
        return False
    
    try:
        if tesseract_cmd:
            pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        
        with Image.open(io.BytesIO(img_bytes)) as img:
            # Downscale for speed
            img = img.convert("RGB")
            max_side = 900
            w, h = img.size
            scale = min(1.0, max_side / float(max(w, h)))
            if scale < 1.0:
                img = img.resize((int(w * scale), int(h * scale)), Image.LANCZOS)
            
            # Extract text
            text = pytesseract.image_to_string(img) or ""
            text_lower = text.lower()
            
            # Check for keywords
            for keyword in keywords:
                if keyword.lower() in text_lower:
                    return True
        
        return False
    except Exception:
        return False


def validate_dimensions(
    img_bytes: bytes, 
    min_width: int = 0, 
    min_height: int = 0,
    aspect_ratio_range: Optional[Tuple[float, float]] = None
) -> Tuple[bool, str]:
    """Validate image dimensions and aspect ratio."""
    try:
        with Image.open(io.BytesIO(img_bytes)) as img:
            w, h = img.size
            
            if min_width > 0 and w < min_width:
                return False, "min_width"
            
            if min_height > 0 and h < min_height:
                return False, "min_height"
            
            if aspect_ratio_range:
                min_ratio, max_ratio = aspect_ratio_range
                ratio = w / h if h > 0 else 0
                if ratio < min_ratio or ratio > max_ratio:
                    return False, "aspect_ratio"
            
            return True, "ok"
    except Exception:
        return False, "invalid_image"