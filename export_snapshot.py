"""
Builds the phone snapshot and publishes it: reads the main screener (Holdings) and RS Emerging (RS lists, US Tech) on THIS PC, encrypts everything with your passphrase, writes data.enc.json and (with --push) commits and pushes it to your GitHub Pages repository.
Nothing is ever sent unencrypted, and the phone app is read-only: it cannot place orders.

  cd D:\\zerodha_algo_trader\\phone_app
  python export_snapshot.py --push

Settings live in export_config.json (kept on this PC only; git ignores it):
  {"passphrase": "<a long phrase, 16+ characters>", "screener_url": "http://127.0.0.1:5011", "rs_url": "http://127.0.0.1:5013",
   "rs_sections": ["fno", "nifty500", "rest", "cdmo", "focus"], "rs_reports": ["all", "emerging"], "timeout": 120}
Run it from Task Scheduler twice a day (see README_PHONE.md). If one program is off at that time its part is skipped and the previous copy of that part is kept.
"""
from __future__ import annotations

import argparse
import base64
import csv
import datetime as dt
import gzip
import io
import json
import os
import subprocess
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "export_config.json"
SNAPSHOT = HERE / "snapshot.json"
OUT = HERE / "data.enc.json"
ITER = 600_000
DEFAULTS = {"passphrase": "", "screener_url": "http://127.0.0.1:5011", "rs_url": "http://127.0.0.1:5013", "rs_sections": ["fno", "nifty500", "rest", "cdmo", "focus"], "rs_reports": ["all", "emerging"], "timeout": 120}
TITLES = {"fno": "F&O RS", "nifty500": "Nifty 500 RS", "rest": "Rest RS", "cdmo": "CDMO RS", "focus": "Focus RS"}
REPORT_TITLES = {"all": "", "emerging": " leaders"}
HOLDING_COLS = ["symbol", "group", "strategy", "kind", "buy_date", "buy_price", "price_now", "quantity", "profit_pct", "profit_rs", "note"]
US_COLS = ["symbol", "name", "theme", "sector", "rs", "close", "day_pct", "w1", "m1", "m3", "m6", "m12", "vs_qqq_3m", "above200", "why", "date"]


def load_config() -> dict:
    cfg = dict(DEFAULTS)
    try:
        cfg.update(json.loads(CONFIG.read_text(encoding="utf-8")))
    except OSError:
        sys.exit(f"Missing {CONFIG.name}. Create it next to this script with at least {{\"passphrase\": \"a long phrase\"}}.")
    except ValueError as exc:
        sys.exit(f"{CONFIG.name} is not valid JSON: {exc}")
    if len(str(cfg["passphrase"])) < 12:
        sys.exit("The passphrase must be at least 12 characters (16 or more is better): the encrypted file is public on GitHub Pages.")
    return cfg


def get(url: str, timeout: int) -> bytes:
    with urllib.request.urlopen(url, timeout=timeout) as r:                                # noqa: S310 (this PC only)
        return r.read()


def holdings(cfg) -> dict | None:
    try:
        d = json.loads(get(cfg["screener_url"].rstrip("/") + "/api/holdings", cfg["timeout"]))
    except Exception as exc:                                                               # noqa: BLE001
        print("Holdings skipped:", type(exc).__name__, exc)
        return None
    rows = [r for r in d.get("rows", []) if r.get("kind") != "Sold"]
    cols = [c for c in HOLDING_COLS if any(c in r for r in rows)]
    return {"columns": cols, "rows": [[r.get(c) for c in cols] for r in rows], "note": "Paper, manual and real holdings; sold rows left out. US rows are in US dollars."}


