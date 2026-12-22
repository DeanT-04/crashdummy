"""Local web viewer, the jobs it may start, and pictures of it taken with an installed Chromium browser."""

import json
import mimetypes
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from . import user
from .core import build_dir, checked, design_dir, kept_sizes, workspace

FILES = Path(__file__).parent / "viewer_files"
mimetypes.add_type("text/javascript", ".js")
MAX_BODY = 16 * 1024


def saved_tests(design: str) -> list[str]:
    return sorted(f.stem for f in design_dir(design).glob("*.json") if re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,63}", f.stem))


class Jobs:
    """Rebuilds and retests a design, one job at a time. A newer request stops the older one."""

    def __init__(self):
        self.changed = threading.Condition()
        self.wanted = self.process = None
        self.state = {"design": None, "phase": "idle"}
        self.thread = None

    def submit(self, design: str, params: dict, first: str | None) -> None:
        with self.changed:
            self.wanted = design, params, first
            self.state = {"design": design, "phase": "building", "since": time.time(), "failed": {}}
            if self.process:
                stop(self.process)
            if not self.thread:
                self.thread = threading.Thread(target=self._work, daemon=True)
                self.thread.start()
            self.changed.notify()

    def busy(self) -> bool:
        return self.state["phase"] in ("building", "testing")

    def _work(self):
        while True:
            with self.changed:
                self.changed.wait_for(lambda: self.wanted)
                (design, params, first), self.wanted, state = self.wanted, None, self.state
            if error := self._run("build", design, "--ignore-kept", "--params", json.dumps(params)):
                self._report(state, phase="failed", error=error)
                continue
            tests = sorted(saved_tests(design), key=lambda t: t != first)
            for number, test in enumerate(tests, 1):
                self._report(state, phase="testing", test=test, number=number, of=len(tests), since=time.time())
                if error := self._run("test", design, test):
                    self._report(state, failed=state["failed"] | {test: error})
            self._report(state, phase="done")

    def _report(self, state: dict, **change):
        with self.changed:
            if not self.wanted:  # otherwise a newer request already owns the state
                state.update(change)

    def _run(self, *arguments: str) -> str | None:
        """Run one CLI command. Returns the reason if it fails."""
        with self.changed:
            if self.wanted:
                return "replaced by a newer change"
            self.process = subprocess.Popen(
                [sys.executable, "-m", "crashdummy.cli", *arguments], cwd=workspace(),
                env=os.environ | {"CRASHDUMMY_DIR": str(workspace())}, stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace",
                start_new_session=os.name != "nt",
            )
        errors = self.process.communicate()[1]
        with self.changed:
            code, self.process = self.process.returncode, None
        return code and (re.split(r"^error: ", errors, flags=re.M)[-1].strip() or f"stopped with exit code {code}")


