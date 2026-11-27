"""toolcall-check watch: a pass-through proxy in front of your server that checks every tool call as it happens.

    toolcall-check watch --server http://localhost:8000 --port 8001
    # point your agent at http://localhost:8001/v1 instead of :8000/v1

Each tool-calling chat request is forwarded unchanged, except that the server is asked for the output token ids,
which are removed again before the response reaches your client. After each response, toolcall-check decodes
the ids on the server (special tokens kept), compares what your client received with what the model wrote, and
prints a verdict. Streaming responses are passed through as they arrive; the checks run in the background.
"""
from __future__ import annotations

import json
import os
import queue
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

HOP = {"host", "content-length", "connection", "accept-encoding", "transfer-encoding"}


class Accumulator:
    """Rebuilds what a client sees from streamed chunks, and keeps each delta's token ids."""

    def __init__(self):
        self.content, self.reasoning, self.calls, self.chunk_ids, self.finish = "", "", [], [], None
        self.counts, self.fields, self.prompt_ids = {}, set(), None

    def add(self, ev, strip_ids):
        self.prompt_ids = self.prompt_ids or (ev.pop("prompt_token_ids", None) if strip_ids else ev.get("prompt_token_ids"))
        for ch in ev.get("choices") or []:
            if ch.get("index", 0) != 0:
                continue
            ids = ch.pop("token_ids", None) if strip_ids else ch.get("token_ids")
            if ids:
                self.chunk_ids.append(list(ids))
            self.finish = ch.get("finish_reason") or self.finish
            d = ch.get("delta") or {}
            self.content += d.get("content") or ""
            self.reasoning += d.get("reasoning_content") or d.get("reasoning") or ""
            self.fields |= {k for k in ("reasoning", "reasoning_content") if d.get(k)}
            for tc in d.get("tool_calls") or []:
                i = tc.get("index", len(self.calls))
                while len(self.calls) <= i:
                    self.calls.append({"name": None, "arguments": "", "id": None})
                seen = self.counts.setdefault(i, {"ids": 0, "type": False, "first_id": None})
                if seen["first_id"] is None:
                    seen["first_id"] = bool(tc.get("id"))
                seen["ids"] += bool(tc.get("id"))
                seen["type"] |= tc.get("type") == "function"
                self.calls[i]["id"] = self.calls[i]["id"] or tc.get("id")
                f = tc.get("function") or {}
                self.calls[i]["name"] = (self.calls[i]["name"] or "") + f["name"] if f.get("name") else self.calls[i]["name"]
                self.calls[i]["arguments"] += f.get("arguments") or ""
        return ev

    def result(self):
        problems = []
        for i, c in sorted(self.counts.items()):
            if c["ids"] > 1:
                problems.append(f"call {i}: id sent {c['ids']} times")
            elif c["ids"] == 0:
                problems.append(f"call {i}: no id sent")
            elif not c["first_id"]:
                problems.append(f"call {i}: id missing from the call's first delta")
            if not c["type"]:
                problems.append(f'call {i}: type "function" never sent')
        return {"content": self.content or None, "reasoning": self.reasoning or None, "calls": self.calls,
                "finish_reason": self.finish, "problems": problems, "reasoning_fields": sorted(self.fields),
                "prompt_token_ids": self.prompt_ids}


