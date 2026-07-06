"""Launch the web UI:  python -m realignment.web [--port 8000] [--no-browser]"""

import argparse
import threading
import webbrowser

import uvicorn

from .server import app


def main() -> int:
    parser = argparse.ArgumentParser(prog="realignment.web")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    url = f"http://{args.host}:{args.port}"
    if not args.no_browser:
        # Open the page once the server has had a beat to come up.
        threading.Timer(1.0, webbrowser.open, [url]).start()
    print(f"REALIGNMENT web UI at {url}")
    uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    return 0


raise SystemExit(main())
