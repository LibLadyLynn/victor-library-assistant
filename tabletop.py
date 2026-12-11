"""Run a tabletop Victor prototype on this computer only."""
import argparse
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from ask import load_snapshot
from catalog import ROOT
from victor_chat import Victor


def make_handler(victor):
    page = (ROOT / "tabletop.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass  # No query logging.

        def local_request(self):
            host = f"127.0.0.1:{self.server.server_port}"
            return self.headers.get("Host") == host and self.headers.get("Origin") in (
                None, f"http://{host}",
            )

        def send_body(self, kind, body):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if not self.local_request() or self.path != "/":
                return self.send_error(404)
            self.send_body("text/html; charset=utf-8", page)

        def do_POST(self):
            if not self.local_request() or self.path != "/ask":
                return self.send_error(404)
            if self.headers.get_content_type() != "application/json":
                return self.send_error(415)
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if not 0 < length <= 4096:
                    return self.send_error(413)
                question = json.loads(self.rfile.read(length))["question"]
                if not isinstance(question, str) or not 0 < len(question.strip()) <= 300:
                    return self.send_error(400)
            except (ValueError, TypeError, KeyError):
                return self.send_error(400)
            answer = victor.reply(question.strip())
            data = json.dumps({"reply": answer}, ensure_ascii=False).encode("utf-8")
            self.send_body("application/json; charset=utf-8", data)

    return Handler


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--catalog", type=Path, default=ROOT / "mock-brain.json")
    parser.add_argument("--label", default="Northwind mock catalog")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    try:
        victor = Victor(load_snapshot(args.catalog), args.label, False)
        with HTTPServer(("127.0.0.1", args.port), make_handler(victor)) as server:
            print(f"Open http://127.0.0.1:{server.server_port} on this computer.", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Victor could not start: {exc}\n")


if __name__ == "__main__":
    main()
