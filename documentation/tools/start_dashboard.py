"""Launch dashboard/server.py + cloudflared tunnel together.

Usage:
    python tools/start_dashboard.py

Requires cloudflared on PATH. Install on Windows:
    winget install --id Cloudflare.cloudflared
"""
from __future__ import annotations

import re
import signal
import subprocess
import sys
import threading
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DASHBOARD_PORT = 7070
URL_PATTERN = re.compile(r"https://[a-z0-9\-]+\.trycloudflare\.com")
URL_TIMEOUT = 30  # seconds

# Common Windows install locations for cloudflared (winget, manual)
_CF_CANDIDATES = [
    r"C:\Program Files (x86)\cloudflared\cloudflared.exe",
    r"C:\Program Files\cloudflared\cloudflared.exe",
]


def _find_cloudflared() -> str:
    """Return 'cloudflared' if on PATH, else fall back to known Windows locations."""
    import shutil
    if shutil.which("cloudflared"):
        return "cloudflared"
    for path in _CF_CANDIDATES:
        if Path(path).exists():
            return path
    return "cloudflared"  # will produce FileNotFoundError with a clear message


def _stream_cloudflared(proc: subprocess.Popen, found_event: threading.Event, url_holder: list):
    """Read cloudflared stderr, extract public URL, stream other lines."""
    for line in proc.stderr:
        text = line.rstrip()
        match = URL_PATTERN.search(text)
        if match and not found_event.is_set():
            url_holder.append(match.group())
            found_event.set()
        else:
            print(f"[cloudflared] {text}", flush=True)


def main():
    procs: list[subprocess.Popen] = []

    def shutdown(signum=None, frame=None):
        print("\nShutting down...", flush=True)
        for p in procs:
            try:
                p.terminate()
            except OSError:
                pass
        sys.exit(0)

    signal.signal(signal.SIGINT, shutdown)
    signal.signal(signal.SIGTERM, shutdown)

    # Start dashboard server
    dashboard_proc = subprocess.Popen(
        [sys.executable, "-m", "dashboard.server"],
        cwd=str(PROJECT_ROOT),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    procs.append(dashboard_proc)
    print(f"[dashboard] started (pid {dashboard_proc.pid})", flush=True)

    # Start cloudflared tunnel
    try:
        cf_proc = subprocess.Popen(
            [_find_cloudflared(), "tunnel", "--url", f"http://127.0.0.1:{DASHBOARD_PORT}"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            bufsize=1,
        )
    except FileNotFoundError:
        print(
            "ERROR: cloudflared not found on PATH.\n"
            "Install it with:\n"
            "    winget install --id Cloudflare.cloudflared\n"
            "Then open a new terminal and retry.",
            flush=True,
        )
        shutdown()
        return
    procs.append(cf_proc)
    print(f"[cloudflared] started (pid {cf_proc.pid}), waiting for URL...", flush=True)

    url_holder: list[str] = []
    found_event = threading.Event()

    reader = threading.Thread(
        target=_stream_cloudflared,
        args=(cf_proc, found_event, url_holder),
        daemon=True,
    )
    reader.start()

    if not found_event.wait(timeout=URL_TIMEOUT):
        print(
            f"ERROR: cloudflared did not produce a URL within {URL_TIMEOUT}s. "
            "Is cloudflared installed and on PATH?",
            flush=True,
        )
        shutdown()

    public_url = url_holder[0]
    print(flush=True)
    print("=" * 60, flush=True)
    print(f"  Dashboard URL : {public_url}", flush=True)
    print(f"  API endpoint  : {public_url}/api/monitor", flush=True)
    print("  Auth          : X-API-Key header required", flush=True)
    print("=" * 60, flush=True)
    print(flush=True)

    # Wait for either process to exit
    try:
        dashboard_proc.wait()
    except KeyboardInterrupt:
        shutdown()


if __name__ == "__main__":
    main()
