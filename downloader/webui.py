from __future__ import annotations

import os
import threading
from dataclasses import asdict
from pathlib import Path
from typing import Any, Optional

from flask import Flask, jsonify, redirect, render_template, request, url_for

from downloader.config import AppConfig, load_config, resolve_out_dir
from downloader.fill import fill_to_target


def create_app(config_path: str = "config.yaml") -> Flask:
    app = Flask(__name__)

    cfg_path = Path(config_path).resolve()
    cfg = load_config(cfg_path)

    state: dict[str, Any] = {
        "running": False,
        "cancel": False,
        "last": None,
        "error": None,
        "queue": {
            "enabled": False,
            "total": 0,
            "index": 0,
            "current": None,
            "completed": 0,
        },
        "progress": {
            "total": 0,
            "done": 0,
            "downloaded": 0,
            "skipped": 0,
            "failed": 0,
            "reasons": {},
            "recent": [],
            "recent_errors": [],
        },
    }

    def run_job(
        *,
        query: str,
        out_dir: Optional[str],
        provider: str,
        limit: int,
        safesearch: str,
        image_type: str,
        min_width: int,
        min_height: int,
        queue_items: Optional[list[str]] = None,
    ) -> None:
        state["running"] = True
        state["error"] = None
        state["cancel"] = False
        state["progress"] = {
            "total": int(limit),
            "done": 0,
            "downloaded": 0,
            "skipped": 0,
            "failed": 0,
            "reasons": {},
            "recent": [],
            "recent_errors": [],
            "variant": None,
            "variant_idx": None,
            "variants_total": None,
        }

        def is_cancelled() -> bool:
            return bool(state.get("cancel"))

        def on_progress(evt: dict[str, Any]) -> None:
            p = state.get("progress") or {}
            if evt.get("event") == "variant_start":
                p["variant"] = evt.get("variant")
                p["variant_idx"] = evt.get("variant_idx")
                p["variants_total"] = evt.get("variants_total")
            elif evt.get("event") == "variant_done":
                # keep last variant name visible
                p["variant"] = evt.get("variant")
            elif evt.get("event") == "downloaded":
                p["downloaded"] = int(p.get("downloaded", 0)) + 1
                rec = p.get("recent") or []
                rec.insert(0, {
                    "file": evt.get("file"),
                    "url": evt.get("url"),
                })
                del rec[20:]
                p["recent"] = rec
            elif evt.get("event") == "item_done":
                p["done"] = int(p.get("done", 0)) + 1
                if evt.get("ok"):
                    # downloaded counter is updated on actual "downloaded" event
                    pass
                else:
                    reason = str(evt.get("reason") or "unknown")
                    reasons = p.get("reasons") or {}
                    reasons[reason] = int(reasons.get(reason, 0)) + 1
                    p["reasons"] = reasons

                    if reason.startswith("error:"):
                        rec_err = p.get("recent_errors") or []
                        rec_err.insert(0, reason)
                        del rec_err[20:]
                        p["recent_errors"] = rec_err

                    if reason in {"seen_url", "dup_hash", "type_filter", "min_dim"}:
                        p["skipped"] = int(p.get("skipped", 0)) + 1
                    else:
                        p["failed"] = int(p.get("failed", 0)) + 1
            state["progress"] = p

        try:
            api_key = os.getenv("BING_API_KEY", "").strip()
            out_root = resolve_out_dir(out_dir, cfg)

            items = queue_items or [query]
            state["queue"] = {
                "enabled": len(items) > 1,
                "total": len(items),
                "index": 0,
                "current": None,
                "completed": 0,
            }

            for qi, q in enumerate(items, start=1):
                if is_cancelled():
                    break
                q = (q or "").strip()
                if not q:
                    continue

                state["queue"]["index"] = qi
                state["queue"]["current"] = q

                # Reset per-query progress counters (fill-to-target always on)
                state["progress"].update({
                    "total": int(limit),
                    "done": 0,
                    "downloaded": 0,
                    "skipped": 0,
                    "failed": 0,
                    "reasons": {},
                    "recent": [],
                    "recent_errors": [],
                    "variant": None,
                    "variant_idx": None,
                    "variants_total": None,
                })

                # Always use fill-to-target, and default cache OFF for more continuous downloading.
                fill_res = fill_to_target(
                    query=q,
                    out_root=out_root,
                    cfg=cfg,
                    provider=provider,
                    api_key=api_key,
                    target=limit,
                    safesearch=safesearch,
                    image_type=image_type,
                    min_width=min_width,
                    min_height=min_height,
                    use_cache=False,
                    progress_cb=on_progress,
                    cancel_cb=is_cancelled,
                )

                p = state.get("progress") or {}
                state["last"] = {
                    "query": q,
                    "out_root": str(out_root),
                    "provider": provider,
                    "stats": {
                        "target": int(limit),
                        "attempted": int(p.get("done", 0)),
                        "downloaded": int(fill_res.downloaded_total),
                        "skipped": int(p.get("skipped", 0)),
                        "failed": int(p.get("failed", 0)),
                        "reasons": p.get("reasons", {}),
                        "variations_used": int(p.get("variant_idx") or 0),
                    },
                }

                state["queue"]["completed"] = int(state["queue"].get("completed", 0)) + 1

            # done
            state["queue"]["current"] = None
        except Exception as e:
            state["error"] = str(e)
        finally:
            state["running"] = False

    @app.get("/")
    def index():
        default_out = cfg.out_dir
        return render_template(
            "index.html",
            provider=cfg.provider,
            out_dir=default_out,
            limit=cfg.limit,
            safesearch=cfg.safesearch,
            image_type=cfg.image_type,
            min_width=cfg.min_width,
            min_height=cfg.min_height,
            state=state,
        )

    @app.post("/start")
    def start():
        if state.get("running"):
            return redirect(url_for("index"))

        form = request.form
        query = (form.get("query") or "").strip()
        query_list_raw = (form.get("query_list") or "").strip()

        queue_items = None
        if query_list_raw:
            # split by newlines, ignore empties
            queue_items = [ln.strip() for ln in query_list_raw.splitlines() if ln.strip()]
        if not query and not queue_items:
            state["error"] = "Provide a query or a query list"
            return redirect(url_for("index"))
        if not query and queue_items:
            query = queue_items[0]

        provider = (form.get("provider") or cfg.provider or "ddg").strip().lower()
        out_dir = (form.get("out_dir") or "").strip() or None

        # If user pastes an output path that already includes the query folder,
        # normalize it back to the root folder to avoid nested duplicates.
        if out_dir:
            qslug = query.replace(" ", "_")
            qslug = "".join(ch if (ch.isalnum() or ch in "._-") else "_" for ch in qslug)
            while "__" in qslug:
                qslug = qslug.replace("__", "_")
            qslug = qslug.strip("_") or "query"
            out_dir_norm = out_dir.rstrip("/\\")
            if out_dir_norm.lower().endswith(("/" + qslug).lower()) or out_dir_norm.lower().endswith(("\\" + qslug).lower()):
                out_dir = out_dir_norm[: -(len(qslug) + 1)]
        limit = int(form.get("limit") or cfg.limit)
        safesearch = (form.get("safesearch") or cfg.safesearch)
        image_type = (form.get("image_type") or cfg.image_type)
        min_width = int(form.get("min_width") or cfg.min_width)
        min_height = int(form.get("min_height") or cfg.min_height)
        # Simplified UI: fill mode is always enabled and cache/resume is always disabled.

        if provider == "bing":
            api_key = os.getenv("BING_API_KEY", "").strip()
            if not api_key:
                state["error"] = "Provider=bING requires BING_API_KEY env var. Set it or switch to DuckDuckGo."
                return redirect(url_for("index"))

        t = threading.Thread(
            target=run_job,
            kwargs={
                "query": query,
                "out_dir": out_dir,
                "provider": provider,
                "limit": limit,
                "safesearch": safesearch,
                "image_type": image_type,
                "min_width": min_width,
                "min_height": min_height,
                "queue_items": queue_items,
            },
            daemon=True,
        )
        t.start()
        return redirect(url_for("index"))

    @app.post("/stop")
    def stop():
        state["cancel"] = True
        return redirect(url_for("index"))

    @app.get("/status")
    def status():
        return jsonify(state)

    return app


def main() -> int:
    app = create_app()
    # Local-only server
    app.run(host="127.0.0.1", port=5000, debug=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
