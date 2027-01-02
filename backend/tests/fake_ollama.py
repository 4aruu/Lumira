"""A tiny HTTP server that answers like Ollama, so tests use the real `ollama` client."""

import json
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


class FakeOllama:
    def __init__(self, models: list[str]) -> None:
        self.models = models
        self.generate_requests: list[dict] = []
        self.chat_requests: list[dict] = []
        # What /api/chat writes next, in order; a number is sent as an HTTP error instead.
        self.replies: list[str | int] = []
        self.delay = 0.0  # seconds /api/chat waits before answering
        self.port = 0


@contextmanager
def fake_ollama(models: list[str]) -> Iterator[FakeOllama]:
    state = FakeOllama(models)

    class Handler(BaseHTTPRequestHandler):
        def _reply(self, status: int, body: dict) -> None:
            payload = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def do_GET(self) -> None:  # noqa: N802 - name fixed by BaseHTTPRequestHandler
            self._reply(200, {"models": [{"model": name} for name in state.models]})

        def do_POST(self) -> None:  # noqa: N802
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/api/chat":
                state.chat_requests.append(body)
                time.sleep(state.delay)
                reply = state.replies.pop(0)
                if isinstance(reply, int):
                    self._reply(reply, {"error": "prediction aborted"})
                else:
                    message = {"role": "assistant", "content": reply}
                    self._reply(200, {"model": body["model"], "message": message, "done": True})
                return
            state.generate_requests.append(body)
            if body["model"] in state.models or f"{body['model']}:latest" in state.models:
                self._reply(200, {"model": body["model"], "response": "", "done": True})
            else:
                self._reply(404, {"error": f"model '{body['model']}' not found"})

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    state.port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield state
    finally:
        server.shutdown()
        server.server_close()
