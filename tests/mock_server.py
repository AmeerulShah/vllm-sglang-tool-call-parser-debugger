"""A stand-in for a vLLM or SGLang server: the endpoints toolcall-check --server uses, nothing else.

It answers every chat request with a fixed raw model output (as token ids) and a fixed client-facing message,
the way a server with a parser bug would.
"""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer


def serve(engine, raw_output, message, version, parser=None, reasoning_parser=None, token_ids=True, stream=None,
          prompt_tail=None):
    """stream: [(raw_text_of_delta, client_delta), ...] for streamed requests; the raw texts join to raw_output.
    prompt_tail: how the rendered prompt ends (e.g. "<think>\n\n</think>\n\n"), reported as prompt_token_ids."""
    ids = list(range(1000, 1000 + len(raw_output)))  # one fake id per character; /detokenize maps them back
    prompt = "<|im_start|>assistant\n" + (prompt_tail or "")
    pids = list(range(100000, 100000 + len(prompt)))
    seen = {}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, obj, code=200):
            body = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/v1/models":
                return self._send({"data": [{"id": "mock-model"}]})
            if engine == "vllm" and self.path == "/version":
                return self._send({"version": version})
            if engine == "sglang" and self.path == "/model_info":
                return self._send({"tool_call_parser": parser, "reasoning_parser": reasoning_parser})
            if engine == "sglang" and self.path == "/server_info":
                return self._send({"version": version})
            self._send({"detail": "Not Found"}, 404)

        def do_POST(self):
            req = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            if self.path == "/v1/chat/completions" and req.get("stream"):
                seen["stream"] = req
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.end_headers()
                pos = 0
                for raw, delta in stream:
                    choice = {"index": 0, "delta": delta, "finish_reason": None}
                    if engine == "vllm" and req.get("return_token_ids"):
                        choice["token_ids"] = ids[pos:pos + len(raw)]
                    pos += len(raw)
                    self.wfile.write(f"data: {json.dumps({'choices': [choice]})}\n\n".encode())
                self.wfile.write(b"data: [DONE]\n\n")
                return
            if self.path == "/v1/chat/completions":
                seen["chat"] = req
                choice = {"index": 0, "message": message, "finish_reason": getattr(H, "finish_reason_value", "tool_calls")}
                if token_ids and req.get("return_token_ids"):
                    choice["token_ids" if engine == "vllm" else "response_token_ids"] = ids
                return self._send({"choices": [choice], **({"prompt_token_ids": pids} if prompt_tail and
                                                           req.get("return_token_ids") else {})})
            if self.path == "/detokenize":
                seen["detokenize"] = req
                text = "".join(prompt[i - 100000] if i >= 100000 else raw_output[i - 1000] for i in req["tokens"])
                return self._send({"prompt": text} if engine == "vllm" else {"text": text})
            self._send({"detail": "Not Found"}, 404)

    srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, f"http://127.0.0.1:{srv.server_address[1]}", seen