def rs_lists(cfg) -> dict:
    out = {}
    base = cfg["rs_url"].rstrip("/")
    for seg in cfg["rs_sections"]:
        for rep in cfg["rs_reports"]:
            try:
                text = get(f"{base}/download?segment={seg}&report={rep}", cfg["timeout"]).decode("utf-8-sig")
            except Exception as exc:                                                       # noqa: BLE001
                print(f"RS {seg}/{rep} skipped:", type(exc).__name__, exc)
                continue
            rows = list(csv.reader(io.StringIO(text)))
            if len(rows) < 2:
                continue
            out[f"{seg}_{rep}"] = {"title": TITLES.get(seg, seg) + REPORT_TITLES.get(rep, " " + rep), "columns": rows[0], "rows": rows[1:]}
    return out


def ustech(cfg) -> dict | None:
    try:
        d = json.loads(get(cfg["rs_url"].rstrip("/") + "/api/ustech", cfg["timeout"]))
    except Exception as exc:                                                               # noqa: BLE001
        print("US Tech skipped:", type(exc).__name__, exc)
        return None
    rows = d.get("rows") or []
    if not rows:
        return None
    return {"columns": US_COLS, "rows": [[r.get(c) for c in US_COLS] for r in rows], "note": f"Daily US closes, rated against {d.get('benchmark', 'QQQ')}; last session {d.get('day')}."}


def build(cfg) -> dict:
    previous = {}
    if SNAPSHOT.exists():
        try:
            previous = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        except ValueError:
            previous = {}
    snap = {"made_at": dt.datetime.now().replace(microsecond=0).isoformat(), "holdings": holdings(cfg) or previous.get("holdings"), "rs": rs_lists(cfg) or previous.get("rs") or {}, "ustech": ustech(cfg) or previous.get("ustech")}
    if snap["holdings"] is None:
        sys.exit("No Holdings were read and there is no earlier copy: is the main screener running (port 5011)?")
    return snap


def encrypt(snap: dict, passphrase: str) -> dict:
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from cryptography.hazmat.primitives.kdf.pbkdf2 import PBKDF2HMAC
    salt, iv = os.urandom(16), os.urandom(12)
    key = PBKDF2HMAC(algorithm=hashes.SHA256(), length=32, salt=salt, iterations=ITER).derive(passphrase.encode("utf-8"))
    packed = gzip.compress(json.dumps(snap, separators=(",", ":"), allow_nan=False, default=str).encode("utf-8"), 9)
    return {"v": 1, "iter": ITER, "salt": base64.b64encode(salt).decode(), "iv": base64.b64encode(iv).decode(), "data": base64.b64encode(AESGCM(key).encrypt(iv, packed, None)).decode()}


def push() -> None:
    def run(*a):
        return subprocess.run(a, cwd=HERE, capture_output=True, text=True)
    if run("git", "rev-parse", "--is-inside-work-tree").returncode != 0:
        sys.exit("This folder is not a git repository yet: see README_PHONE.md, step 2.")
    run("git", "add", "data.enc.json")
    c = run("git", "commit", "-m", "daily snapshot " + dt.datetime.now().strftime("%Y-%m-%d %H:%M"))
    if c.returncode != 0 and "nothing to commit" not in (c.stdout + c.stderr):
        sys.exit("git commit failed: " + (c.stdout + c.stderr).strip())
    p = run("git", "push")
    if p.returncode != 0:
        sys.exit("git push failed: " + p.stderr.strip())
    print("Pushed.")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--push", action="store_true", help="commit and push data.enc.json to GitHub")
    a = ap.parse_args()
    cfg = load_config()
    snap = build(cfg)
    OUT.write_text(json.dumps(encrypt(snap, cfg["passphrase"])), encoding="utf-8")
    SNAPSHOT.write_text(json.dumps(snap, default=str), encoding="utf-8")                   # kept (git-ignored) so a missing part keeps its last copy
    print(f"Wrote {OUT.name}: {len(snap['holdings']['rows'])} holdings, {len(snap['rs'])} RS lists, US Tech {'yes' if snap['ustech'] else 'no'}; {OUT.stat().st_size // 1024} KB.")
    if a.push:
        push()


if __name__ == "__main__":
    main()
