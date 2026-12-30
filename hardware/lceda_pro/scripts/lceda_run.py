#!/usr/bin/env python3
"""
Helper to run LCEDA-Pro CLI invoke scripts cleanly, parse JSON envelopes,
check ok/errors, and extract any base64-encoded exported files to disk.
"""
from __future__ import annotations

import base64
import json
import subprocess
import sys
from pathlib import Path

LCEDA_BIN = "/Applications/嘉立创EDA(专业版).app/Contents/MacOS/LCEDA-Pro"
DEFAULT_SESSION = "23fe6014-afa0-434d-a598-56dfb3939352"


def invoke_js(
    code_file: str | Path,
    args: dict | None = None,
    session: str = DEFAULT_SESSION,
    timeout_ms: int = 180000,
    save_exports_dir: str | Path | None = None,
    save_result_json: str | Path | None = None,
) -> dict:
    cmd = [
        LCEDA_BIN,
        "invoke",
        "--session",
        session,
        "--code-file",
        str(code_file),
        "--timeout",
        str(timeout_ms),
    ]
    if args is not None:
        cmd.extend(["--args", json.dumps(args, ensure_ascii=False)])

    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if proc.returncode != 0:
        print(f"[ERROR] LCEDA-Pro exited with {proc.returncode}", file=sys.stderr)
        print("STDOUT:", proc.stdout[:2000], file=sys.stderr)
        print("STDERR:", proc.stderr[:2000], file=sys.stderr)
        sys.exit(proc.returncode)

    # Parse JSON envelope (sometimes logs precede/follow or stdout is pure JSON)
    raw = proc.stdout.strip()
    try:
        resp = json.loads(raw)
    except json.JSONDecodeError:
        # Try last JSON line
        lines = [ln for ln in raw.splitlines() if ln.strip().startswith("{")]
        resp = json.loads(lines[-1])

    if not resp.get("ok"):
        print(f"[ERROR] invoke returned ok=false: {json.dumps(resp, indent=2, ensure_ascii=False)}", file=sys.stderr)
        sys.exit(1)

    val = resp.get("value")

    # If value has _files: [{name, b64}] or exports dict with b64, write them to save_exports_dir
    if save_exports_dir and isinstance(val, dict) and "_files" in val:
        out_dir = Path(save_exports_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        written = []
        for fobj in val["_files"]:
            fname = fobj["name"]
            b64 = fobj.get("b64", "")
            data = base64.b64decode(b64)
            target = out_dir / fname
            target.write_bytes(data)
            written.append({"name": fname, "bytes": len(data), "path": str(target)})
        # Strip bulky b64 before printing/saving summary JSON
        val["_files"] = written

    if save_result_json:
        p = Path(save_result_json)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(json.dumps(val, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    return val


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser()
    ap.add_argument("code_file")
    ap.add_argument("--args-file", default=None)
    ap.add_argument("--args-json", default=None)
    ap.add_argument("--session", default=DEFAULT_SESSION)
    ap.add_argument("--timeout", type=int, default=180000)
    ap.add_argument("--export-dir", default=None)
    ap.add_argument("--out-json", default=None)
    ns = ap.parse_args()

    call_args = None
    if ns.args_file:
        call_args = json.loads(Path(ns.args_file).read_text(encoding="utf-8"))
    elif ns.args_json:
        call_args = json.loads(ns.args_json)

    res = invoke_js(
        ns.code_file,
        args=call_args,
        session=ns.session,
        timeout_ms=ns.timeout,
        save_exports_dir=ns.export_dir,
        save_result_json=ns.out_json,
    )
    print(json.dumps(res, indent=2, ensure_ascii=False))
