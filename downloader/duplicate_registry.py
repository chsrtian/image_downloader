"""
Thread-safe duplicate detection registry with multi-layer hash storage.
Supports URL, SHA256, and perceptual hash (dHash) deduplication.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Set, Tuple, Optional


class DuplicateRegistry:
    """Thread-safe registry for detecting duplicate images."""
    
    def __init__(
        self, 
        cache_dir: Path, 
        hamming_threshold: int = 5,
        enable_bktree: bool = False
    ):
        """Initialize registry with persistent cache."""
        self.cache_dir = cache_dir
        cache_dir.mkdir(parents=True, exist_ok=True)
        
        # Load persistent caches
        self.url_cache: Set[str] = self._load_json_set(cache_dir / "seen_urls.json")
        self.sha256_cache: Set[str] = self._load_json_set(cache_dir / "seen_sha256.json")
        self.dhash_cache: Set[int] = self._load_json_int_set(cache_dir / "seen_dhash.json")
        
        # Thread locks for concurrent access
        self.url_lock = threading.Lock()
        self.sha256_lock = threading.Lock()
        self.dhash_lock = threading.Lock()
        
        self.hamming_threshold = hamming_threshold
        self.enable_bktree = enable_bktree
        
        # Optional: BK-tree for fast perceptual hash lookup (10K+ images)
        self.bktree: Optional[BKTree] = None
        if enable_bktree:
            self.bktree = BKTree()
            for dhash_val in self.dhash_cache:
                self.bktree.insert(dhash_val)
    
    @staticmethod
    def _load_json_set(path: Path) -> Set[str]:
        """Load set from JSON file."""
        if not path.exists():
            return set()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return set(data) if data else set()
        except Exception:
            return set()
    
    @staticmethod
    def _load_json_int_set(path: Path) -> Set[int]:
        """Load integer set from JSON file."""
        if not path.exists():
            return set()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            return set(data) if data else set()
        except Exception:
            return set()
    
    def is_url_seen(self, url: str) -> bool:
        """Check if URL was seen before (thread-safe)."""
        with self.url_lock:
            if url in self.url_cache:
                return True
            self.url_cache.add(url)
            return False
    
    def check_content(
        self, 
        content: bytes, 
        sha256_hash: str, 
        dhash_value: int
    ) -> Tuple[bool, str]:
        """Check if image content is duplicate (thread-safe)."""
        # Layer 2: SHA256 exact duplicate check
        with self.sha256_lock:
            if sha256_hash in self.sha256_cache:
                return True, "sha256_dup"
            self.sha256_cache.add(sha256_hash)
        
        # Layer 3: Perceptual hash duplicate check
        with self.dhash_lock:
            if self.enable_bktree and self.bktree:
                # Fast BK-tree lookup O(log n)
                if self.bktree.search(dhash_value, self.hamming_threshold):
                    with self.sha256_lock:
                        self.sha256_cache.discard(sha256_hash)
                    return True, "perceptual_dup"
                self.bktree.insert(dhash_value)
            else:
                # Linear scan O(n) - fine for <10K images
                for cached_hash in self.dhash_cache:
                    if self._hamming_distance(dhash_value, cached_hash) <= self.hamming_threshold:
                        with self.sha256_lock:
                            self.sha256_cache.discard(sha256_hash)
                        return True, "perceptual_dup"
            
            self.dhash_cache.add(dhash_value)
        
        return False, "unique"
    
    @staticmethod
    def _hamming_distance(h1: int, h2: int) -> int:
        """Calculate Hamming distance between two hashes."""
        return bin(h1 ^ h2).count("1")
    
    def get_stats(self) -> dict:
        """Get current cache statistics."""
        return {
            "urls": len(self.url_cache),
            "sha256": len(self.sha256_cache),
            "dhash": len(self.dhash_cache),
        }
    
    def persist(self) -> None:
        """Save all caches to disk (atomic writes)."""
        self._write_atomic(self.cache_dir / "seen_urls.json", sorted(self.url_cache))
        self._write_atomic(self.cache_dir / "seen_sha256.json", sorted(self.sha256_cache))
        self._write_atomic(self.cache_dir / "seen_dhash.json", sorted(self.dhash_cache))
    
    @staticmethod
    def _write_atomic(path: Path, data) -> None:
        """Atomic write to prevent corruption on crash."""
        tmp = path.with_suffix(".tmp")
        try:
            tmp.write_text(json.dumps(data, indent=None), encoding="utf-8")
            tmp.replace(path)
        except Exception:
            if tmp.exists():
                tmp.unlink()
            raise


class BKTree:
    """Burkhard-Keller tree for fast nearest-neighbor search."""
    
    def __init__(self):
        self.root: Optional[Tuple[int, dict]] = None
    
    def insert(self, hash_value: int) -> None:
        """Insert a hash into the tree."""
        if self.root is None:
            self.root = (hash_value, {})
            return
        
        current = self.root
        while True:
            current_hash, children = current
            dist = self._hamming(hash_value, current_hash)
            
            if dist == 0:
                return
            
            if dist not in children:
                children[dist] = (hash_value, {})
                return
            
            current = children[dist]
    
    def search(self, hash_value: int, threshold: int) -> bool:
        """Search for hashes within threshold distance."""
        if self.root is None:
            return False
        
        stack = [self.root]
        while stack:
            current_hash, children = stack.pop()
            dist = self._hamming(hash_value, current_hash)
            
            if dist <= threshold:
                return True
            
            for d in range(max(0, dist - threshold), dist + threshold + 1):
                if d in children:
                    stack.append(children[d])
        
        return False
    
    @staticmethod
    def _hamming(h1: int, h2: int) -> int:
        """Calculate Hamming distance."""
        return bin(h1 ^ h2).count("1")