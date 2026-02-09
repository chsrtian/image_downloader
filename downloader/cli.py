from __future__ import annotations

import argparse
import os
from pathlib import Path

from downloader.config import load_config, resolve_out_dir
from downloader.downloader import download_query


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="ml-picture-downloader")
    sub = p.add_subparsers(dest="cmd", required=True)

    d = sub.add_parser("download", help="Download images for a query")
    d.add_argument("--query", required=True, help="Search query")
    d.add_argument("--provider", choices=["ddg", "bing"], default=None, help="Search provider")
    d.add_argument("--out", default=None, help="Output root directory (will create a folder per query)")
    d.add_argument("--limit", type=int, default=None, help="How many images to attempt")
    d.add_argument("--safesearch", choices=["Off", "Moderate", "Strict"], default=None)
    d.add_argument("--type", dest="image_type", choices=["jpg", "png", "any"], default=None)
    d.add_argument("--min-width", type=int, default=None)
    d.add_argument("--min-height", type=int, default=None)
    d.add_argument("--config", default="config.yaml", help="Path to config.yaml")
    return p


def main() -> int:
    args = build_parser().parse_args()

    cfg_path = Path(args.config).resolve()
    cfg = load_config(cfg_path)

    provider = (args.provider or cfg.provider or "ddg").strip().lower()

    api_key = os.getenv("BING_API_KEY", "").strip()
    if provider == "bing" and not api_key:
        raise SystemExit("Missing BING_API_KEY env var. Set it to your Azure Bing Image Search key.")

    out_root = resolve_out_dir(args.out, cfg)

    stats = download_query(
        query=args.query,
        out_root=out_root,
        cfg=cfg,
        provider=provider,
        api_key=api_key,
        limit=args.limit,
        safesearch=args.safesearch,
        image_type=args.image_type,
        min_width=args.min_width,
        min_height=args.min_height,
    )

    print("\nDone")
    print(f"Requested:  {stats.requested}")
    print(f"Downloaded: {stats.downloaded}")
    print(f"Skipped:    {stats.skipped}")
    print(f"Failed:     {stats.failed}")
    print(f"Output dir: {out_root}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