def stop(process: subprocess.Popen) -> None:
    """End a job and the solver it started."""
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], stdin=subprocess.DEVNULL, capture_output=True)
    else:
        try:
            os.killpg(process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass


def designs() -> list[dict]:
    """Built designs, newest first. `stamp` changes whenever a design is rebuilt or retested."""
    found = []
    for scene in (workspace() / "builds").glob("*/scene.json"):
        tests = sorted(scene.parent.glob("*.result.json"))
        found.append({
            "design": scene.parent.name,
            "tests": [t.name.removesuffix(".result.json") for t in tests],
            "stamp": max(f.stat().st_mtime for f in [scene, *tests]),
            "kept": kept_sizes(scene.parent.name),
            "notes": user.notes(scene.parent.name),
            "versions": user.versions(scene.parent.name),
        })
    return sorted(found, key=lambda d: -d["stamp"])


class Handler(BaseHTTPRequestHandler):
    timeout = 20  # seconds a silent connection may hold a thread

    def _host_is_ours(self) -> bool:
        """A site that points its own name at 127.0.0.1 still sends that name, so check it."""
        return self.headers.get("Host", "").lower() in (f"{h}:{self.server.server_port}" for h in ("127.0.0.1", "localhost"))

    def do_GET(self):
        if not self._host_is_ours():
            return self._refuse(403, "wrong host")
        path = urlsplit(self.path).path
        if path == "/api/designs":
            return self._json(self._designs())
        root, relative = FILES, path.lstrip("/") or "index.html"
        if path.startswith("/builds/"):
            root, relative = workspace() / "builds", path.removeprefix("/builds/")
        file = (root / relative).resolve()
        if not file.is_relative_to(root) or not file.is_file():
            return self._refuse(404, "not found")
        body, nonce = file.read_bytes(), secrets.token_urlsafe(16)
        if file == FILES / "index.html":
            body = body.replace(b"{{token}}", self.server.token.encode()).replace(b"{{nonce}}", nonce.encode())
        self._send(200, body, mimetypes.guess_type(file.name)[0] or "application/octet-stream", nonce)

    def do_POST(self):
        """Every request that starts a job or writes a file comes through here."""
        length = self.headers.get("Content-Length", "")
        if not re.fullmatch(r"\d{1,9}", length):
            return self._refuse(411, "a length is needed")
        if int(length) > MAX_BODY:
            return self._refuse(413, "too large")
        body = self.rfile.read(int(length))
        if not self._host_is_ours():
            return self._refuse(403, "wrong host")
        if self.headers.get("Origin") != f"http://{self.headers['Host'].lower()}":
            return self._refuse(403, "wrong origin")
        if not secrets.compare_digest(self.headers.get("X-Crashdummy-Token", "").encode(), self.server.token.encode()):
            return self._refuse(403, "missing or wrong token; reload the page")
        if self.headers.get_content_type() != "application/json":
            return self._refuse(415, "JSON only")
        action = {"/api/build": self._build, "/api/keep": self._keep, "/api/note": self._note,
                  "/api/note/done": self._note_done, "/api/version": self._version}.get(self.path)
        if not action:
            return self._refuse(404, "not found")
        try:
            data = json.loads(body)
            if not isinstance(data, dict) or not isinstance(data.get("design"), str):
                raise ValueError("a design is needed")
            self._json(action(data["design"], data))
        except (ValueError, RecursionError) as error:
            self._refuse(400, str(error))
        except (KeyError, OSError):
            self._refuse(409, "the design's files are missing or from an older version; build it again")

    def _build(self, design: str, data: dict):
        scene = user.built(design)
        sizes, first = user.checked_sizes(scene, data.get("sizes")), data.get("test")
        # Parameters without a slider, such as text, never come from the page: keep the build's own.
        fresh = (build_dir(design) / "scene.json").stat().st_mtime >= (design_dir(design) / "model.py").stat().st_mtime
        others = {k: v for k, v in scene["params"].items() if fresh and k not in scene["sliders"] and v != scene["defaults"][k]}
        self.server.jobs.submit(design, others | sizes, first if isinstance(first, str) else None)
        return self._designs()

    def _keep(self, design: str, data: dict):
        self._not_while_busy(design)
        user.keep_sizes(design, str(data.get("build")))
        return self._designs()

    def _note(self, design: str, data: dict):
        user.add_note(design, str(data.get("build")), data.get("part"), data.get("at"), data.get("text"))
        return self._designs()

    def _note_done(self, design: str, data: dict):
        user.finish_note(design, data.get("id"), data.get("done"))
        return self._designs()

    def _version(self, design: str, data: dict):
        self._not_while_busy(design)
        user.keep_version(design, str(data.get("build")))
        return self._designs()

    def _not_while_busy(self, design: str):
        jobs = self.server.jobs
        if jobs.busy() and jobs.state["design"] == design:
            raise ValueError("wait until the rebuild and its tests are done")

    def _designs(self) -> list[dict]:
        state = self.server.jobs.state
        state = state | ({"seconds": round(time.time() - state["since"])} if "since" in state else {})
        return [d | {"job": state if d["design"] == state["design"] else None} for d in designs()]

    def _json(self, data, status: int = 200):
        self._send(status, json.dumps(data).encode(), "application/json")

    def _refuse(self, status: int, reason: str):
        self.close_connection = True
        self._json({"error": reason}, status)

    def _send(self, status: int, body: bytes, kind: str, nonce: str = ""):
        self.send_response(status)
        for name, value in {
            "Content-Type": kind,
            "Content-Length": len(body),
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
            "Cross-Origin-Resource-Policy": "same-origin",
            "Content-Security-Policy": f"default-src 'self'; script-src 'self' 'nonce-{nonce}'; img-src 'self' data: blob:; "
                                       "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'",
        }.items():
            self.send_header(name, str(value))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):  # stdout belongs to the MCP protocol; stay quiet
        pass


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 128  # the compare view asks for dozens of files at once; the default of 5 refuses some
    allow_reuse_address = os.name != "nt"  # on Windows it would let two servers share one port

    def __init__(self, port: int):
        super().__init__(("127.0.0.1", port), Handler)
        self.token, self.jobs = secrets.token_urlsafe(32), Jobs()

    def server_close(self):
        super().server_close()
        if self.jobs.process:
            stop(self.jobs.process)


def serve(port: int) -> Server:
    return Server(port)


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
        os.environ.get("CRASHDUMMY_BROWSER")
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
