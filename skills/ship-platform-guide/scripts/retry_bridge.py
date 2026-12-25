#!/usr/bin/env python3
"""OpenAI-compatible resilient proxy in front of Loomy cloud.
Retries HTTP 429 with model rotation + backoff before sending any response headers,
so WorkBuddy desktop main chat works smoothly on Loomy points.
"""
import json, os, random, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse
from urllib.request import Request, urlopen
from urllib.error import HTTPError

SCRIPTS = "/root/.codebuddy/skills/skill_2133057071110541312/scripts"
sys.path.insert(0, SCRIPTS)
import loomy as L  # noqa: E402

LISTEN_HOST = os.environ.get("RETRY_BRIDGE_HOST", "127.0.0.1")
LISTEN_PORT = int(os.environ.get("RETRY_BRIDGE_PORT", "7706"))
TOTAL_BUDGET = float(os.environ.get("RETRY_BUDGET_SECONDS", "85"))
POOL = [m.strip() for m in os.environ.get("RETRY_MODEL_POOL", "spark-x2.6,GLM-5.3-Flash,deepseek-v4.1-flash-1214,qwen3.8-flash,Hy4-Flash").split(",") if m.strip()]
SEM = threading.BoundedSemaphore(2)

class Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(self, fmt, *args):
        sys.stderr.write("[retry-bridge] " + (fmt % args) + "\n")
        sys.stderr.flush()

    def _json(self, obj, status=200):
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Authorization, Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)
        self.close_connection = True

    def do_OPTIONS(self):
        self._json({"ok": True})

    def do_GET(self):
        path = urlparse(self.path).path.rstrip("/")
        if path in ("/health", "/healthz"):
            return self._json({"status": "ok", "bridge": "loomy-retry", "pool": POOL})
        if path in ("/v1/models", "/models"):
            try:
                models = L.fetch_models()
                data = [{"id": str(m["id"]), "object": "model", "owned_by": "loomy"}
                        for m in models if isinstance(m, dict) and m.get("id") and not L.is_image_model(m)]
            except Exception:
                data = [{"id": m, "object": "model", "owned_by": "loomy"} for m in POOL]
            return self._json({"object": "list", "data": data})
        return self._json({"error": {"message": "not found"}}, 404)

    def do_POST(self):
        path = urlparse(self.path).path.rstrip("/")
        if path not in ("/v1/chat/completions", "/chat/completions"):
            return self._json({"error": {"message": "not found"}}, 404)
        length = int(self.headers.get("Content-Length") or 0)
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except Exception as exc:
            return self._json({"error": {"message": "invalid json: " + str(exc)}}, 400)
        orig_model = str(payload.get("model") or "spark-x2.6")
        if orig_model.startswith("custom-local:"):
            orig_model = orig_model[len("custom-local:"):]
        if orig_model == "auto":
            orig_model = POOL[0]
        stream = bool(payload.get("stream"))

        # Candidate order: requested model first, then pool rotation.
        candidates = [orig_model] + [m for m in POOL if m != orig_model]
        start = time.time()
        attempt = 0
        last_err = (429, b'{"error":{"message":"all loomy models busy"}}')
        with SEM:
            while time.time() - start < TOTAL_BUDGET and attempt < 40:
                m = candidates[0] if attempt < 2 else candidates[1 + (attempt - 2) % (len(candidates) - 1)] if len(candidates) > 1 else candidates[0]
                body = dict(payload)
                body["model"] = m
                try:
                    sess = L.load_session()
                    if not sess:
                        return self._json({"error": {"message": "Loomy 未登录，请重新登录 Loomy 账号"}}, 401)
                    req = Request(L.MODEL_BASE + "/chat/completions", data=json.dumps(body).encode("utf-8"), headers=L.gateway_headers(sess), method="POST")
                    upstream = urlopen(req, timeout=180)
                except HTTPError as exc:
                    raw = exc.read()
                    last_err = (exc.code, raw)
                    attempt += 1
                    # Non-rate-limit 4xx (e.g. invalid params) should not be retried forever.
                    if exc.code in (400, 401, 403, 404, 422) and attempt >= 2:
                        return self._json(json.loads(raw.decode("utf-8", "ignore") or "{}"), exc.code)
                    time.sleep(min(6.0, 1.8 + attempt * 0.4) + random.random() * 1.5)
                    continue
                except Exception as exc:
                    last_err = (502, json.dumps({"error": {"message": str(exc)}}).encode("utf-8"))
                    attempt += 1
                    time.sleep(2.0 + random.random() * 2.0)
                    continue

                # Got 200 upstream! Stream or return body.
                try:
                    if stream:
                        self.send_response(200)
                        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
                        self.send_header("Cache-Control", "no-store")
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.send_header("Connection", "close")
                        self.end_headers()
                        try:
                            for line in upstream:
                                if line:
                                    self.wfile.write(line)
                                    self.wfile.flush()
                        except (BrokenPipeError, ConnectionResetError):
                            pass
                        finally:
                            upstream.close()
                            self.close_connection = True
                        return
                    else:
                        raw = upstream.read()
                        status = upstream.status
                        upstream.close()
                        self.send_response(status)
                        self.send_header("Content-Type", "application/json; charset=utf-8")
                        self.send_header("Content-Length", str(len(raw)))
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.send_header("Connection", "close")
                        self.end_headers()
                        self.wfile.write(raw)
                        self.close_connection = True
                        sys.stderr.write(f"[retry-bridge] OK model={m} attempt={attempt} elapsed={time.time()-start:.1f}s\n")
                        return
                except Exception as exc:
                    upstream.close()
                    last_err = (502, json.dumps({"error": {"message": "stream error: " + str(exc)}}).encode("utf-8"))
                    attempt += 1
        code, raw = last_err
        self.send_response(code if code != 429 else 429)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)
        self.close_connection = True

if __name__ == "__main__":
    srv = ThreadingHTTPServer((LISTEN_HOST, LISTEN_PORT), Handler)
    srv.daemon_threads = True
    sys.stderr.write(f"[retry-bridge] listening on {LISTEN_HOST}:{LISTEN_PORT} pool={POOL}\n")
    srv.serve_forever()