def run(a, engine, version, server):
    from . import capture as C
    from .analyze import analyze
    from .ui import GREEN, RED, YELLOW, calls_line

    base = server["base"]
    jobs = queue.Queue()
    counter = {"n": 0}
    lock = threading.Lock()
    stats = {"checked": 0, "problems": 0}

    def worker():  # runs in the main thread: the engines' parsers are timed with signals
        while True:
            n, req, ids, chunk_ids, server_got, stream_got = jobs.get()
            try:
                model = req.get("model") or server.get("model")
                text = C.detokenize(base, ids, model, a.api_key)
                chunks = C.delta_texts(base, chunk_ids, model, a.api_key) if chunk_ids else None
                multi = sum(len(c) > 1 for c in chunk_ids or [])
                out = os.path.join(a.out, f"request-{n:04d}")
                os.makedirs(out, exist_ok=True)
                open(os.path.join(out, "request.json"), "w").write(json.dumps(req, ensure_ascii=False, indent=1))
                open(os.path.join(out, "raw-output.txt"), "w", encoding="utf-8").write(text)
                got_ = stream_got or server_got or {}
                pstate = C.prompt_state(base, got_.get("prompt_token_ids"), model, a.api_key)
                held = C.held_texts(chunks, C.stop_hold(req)) if chunks and C.stop_hold(req) else None
                code, r, term, report = analyze(engine, server["engine"], version, text, out=out, parser=a.parser,
                                                tools=req.get("tools"), request=req, server=server,
                                                server_got=server_got, stream_got=stream_got, chunks=chunks,
                                                multi=multi, reasoning_parser=a.reasoning_parser,
                                                prompt_state=pstate, held=held)
                stats["checked"] += 1
                got = stream_got or server_got or {}
                if r is None and code == 1 and "broke the request" in term:
                    stats["problems"] += 1
                    print("\n" + RED(f"✗ #{n}") + "\n" + term + "\n", flush=True)
                elif r is None and code == 1:  # plain text: the model chose not to call a tool
                    print(f"· #{n} no tool call: the model answered in text", flush=True)
                elif code == 0:
                    print(GREEN("✓") + f" #{n} {calls_line(got.get('calls'), got.get('content'))}", flush=True)
                elif code == 2:
                    print(f"· #{n} not checked: {term}", flush=True)
                elif not (r.get("_server_diff") or r.get("_stream_diff")):
                    print(YELLOW("!") + f" #{n} your client got it right, but the parser is fragile on this output: "
                          f"{r['verdict']}  → {report}", flush=True)
                else:
                    stats["problems"] += 1
                    print("\n" + RED(f"✗ #{n}") + "\n" + term + "\n", flush=True)
            except Exception as e:  # never take the proxy down
                import traceback
                tb = traceback.extract_tb(e.__traceback__)[-1]
                print(f"· #{n} could not be checked: {type(e).__name__}: {e} ({os.path.basename(tb.filename)}:"
                      f"{tb.lineno})", flush=True)
            jobs.task_done()


    class Proxy(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.0"  # one response per connection; streaming ends when the connection closes

        def log_message(self, *args):
            pass

        def _forward(self, body):
            req = urllib.request.Request(base + self.path, data=body, method=self.command,
                                         headers={k: v for k, v in self.headers.items() if k.lower() not in HOP})
            try:
                return urllib.request.urlopen(req, timeout=3600)
            except urllib.error.HTTPError as e:
                return e

        def _relay(self, resp, body=None):
            self.send_response(resp.status if hasattr(resp, "status") else resp.code)
            for k, v in resp.headers.items():
                if k.lower() not in HOP:
                    self.send_header(k, v)
            data = resp.read() if body is None else body
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            self._relay(self._forward(None))

        def do_POST(self):
            body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
            if not self.path.rstrip("/").endswith("/chat/completions"):
                return self._relay(self._forward(body))
            try:
                req = json.loads(body)
            except ValueError:
                return self._relay(self._forward(body))
            if not req.get("tools") or req.get("tool_choice") == "none":
                return self._relay(self._forward(body))
            stream = bool(req.get("stream"))
            asked = bool(req.get("return_token_ids"))
            want_ids = server["engine"] == "vllm" or not stream  # SGLang sends no ids while streaming
            fwd = dict(req, return_token_ids=True) if want_ids else req
            resp = self._forward(json.dumps(fwd).encode())
            with lock:
                counter["n"] += 1
                n = counter["n"]
            if (getattr(resp, "status", None) or resp.code) >= 400:
                return self._relay(resp)
            if not stream:
                data = json.loads(resp.read())
                ch = (data.get("choices") or [{}])[0]
                ids = ch.get("token_ids") or ch.get("response_token_ids")
                got = C.server_result(data)  # before the ids the client didn't ask for are removed
                if not asked:
                    for c in data.get("choices") or []:
                        c.pop("token_ids", None), c.pop("response_token_ids", None), c.pop("prompt_token_ids", None)
                    data.pop("prompt_token_ids", None)
                self._relay(resp, json.dumps(data).encode())
                if ids:
                    jobs.put((n, req, ids, None, got, None))
                else:
                    print(f"· #{n} not checked: the server returned no token ids", flush=True)
                return
            self.send_response(resp.status)
            for k, v in resp.headers.items():
                if k.lower() not in HOP:
                    self.send_header(k, v)
            self.end_headers()
            acc = Accumulator()
            for line in resp:
                s = line.decode()
                if s.startswith("data:") and s[5:].strip() not in ("", "[DONE]"):
                    try:
                        ev = acc.add(json.loads(s[5:]), strip_ids=not asked)
                        s = "data: " + json.dumps(ev, ensure_ascii=False) + "\n"
                    except ValueError:
                        pass
                self.wfile.write(s.encode())
                self.wfile.flush()
            if acc.chunk_ids:
                jobs.put((n, req, [i for c in acc.chunk_ids for i in c], acc.chunk_ids, None, acc.result()))
            else:  # no raw output (SGLang sends no ids while streaming): the request contract can still be checked
                from .analyze import contract
                broken = contract(req, acc.result())
                if broken:
                    stats["problems"] += 1
                    print("\n" + RED(f"✗ #{n}") + " Your server broke the request's tool-call contract: "
                          + "; ".join(broken) + ".\n", flush=True)
                else:
                    print(f"· #{n} streamed without token ids (SGLang sends none): request contract held; send it "
                          f"without streaming for the full check", flush=True)

    srv = ThreadingHTTPServer(("127.0.0.1", a.port), Proxy)
    print(f"toolcall-check watch · {server['engine']} {server.get('version') or ''} at {base} · parser "
          f"{a.parser or 'auto'}\nPoint your agent at http://127.0.0.1:{a.port}/v1 . Reports go to "
          f"{os.path.abspath(a.out)}. Ctrl-C to stop.\n", flush=True)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    try:
        worker()
    except KeyboardInterrupt:
        print(f"\nChecked {stats['checked']} tool-calling responses; {stats['problems']} came back wrong.")
    return 1 if stats["problems"] else 0
