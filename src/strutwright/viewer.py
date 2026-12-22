"""Local, read-only web viewer, and pictures of it taken with an installed Chromium browser."""

import json
import mimetypes
import os
import shutil
import subprocess
import tempfile
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from .core import build_dir, checked, workspace

FILES = Path(__file__).parent / "viewer_files"
mimetypes.add_type("text/javascript", ".js")


def designs() -> list[dict]:
    """Built designs, newest first. `stamp` changes whenever a design is rebuilt or retested."""
    found = []
    for scene in (workspace() / "builds").glob("*/scene.json"):
        tests = sorted(scene.parent.glob("*.result.json"))
        found.append({
            "design": scene.parent.name,
            "tests": [t.name.removesuffix(".result.json") for t in tests],
            "stamp": max(f.stat().st_mtime for f in [scene, *tests]),
        })
    return sorted(found, key=lambda d: -d["stamp"])


class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        path = urlsplit(self.path).path
        if path == "/api/designs":
            return self._send(json.dumps(designs()).encode(), "application/json")
        root, relative = FILES, path.lstrip("/") or "index.html"
        if path.startswith("/builds/"):
            root, relative = workspace() / "builds", path.removeprefix("/builds/")
        file = (root / relative).resolve()
        if not file.is_relative_to(root) or not file.is_file():
            return self.send_error(404)
        self._send(file.read_bytes(), mimetypes.guess_type(file.name)[0] or "application/octet-stream")

    def _send(self, body: bytes, kind: str):
        self.send_response(200)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):  # stdout belongs to the MCP protocol; stay quiet
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows it would let two servers share one port


def serve(port: int) -> Server:
    return Server(("127.0.0.1", port), Handler)


def view_url(port: int, design: str, test: str | None = None, azimuth: float | None = None, elevation: float | None = None) -> str:
    checked(design)
    if not (build_dir(design) / "scene.json").exists():
        raise ValueError(f"{design!r} is not built; run build_model first")
    if test and not (build_dir(design) / f"{checked(test)}.result.json").exists():
        raise ValueError(f"{test!r} has no result yet; run run_stress_test first")
    query = {"design": design, "test": test, "az": azimuth, "el": elevation}
    return f"http://127.0.0.1:{port}/#{urlencode({k: v for k, v in query.items() if v is not None})}"


def _browser() -> str | None:
    names = ("msedge", "chrome", "google-chrome", "chromium", "chromium-browser", "microsoft-edge")
    roots = [os.environ.get(v, "") for v in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    places = [Path(r, p) for r in roots if r for p in ("Microsoft/Edge/Application/msedge.exe", "Google/Chrome/Application/chrome.exe")]
    places += [Path("/Applications", p) for p in ("Google Chrome.app/Contents/MacOS/Google Chrome", "Microsoft Edge.app/Contents/MacOS/Microsoft Edge")]
    return (
        os.environ.get("STRUTWRIGHT_BROWSER")
        or next(filter(None, map(shutil.which, names)), None)
        or next((str(p) for p in places if p.exists()), None)
    )


def picture(url: str, width: int = 1400, height: int = 900) -> bytes | None:
    """A PNG of the viewer, or None if no Chromium browser is installed."""
    browser = _browser()
    if not browser:
        return None
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        shot = Path(folder, "view.png")
        subprocess.run(
            [browser, "--headless=new", f"--user-data-dir={folder}/profile", "--no-first-run", "--hide-scrollbars",
             "--force-device-scale-factor=1", f"--window-size={width},{height}", "--timeout=20000",
             "--virtual-time-budget=20000", f"--screenshot={shot}", url + "&still=1"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=120,
        )
        return shot.read_bytes() if shot.exists() else None
