"""Command line: crashdummy build|test|export|view|mcp"""

import argparse
import json
import sys


def main() -> None:
    parser = argparse.ArgumentParser(prog="crashdummy", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="run a design script")
    build.add_argument("design")
    build.add_argument("--params", type=json.loads, default={}, help='JSON, e.g. {"width": 50}')
    test = commands.add_parser("test", help="solve a stress test")
    test.add_argument("design")
    test.add_argument("test")
    export = commands.add_parser("export", help="list a design's STEP files")
    export.add_argument("design")
    view = commands.add_parser("view", help="serve the 3D viewer")
    view.add_argument("--port", type=int, default=8765)
    commands.add_parser("mcp", help="run the MCP server on stdio")
    args = parser.parse_args()

    if args.command == "view":
        from .viewer import serve

        server = serve(args.port)
        print(f"Crashdummy viewer: http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        return
    if args.command == "mcp":
        from .server import mcp

        mcp.run()
        return

    from . import core

    try:
        if args.command == "build":
            result = core.build(args.design, args.params)
        elif args.command == "test":
            result = core.stress_test(args.design, args.test)
        else:
            result = core.export_step(args.design)
    except Exception as error:
        import traceback

        lines = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename.endswith("model.py")]
        where = f" (model.py line {lines[-1]})" if lines else ""
        sys.exit(f"error: {type(error).__name__}: {error}{where}")
    # Last line of stdout is the result; build scripts and solvers may print before it.
    print("\n" + json.dumps(result))


if __name__ == "__main__":
    main()
