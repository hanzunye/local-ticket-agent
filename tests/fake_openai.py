"""Lokaler Fake-Server für die OpenAI-kompatible Schnittstelle (/v1/models, /v1/chat/completions).

Damit lassen sich OpenAICompatLLM und die Pipeline ohne echtes Modell und ohne Internet testen –
auch Antworten von Reasoning-Modellen (gpt-oss): reasoning_content, reasoning, <think>…</think>.

Remote-Profile (OpenRouter, STACKIT) behalten ihre echte base_url; http_client() leitet die Anfragen
per httpx.MockTransport auf diesen lokalen Server um. Es geht nichts ins Netz.
"""
from __future__ import annotations

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

KLASSIFIKATION = {"kategorie": "Sicherheit", "prioritaet": "P1", "zusammenfassung": "Virenwarnung auf Laptop",
                  "geraet": "HUB-NB03", "aktion": {"name": "geraet_isolieren", "parameter": {"geraet": "HUB-NB03"}},
                  "begruendung": "aktive Bedrohung"}
ENTWURF = "Guten Tag [NAME_1],\n\nbitte lassen Sie den Laptop eingeschaltet.\n\nViele Grüße\nIhr SysTec-Support-Team"
DENKEN = "GEHEIME DENKSCHRITTE: der Nutzer will …"


class FakeOpenAI:
    """mode: plain | reasoning_content | reasoning | think | only_reasoning | error_401"""

    def __init__(self, models=("fake-model",)) -> None:
        self.models = list(models)
        self.mode = "plain"
        self.klassifikation = dict(KLASSIFIKATION)
        self.mit_kosten = True  # usage.cost wie bei OpenRouter; False = wie STACKIT (nur Tokens)
        self.requests: list[dict] = []  # {"path", "headers", "body"}
        self.remote_urls: list[str] = []  # Ziel-URLs, wie der Client sie gesendet hat (nur über http_client())
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):  # still
                pass

            def _send(self, code: int, payload: dict) -> None:
                data = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                fake.requests.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": None})
                if self.path.endswith("/models"):
                    self._send(200, {"object": "list", "data": [{"id": m, "object": "model"} for m in fake.models]})
                else:
                    self._send(404, {"error": {"message": "not found"}})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))) or b"{}")
                fake.requests.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
                if not self.path.endswith("/chat/completions"):
                    return self._send(404, {"error": {"message": "not found"}})
                if fake.mode == "error_401":
                    key = self.headers.get("Authorization", "").removeprefix("Bearer ")
                    return self._send(401, {"error": {"message": f"Incorrect API key provided: {key}"}})
                as_json = (body.get("response_format") or {}).get("type") == "json_object"
                answer = json.dumps(fake.klassifikation, ensure_ascii=False) if as_json else ENTWURF
                if not as_json and "[KUNDE_1]" in body["messages"][-1]["content"]:
                    answer = ENTWURF.replace("Guten Tag [NAME_1],", "Guten Tag [NAME_1] ([KUNDE_1]),")
                msg = {"role": "assistant", "content": answer}
                if fake.mode == "reasoning_content":
                    msg["reasoning_content"] = DENKEN
                elif fake.mode == "reasoning":
                    msg["reasoning"] = DENKEN
                elif fake.mode == "think":
                    msg["content"] = f"<think>{DENKEN}</think>\n{answer}"
                elif fake.mode == "only_reasoning":
                    msg = {"role": "assistant", "content": "", "reasoning_content": DENKEN}
                self._send(200, {
                    "id": "chatcmpl-fake", "object": "chat.completion", "created": 0, "model": body.get("model"),
                    "provider": "FakeAnbieter",  # wie OpenRouter: wer die Anfrage bearbeitet hat
                    "choices": [{"index": 0, "message": msg,
                                 "finish_reason": "length" if fake.mode == "only_reasoning" else "stop"}],
                    "usage": {"prompt_tokens": 120, "completion_tokens": 40, "total_tokens": 160,
                              "completion_tokens_details": {"reasoning_tokens": 12},
                              **({"cost": 0.0000123} if fake.mit_kosten else {})},
                })

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/v1"
        self._thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)

    def __enter__(self) -> "FakeOpenAI":
        self._thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.server.shutdown()
        self.server.server_close()

    def http_client(self):
        """httpx-Client, der jede Anfrage (egal an welchen Host) an diesen Fake-Server weiterreicht."""
        try:  # neuere openai-SDKs bringen httpx2 mit, ältere httpx – gleiche Schnittstelle
            import httpx2 as httpx
        except ImportError:
            import httpx

        base = self.url.rsplit("/v1", 1)[0]

        def handler(request: httpx.Request) -> httpx.Response:
            self.remote_urls.append(str(request.url))
            pfad = "/v1/" + request.url.path.split("/v1/", 1)[1]  # /api/v1/chat/completions -> /v1/chat/completions
            headers = {k: v for k, v in request.headers.items() if k.lower() not in ("host", "content-length")}
            r = httpx.request(request.method, base + pfad, headers=headers, content=request.content)
            return httpx.Response(r.status_code, content=r.content,
                                  headers={"content-type": r.headers.get("content-type", "application/json")})

        return httpx.Client(transport=httpx.MockTransport(handler))

    def chat_bodies(self) -> list[dict]:
        return [r["body"] for r in self.requests if r["body"] is not None]
