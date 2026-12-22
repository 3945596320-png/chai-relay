#!/usr/bin/env python3
"""CH AI relay: CORS-friendly streaming proxy to BlockRun (and whitelisted hosts)."""
import json, os, sys, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("PORT", "8080"))
DEF = "https://blockrun.ai/api/v1/chat/completions"
ALLOW = {
    "https://blockrun.ai/api/v1/chat/completions",
    "https://api.groq.com/openai/v1/chat/completions",
    "https://api.cerebras.ai/v1/chat/completions",
    "https://api.openai.com/v1/chat/completions",
    "https://api.deepseek.com/chat/completions",
    "https://open.bigmodel.cn/api/paas/v4/chat/completions",
    "https://api.grexlabs.in/v1/chat/completions",
}

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s - %s\n" % (self.address_string(), fmt % args))

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, X-Target")
        self.send_header("Access-Control-Max-Age", "86400")

    def _text(self, code, text, ctype="text/plain; charset=utf-8"):
        b = text.encode("utf-8")
        self.send_response(code)
        self._cors()
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(b)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(b)
        except Exception:
            pass

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.send_header("Content-Length", "0")
        self.end_headers()

    def do_GET(self):
        if self.path.startswith("/health") or self.path == "/":
            self._text(200, "ok")
        else:
            self._text(404, "not found")

    def do_POST(self):
        try:
            n = int(self.headers.get("Content-Length", "0") or "0")
            raw = self.rfile.read(n) if n > 0 else b""
        except Exception as e:
            return self._text(400, "bad request: %s" % e)
        try:
            json.loads(raw.decode("utf-8"))
        except Exception:
            return self._text(400, "body must be JSON")

        target = (self.headers.get("X-Target") or DEF).strip()
        if target not in ALLOW:
            return self._text(403, "target not allowed")

        fwd = {"Content-Type": "application/json", "Accept": "text/event-stream, application/json"}
        auth = self.headers.get("Authorization")
        if auth:
            fwd["Authorization"] = auth
        req = urllib.request.Request(target, data=raw, headers=fwd, method="POST")
        try:
            resp = urllib.request.urlopen(req, timeout=180)
        except urllib.error.HTTPError as e:
            body = b""
            try:
                body = e.read()
            except Exception:
                pass
            self.send_response(e.code)
            self._cors()
            self.send_header("Content-Type", e.headers.get("Content-Type", "application/json"))
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            try: self.wfile.write(body)
            except Exception: pass
            return
        except Exception as e:
            return self._text(502, "upstream error: %s" % e)

        self.send_response(resp.status)
        self._cors()
        self.send_header("Content-Type", resp.headers.get("Content-Type", "text/event-stream; charset=utf-8"))
        self.send_header("Cache-Control", "no-cache, no-store")
        self.send_header("X-Accel-Buffering", "no")
        self.send_header("Connection", "close")
        self.end_headers()
        try:
            while True:
                chunk = resp.read(1024)
                if not chunk:
                    break
                self.wfile.write(chunk)
                self.wfile.flush()
        except Exception:
            pass
        finally:
            try: resp.close()
            except Exception: pass
        self.close_connection = True

if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", PORT), Handler).serve_forever()
