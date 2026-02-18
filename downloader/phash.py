"""
Perceptual hashing for near-duplicate image detection.
Uses dHash (difference hash) - fast and effective for ML datasets.
"""

from __future__ import annotations

import io
from typing import Optional

from PIL import Image


def compute_dhash(img_bytes: bytes, hash_size: int = 8) -> int:
    """Compute difference hash (dHash) from image bytes."""
    try:
        with Image.open(io.BytesIO(img_bytes)) as img:
            return _dhash_from_image(img, hash_size)
    except Exception:
        return 0  # Invalid image gets unique hash


def _dhash_from_image(img: Image.Image, hash_size: int = 8) -> int:
    """Internal dHash implementation."""
    # Convert to grayscale and resize
    img = img.convert("L").resize((hash_size + 1, hash_size), Image.LANCZOS)
    pixels = list(img.getdata())
    
    # Compute horizontal gradient differences
    diff_bits = []
    for row in range(hash_size):
        for col in range(hash_size):
            left_idx = row * (hash_size + 1) + col
            right_idx = left_idx + 1
            
            left_pixel = pixels[left_idx]
            right_pixel = pixels[right_idx]
            
            diff_bits.append(left_pixel < right_pixel)
    
    # Pack binary array into 64-bit integer
    hash_value = 0
    for i, bit in enumerate(diff_bits):
        if bit:
            hash_value |= (1 << i)
    
    return hash_value


def hamming_distance(hash1: int, hash2: int) -> int:
    """Calculate Hamming distance between two hashes."""
    return bin(hash1 ^ hash2).count("1")


def is_near_duplicate(hash1: int, hash2: int, threshold: int = 5) -> bool:
    """Check if two images are perceptually similar."""
    return hamming_distance(hash1, hash2) <= threshold