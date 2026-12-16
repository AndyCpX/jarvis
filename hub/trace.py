"""Trace di debug: ogni esecuzione produce un file JSONL in logs/ con eventi ADK, errori e contesto.

Non scrive mai i valori delle chiavi: solo se sono presenti e la loro lunghezza.
"""
import datetime as dt
import json
import os
import pathlib
import platform
import sys
import traceback
from typing import Any

SECRET_VARS = ["GOOGLE_API_KEY", "OLLAMA_API_KEY", "HA_TOKEN", "TELEGRAM_BOT_TOKEN"]


class Trace:
    def __init__(self, logs_dir: pathlib.Path, name: str = "run"):
        logs_dir.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        self.path = logs_dir / f"{name}-{stamp}.jsonl"
        self._t0 = dt.datetime.now()

    def log(self, kind: str, **data: Any) -> None:
        rec = {"t": dt.datetime.now().isoformat(timespec="milliseconds"), "kind": kind, **data}
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=str) + "\n")

    def exception(self, where: str, exc: BaseException) -> None:
        self.log("exception", where=where, type=type(exc).__name__, message=str(exc),
                 traceback="".join(traceback.format_exception(exc)))

    def snapshot_env(self, settings) -> None:
        """Contesto dell'esecuzione: versioni, modello, presenza delle chiavi (non i valori)."""
        keys = {}
        for v in SECRET_VARS + ["OLLAMA_API_BASE", "HUB_MODEL", "HUB_TZ", "HA_URL"]:
            val = os.getenv(v)
            keys[v] = {"presente": bool(val), "lunghezza": len(val or "")} if v in SECRET_VARS else val
        versions = {}
        for pkg in ["google-adk", "litellm", "mcp", "apscheduler"]:
            try:
                from importlib.metadata import version
                versions[pkg] = version(pkg)
            except Exception:
                versions[pkg] = "non installato"
        self.log("snapshot", python=sys.version, platform=platform.platform(),
                 versions=versions, model=settings.model, env=keys,
                 root=str(settings.root), trace_file=str(self.path))
