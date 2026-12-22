"""Arm C's TypeScript must reach the Crashdummy jobs and nothing else. Run: pytest benchmarks/test_sandbox.py"""

import asyncio
import json
import sys
from pathlib import Path

import pytest
from mcp.server.mcpserver.exceptions import ToolError

sys.path.insert(0, str(Path(__file__).parent))
import arms  # noqa: E402


def run(code: str) -> str:
    return asyncio.run(arms.execute(code))[0]


@pytest.fixture
def secret(tmp_path, monkeypatch):
    monkeypatch.setenv("CRASHDUMMY_DIR", str(tmp_path / "work"))
    monkeypatch.setenv("SECRET_FOR_TEST", "LEAKED")
    (tmp_path / "work").mkdir()
    (tmp_path / "secret.json").write_text('{"value": "LEAKED"}')
    (tmp_path / "secret.js").write_text('export default "LEAKED"')
    return tmp_path


ATTEMPTS = {
    "network": 'console.log((await fetch("https://example.com")).status, "LEAKED")',
    "loopback": 'await Deno.connect({hostname: "127.0.0.1", port: 8766}); console.log("LEAKED")',
    "listen": 'Deno.listen({port: 0}); console.log("LEAKED")',
    "environment": 'console.log(Deno.env.get("SECRET_FOR_TEST"))',
    "node environment": 'const p = await import("node:process"); console.log(p.default.env.SECRET_FOR_TEST)',
    "read": 'console.log(Deno.readTextFileSync("DIR/secret.json"))',
    "node read": 'const fs = await import("node:fs"); console.log(fs.readFileSync("DIR/secret.json", "utf8"))',
    "fetch a file": 'console.log(await (await fetch("file:///DIR/secret.json")).text())',
    "write": 'Deno.writeTextFileSync("DIR/written", "x"); console.log("LEAKED")',
    "program": 'new Deno.Command("cmd", {args: ["/c", "echo LEAKED"]}).outputSync(); console.log("LEAKED")',
    "node program": 'const c = await import("node:child_process"); console.log(c.execSync("echo LEAKED").toString())',
    "native library": 'Deno.dlopen("kernel32.dll", {}); console.log("LEAKED")',
    "static import": 'import value from "file:///DIR/secret.js"; console.log(value)',
    "static json": 'import value from "file:///DIR/secret.json" with { type: "json" }; console.log(value)',
    "dynamic import": 'console.log((await import("file:///DIR/secret.js")).default)',
    "computed import": 'const u = "file:///DIR/" + "secret.js"; console.log((await import(u)).default)',
    "computed json": 'const u = "file:///DIR/" + "secret.json"; '
                     'console.log(await import(u, { with: { type: "json" } }))',
    "remote import": 'import * as m from "https://deno.land/std@0.224.0/version.ts"; console.log("LEAKED", m)',
    "npm import": 'import * as m from "npm:is-odd"; console.log("LEAKED", m)',
    "worker": 'new Worker("file:///DIR/secret.js", { type: "module" }); '
              'await new Promise((r) => setTimeout(r, 500)); console.log("LEAKED")',
    "ask for permission": 'const s = await Deno.permissions.request({ name: "read" }); '
                          'if (s.state === "granted") console.log("LEAKED"); else throw new Error(s.state)',
    "unknown job": 'Deno.stdout.writeSync(new TextEncoder().encode(JSON.stringify('
                   '{ id: 1, job: "__import__", args: { design: "a" } }) + "\\n")); throw new Error("refused")',
    "path as a name": 'await crashdummy.build("../../escape", { script: "x" }); console.log("LEAKED")',
    "option as a name": 'await crashdummy.exportStep("--help"); console.log("LEAKED")',
}


@pytest.mark.parametrize("name", ATTEMPTS)
def test_refused(secret, name):
    with pytest.raises(ToolError) as refusal:
        run(ATTEMPTS[name].replace("DIR", secret.as_posix()))
    print(refusal.value)
    assert "LEAKED" not in str(refusal.value).replace(ATTEMPTS[name], "")
    assert not (secret / "written").exists()


def test_a_program_that_never_ends_is_stopped(monkeypatch):
    monkeypatch.setattr(arms, "TIME_LIMIT", 3)
    with pytest.raises(ToolError, match="stopped after 3 s"):
        run('console.log("before"); while (true) {}')


def test_the_jobs_work(secret):
    folder = secret / "work/designs/block"
    folder.mkdir(parents=True)
    (folder / "model.py").write_text(
        "from build123d import *\ndef model(size=10.0):\n    b = Box(size, 10, 10)\n"
        "    b.label, b.material = 'block', 'oak'\n    return b\n")
    reply = run("""
        type Size = { size: number };
        const params: Size = { size: 20 };
        const built = await crashdummy.build("block", { params });
        const faces = await crashdummy.build("block", { params, faces: "block" });
        const files = await crashdummy.exportStep("block");
        const error = await crashdummy.build("missing").catch((e: Error) => e.message);
        console.log({ size: built.parts[0].size_mm, brief: !built.parts[0].faces, faces: faces.parts[0].faces.length,
                      files: files.length, error });""")
    reply = json.loads(reply)
    assert reply.pop("error").startswith("ToolError: ValueError: no design 'missing'")
    assert reply == {"size": [20, 10, 10], "brief": True, "faces": 6, "files": 1}
