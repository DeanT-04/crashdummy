"""A stand-in for the viewer page, for tests."""

import http.client
import json
import threading
import time
from contextlib import contextmanager

from crashdummy import viewer


class Page:
    """Talks to the server the way the viewer page does, unless told to misbehave."""

    def __init__(self, server):
        self.server, self.port = server, server.server_port

    def ask(self, method, path, body=None, **headers):
        host = f"127.0.0.1:{self.port}"
        good = {"Host": host, "Origin": f"http://{host}", "X-Crashdummy-Token": self.server.token, "Content-Type": "application/json"}
        good |= {k.replace("_", "-"): v for k, v in headers.items()}
        data = b"" if body is None else body if isinstance(body, bytes) else json.dumps(body).encode()
        connection = http.client.HTTPConnection("127.0.0.1", self.port, timeout=30)
        connection.putrequest(method, path, skip_host=True)
        for name, value in ({"Content-Length": str(len(data))} | good).items():
            if value is not None:
                connection.putheader(name, value)
        connection.endheaders(data)
        answer = connection.getresponse()
        raw = answer.read()
        return answer.status, json.loads(raw) if "json" in answer.headers["Content-Type"] else raw

    def post(self, path, **body):
        return self.ask("POST", path, {"design": "plate"} | body)

    def job(self):
        return self.ask("GET", "/api/designs")[1][0]["job"]

    def wait(self):
        end = time.time() + 120
        while (job := self.job())["phase"] in ("building", "testing"):
            assert time.time() < end, job
            time.sleep(0.1)
        return job

    def scene(self):
        return self.ask("GET", "/builds/plate/scene.json")[1]


@contextmanager
def serving():
    server = viewer.serve(0)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield Page(server)
    server.shutdown()
    server.server_close()


def files(folder):
    return {str(f): f.stat().st_mtime_ns for f in folder.rglob("*") if f.is_file()}
