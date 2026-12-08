"""End-to-end: web app + demo interview + question detection + streamed answers (AI mocked)."""
import json
import time

from fastapi.testclient import TestClient

from app import demo, server


class FakeLLM:
    def __init__(self):
        self.answer_calls, self.detect_calls, self.screen_checks = [], [], []
        self.on_screen = ("Q1: speed of the block", True)  # what the screen check reports: question, new?
        self.action = ""  # what the screen check says Me did since the last look
        self.typed = 0  # how far Me has typed the newest answer on screen (its line number)

    def provider(self):
        return "claude"

    def model(self, kind):
        return f"fake-{kind}"

    def has_key(self):
        return True

    async def complete(self, system, user, max_tokens=150, images=()):
        if images:
            self.screen_checks.append((user, list(images)))
            question, new = self.on_screen
            return json.dumps({"action": self.action, "new_question": new, "question": question, "typed": self.typed})
        self.detect_calls.append(user)
        return '{"needs_answer": false, "question": ""}'

    async def stream(self, instructions, docs, user, history=(), max_tokens=700, images=(), effort="", code=False,
                     on_status=None):
        user = "".join(history) + user
        self.answer_calls.append((instructions, docs, user))
        self.images = list(images)
        self.careful = (max_tokens, effort, code)
        for kind in ("thinking", "server_tool_use", "bash_code_execution_tool_result", "text") if on_status else ():
            on_status(kind)
        latest = user.split("latest turn:")[-1]
        if "process and a thread" in latest and "do not reply NO_ANSWER" not in user:
            for part in ["NO_", "ANSWER"]:
                yield part
            return
        for part in ["**I build web apps", " with Python.**\n", "- Point one\n", "- Point two"]:
            yield part


def collect(ws, until, timeout=20):
    events, end = [], time.time() + timeout
    while time.time() < end:
        ev = ws.receive_json()
        events.append(ev)
        if until(ev):
            return events
    raise AssertionError("timed out")


def test_demo_interview_end_to_end(monkeypatch):
    monkeypatch.setattr(demo, "WORD_S", 0.002)
    monkeypatch.setattr(demo, "SILENCE_S", 0.05)
    monkeypatch.setattr(demo, "SCRIPT", [(ch, text, 0.3) for ch, text, _ in demo.SCRIPT])
    fake = FakeLLM()
    monkeypatch.setattr(server.core, "llm", fake)

    with TestClient(server.app, client=("127.0.0.1", 50000)) as client:
        assert client.get("/").status_code == 200
        r = client.post("/api/docs/text", json={"name": "CV", "text": "Jane Cruz, Python developer"})
        assert r.json()["docs"][0]["name"] == "CV"

        with client.websocket_connect("/ws") as ws:
            snap = ws.receive_json()
            assert snap["type"] == "snapshot" and snap["status"]["state"] == "idle"
            assert client.post("/api/start", json={"demo": True}).status_code == 200
            events = collect(ws, lambda e: e["type"] == "saved")

        turns = {}
        for e in events:
            if e["type"] == "turn":
                turns[e["turn"]["id"]] = e["turn"]
        speakers = [t["speaker"] for t in turns.values()]
        assert speakers == ["interviewer", "me", "interviewer", "me", "interviewer", "me",
                            "interviewer", "interviewer", "interviewer"]

        det = {}
        for e in events:
            if e["type"] == "detector":
                det[e["turn_id"]] = e["result"]
        by_text = {turns[i]["final"][:20]: r for i, r in det.items()}
        assert by_text["Hi, thanks for joini"] == "skip"           # audio check -> no answer
        assert by_text["Great. So to start, "] == "question"       # tell me about yourself
        assert by_text["Okay, that's good to"] == "skip"           # statement -> fast model said no
        assert by_text["What's the differenc"] == "skip"           # answer model replied NO_ANSWER
        assert by_text["Last one from me. Wh"] == "question"

        starts = [e["answer"] for e in events if e["type"] == "answer_start"]
        assert len(starts) == 3  # yourself, deadline, five years
        a0 = starts[0]["id"]
        text = "".join(e["text"] for e in events if e["type"] == "answer_delta" and e["id"] == a0)
        assert text.startswith("**I build web apps with Python.**")
        assert len(fake.detect_calls) == 1
        # the answer prompt includes the uploaded file and the transcript so far
        instructions, docs, user = fake.answer_calls[0]
        assert "Jane Cruz" in docs and "Interviewer: Great. So to start" in user
        assert not any(e["type"] == "answer_start" and "NO_ANSWER" in json.dumps(e) for e in events)

        # Manual "Answer now" after the session uses the latest interviewer turn, forced
        with client.websocket_connect("/ws") as ws:
            snap = ws.receive_json()
            assert len(snap["answers"]) == 3 and snap["status"]["state"] == "idle"
            assert client.post("/api/answer", json={}).status_code == 200
            ev = collect(ws, lambda e: e["type"] == "answer_done")
            start = next(e for e in ev if e["type"] == "answer_start")
            assert start["answer"]["manual"] is True and "five years" in start["answer"]["question"]

        # Typed question
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            client.post("/api/answer", json={"question": "Explain process vs thread"})
            ev = collect(ws, lambda e: e["type"] == "answer_done")
            assert any(e["type"] == "answer_start" for e in ev)


class FakeWatcher:
    """Stands in for the screen-watching thread; the test calls on_change / on_error itself."""
    instances: list = []

    def __init__(self, on_change, on_error):
        self.on_change, self.on_error = on_change, on_error
        self.started = self.stopped = False
        self.rebaselines = []
        FakeWatcher.instances.append(self)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def rebaseline(self, shots=None):
        self.rebaselines.append(shots)


def first_answer(events):
    return next(e["answer"] for e in events if e["type"] == "answer_start")


def test_screen_button(monkeypatch):
    from app import core as core_mod
    from app import screen
    fake = FakeLLM()
    monkeypatch.setattr(server.core, "llm", fake)
    monkeypatch.setattr(screen, "capture", lambda: [b"monitor1", b"monitor2"])
    monkeypatch.setattr(screen, "Watcher", FakeWatcher)
    monkeypatch.setattr(core_mod, "SCREEN_MIN_GAP_S", 0.0)

    with TestClient(server.app, client=("127.0.0.1", 50000)) as client:
        server.core.hub.emit({"type": "clear"})  # no transcript left over from another test
        # Screen on: looks right away (no interviewer question needed), and every page shows it's watching.
        # The fast model reads the question off the pictures; the answer model then thinks it through, with Python.
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            assert client.post("/api/screen", json={"watch": True}).status_code == 200
            ev = collect(ws, lambda e: e["type"] == "answer_done")
        assert {"type": "screen_watch", "on": True} in ev
        start = first_answer(ev)
        assert start["screen"] is True and start["manual"] is True and start["question"] == "Q1: speed of the block"
        assert fake.screen_checks[-1] == ("Questions Me already got answers for (most recent last):\n(none yet)\n\n"
                                          "Attached: 2 picture(s) of Me's screen, taken just now (one per monitor).",
                                          [b"monitor1", b"monitor2"])
        assert fake.images == [b"monitor1", b"monitor2"] and fake.careful == (core_mod.SCREEN_MAX_TOKENS, "high", True)
        user = fake.answer_calls[-1][2]
        assert 'The question on Me\'s screen: "Q1: speed of the block"' in user and "2 picture(s) of Me's screen" in user
        w = FakeWatcher.instances[-1]
        assert w.started and w.rebaselines == [[b"monitor1", b"monitor2"]]  # later changes vs what the check saw
        # It shows what it's doing: reading the screen, the question it read, then the answer card straight away
        # (before the first word), what the answer model is doing, and the first words
        kinds = [(e["type"], e.get("state") or e.get("status")) for e in ev
                 if e["type"] in ("screen_state", "answer_start", "answer_status", "answer_delta")]
        assert kinds[:6] == [("screen_state", "reading"), ("screen_state", "new"), ("answer_start", None),
                             ("answer_status", "thinking"), ("answer_status", "python"), ("answer_status", "writing")]
        assert start["status"] == "thinking" and kinds[6][0] == "answer_delta"
        assert next(e for e in ev if e["type"] == "answer_done")["latency_ms"] is not None
        with client.websocket_connect("/ws") as ws:
            snap = ws.receive_json()  # a page opened later (the phone) sees it too, and the app's version
        assert snap["screen_watch"] is True and snap["screen_state"]["question"] == "Q1: speed of the block"
        assert snap["answers"][-1]["status"] == "writing" and snap["info"]["version"] == server.__version__

        # The screen changes but shows the same question (scrolled, zoomed, an option picked): no answer.
        # The check compares the last look's pictures with the new ones and says what Me did.
        checks, calls = len(fake.screen_checks), len(fake.answer_calls)
        fake.on_screen, fake.action = ("Q1: speed of the block", False), "scrolled down"
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            w.on_change()
            ev = collect(ws, lambda e: e["type"] == "screen_state" and e["state"] != "reading")
        assert ev[-1] == {"type": "screen_state", "state": "same", "question": "Q1: speed of the block",
                          "action": "scrolled down"}
        time.sleep(0.2)
        assert len(fake.screen_checks) == checks + 1 and len(fake.answer_calls) == calls
        user, images = fake.screen_checks[-1]
        assert "- Q1: speed of the block\n" in user and images == [b"monitor1", b"monitor2"] * 2
        assert user.endswith("Attached: 2 picture(s) of Me's screen from the last look, "
                             "then 2 taken just now (one per monitor each).")
        with client.websocket_connect("/ws") as ws:
            assert ws.receive_json()["screen_state"]["action"] == "scrolled down"  # the phone sees it too
        fake.action = ""

        # Typing the answer on screen: each check also says how far, as the newest answer's line number, and the
        # phone follows it. 0 (nothing typed, or the editor out of sight) keeps the last place, and so does the
        # same number again; a number past the end means all of it.
        for typed, expect in ((2, 2), (0, None), (2, None), (99, 3)):
            fake.typed = typed
            with client.websocket_connect("/ws") as ws:
                ws.receive_json()
                w.on_change()
                ev = collect(ws, lambda e: e["type"] == "screen_state" and e["state"] != "reading")
            got = [e for e in ev if e["type"] == "typed"]
            assert got == ([{"type": "typed", "id": start["id"], "line": expect}] if expect else []), (typed, got)
        assert ("(most recent last):\n- Q1: speed of the block\n\nThe newest answer Me got, line by line:\n"
                "1| **I build web apps with Python.**\n2| - Point one\n3| - Point two\nAttached: ") in fake.screen_checks[-1][0]
        with client.websocket_connect("/ws") as ws:
            assert ws.receive_json()["answers"][-1]["typed"] == 3  # a phone opened now starts at the same place
        fake.typed, checks = 0, checks + 4

        # Answer now while watching: looks at the screen afresh and answers it, even a question already answered
        # (no need to switch Screen off and on), and no "no interviewer question yet" without a recording
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            assert client.post("/api/answer", json={}).status_code == 200
            ev = collect(ws, lambda e: e["type"] == "answer_done")
        start = first_answer(ev)
        assert start["question"] == "Q1: speed of the block" and start["screen"] is True and start["manual"] is True
        assert len(fake.screen_checks) == checks + 2 and fake.careful[2] is True
        assert server.core._screen_answered == ["Q1: speed of the block"]  # remembered once

        # The next question: it answers by itself
        fake.on_screen = ("Q2: current through R2", True)
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            w.on_change()
            ev = collect(ws, lambda e: e["type"] == "answer_done")
        start = first_answer(ev)
        assert start["question"] == "Q2: current through R2" and start["manual"] is False and start["screen"] is True
        assert len(w.rebaselines) == checks + 3  # each check: later changes are compared with what it saw

        # Not again within the minimum gap
        monkeypatch.setattr(core_mod, "SCREEN_MIN_GAP_S", 60.0)
        w.on_change()
        time.sleep(0.3)
        assert len(fake.screen_checks) == checks + 3  # same, Answer now, Q2: nothing more
        monkeypatch.setattr(core_mod, "SCREEN_MIN_GAP_S", 0.0)

        # Pressing it again stops watching everywhere
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            client.post("/api/screen", json={"watch": False})
            ev = collect(ws, lambda e: e["type"] == "screen_watch")
        assert ev[-1]["on"] is False and w.stopped and server.core.watcher is None

        # The watcher failing (e.g. no display): it switches off and says why
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            client.post("/api/screen", json={"watch": True})
            collect(ws, lambda e: e["type"] == "answer_done")
            assert fake.screen_checks[-1][1] == [b"monitor1", b"monitor2"]  # watching anew: no "last look"
            FakeWatcher.instances[-1].on_error("Stopped watching your screen: no display")
            ev = collect(ws, lambda e: e["type"] == "notice")
        assert {"type": "screen_watch", "on": False} in ev and "no display" in ev[-1]["message"]
        assert server.core.watcher is None

        # Answer now without the setting sends no pictures
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            client.post("/api/answer", json={"question": "Explain recursion"})
            ev = collect(ws, lambda e: e["type"] == "answer_done")
        assert next(e["answer"] for e in ev if e["type"] == "answer_start")["screen"] is False
        assert fake.images == [] and "picture(s)" not in fake.answer_calls[-1][2]
        assert fake.careful == (700, "", False)  # spoken answers stay quick

        # With "look at my screen for every answer" on, typed questions get the pictures too
        client.post("/api/settings", json={"see_screen": True})
        try:
            with client.websocket_connect("/ws") as ws:
                ws.receive_json()
                client.post("/api/answer", json={"question": "Which option is right?"})
                collect(ws, lambda e: e["type"] == "answer_done")
            assert fake.images == [b"monitor1", b"monitor2"]
        finally:
            client.post("/api/settings", json={"see_screen": False})

        # A screen that can't be captured: a clear message, and Screen gives no blind answer
        def broken():
            raise screen.ScreenError("Couldn't take a picture of your screen: no display")
        monkeypatch.setattr(screen, "capture", broken)
        calls = len(fake.answer_calls)
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            client.post("/api/screen", json={"watch": True})
            ev = collect(ws, lambda e: e["type"] == "notice")
        assert ev[-1]["level"] == "error" and "no display" in ev[-1]["message"]
        assert len(fake.answer_calls) == calls
        client.post("/api/screen", json={"watch": False})

        # No AI key: Screen says so instead of watching for nothing
        monkeypatch.setattr(fake, "has_key", lambda: False)
        r = client.post("/api/screen", json={"watch": True})
        assert r.status_code == 400 and "API key" in r.json()["detail"] and server.core.watcher is None


def test_answer_lines_are_numbered_like_the_phone():
    """The phone numbers the same lines (tests/teleprompter.cjs T1): every one that isn't blank or a ``` fence."""
    from pathlib import Path

    from app.prompts import answer_lines
    lines = answer_lines((Path(__file__).parent / "fixtures" / "typed-answer.md").read_text(encoding="utf-8"))
    assert len(lines) == 59 and lines[1] == "class Node:" and lines[2].startswith("    def __init__(self, key")
    assert "" not in lines and lines[-1] == "- Space: O(capacity)."


def test_settings_and_errors():
    with TestClient(server.app, client=("127.0.0.1", 50000)) as client:
        info = client.post("/api/settings", json={
            "provider": "openai", "answer_style": "full", "anthropic_api_key": "sk-ant-x",
            "mic_device": "", "auto_answer": False, "font_scale": 9}).json()
        s = info["settings"]
        assert s["provider"] == "openai" and s["answer_style"] == "full" and s["font_scale"] == 2.0
        assert s["keys"]["anthropic_api_key"] is True and "anthropic_api_key" not in s
        # blank key in a later save keeps the stored key
        info = client.post("/api/settings", json={"anthropic_api_key": ""}).json()
        assert info["settings"]["keys"]["anthropic_api_key"] is True
        client.post("/api/settings", json={"provider": "claude", "auto_answer": True})

        # Real recording without a Deepgram key gives a clear message
        r = client.post("/api/start", json={"demo": False})
        assert r.status_code == 400 and "Deepgram" in r.json()["detail"]
        # Devices endpoint degrades gracefully off Windows
        d = client.get("/api/devices").json()
        assert d["available"] in (True, False)
        # Bad upload
        r = client.post("/api/docs", files=[("files", ("x.png", b"123", "image/png"))]).json()
        assert r["errors"] and not r["added"]


def test_phone_needs_the_qr_key(monkeypatch):
    import pytest
    from starlette.websockets import WebSocketDisconnect
    monkeypatch.setattr(server, "lan_ip", lambda: "192.168.1.20")
    asked = []
    monkeypatch.setattr(server, "ensure_firewall", lambda port: asked.append(port) or "ok")  # no real prompt
    with TestClient(server.app, client=("127.0.0.1", 50000)) as pc:
        p = pc.get("/api/phone").json()  # this computer needs no key
        assert p["url"] == f"http://192.168.1.20:8765/?k={server.PHONE_KEY}" and p["qr"].startswith("data:image/svg")
        assert p["firewall"] == "ok" and asked == [8765]

    with TestClient(server.app, client=("192.168.1.50", 50000)) as phone:  # another device on the Wi-Fi
        assert phone.get("/").status_code == 403
        assert phone.get("/api/info").status_code == 403
        assert phone.get("/static/follow.js").status_code == 403  # page scripts too
        assert phone.get("/?k=wrong").status_code == 403
        with pytest.raises(WebSocketDisconnect):
            with phone.websocket_connect("/ws"):
                pass
        r = phone.get(f"/?k={server.PHONE_KEY}", follow_redirects=False)  # scanned the QR code
        assert r.status_code == 303 and r.headers["location"].endswith("/") and "k=" not in r.headers["location"]
        assert phone.get("/").status_code == 200 and phone.get("/api/info").status_code == 200  # cookie from now on
        with phone.websocket_connect("/ws") as ws:
            assert ws.receive_json()["type"] == "snapshot"
        assert phone.get("/api/phone").json()["firewall"] == "skipped" and asked == [8765]  # prompt only on the PC


def test_port_owner_tells_this_app_from_others():
    import http.server
    import socket
    import threading

    def serve(body):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv

    ours = serve(json.dumps({"settings": {}, "version": server.__version__}).encode())
    old, theirs = serve(b'{"settings": {}}'), serve(b"<html>some other app</html>")
    try:
        assert server.port_owner(ours.server_port) == "copilot"  # already running: open it, don't crash
        assert server.port_owner(old.server_port) == "old"  # an older version left open: say so, don't open it
        assert server.port_owner(theirs.server_port) == "other"
    finally:
        ours.shutdown(), old.shutdown(), theirs.shutdown()
    with socket.socket() as s:  # a port nobody listens on
        s.bind(("127.0.0.1", 0))
        free = s.getsockname()[1]
    assert server.port_owner(free) is None


def test_quit_button_stops_the_app_from_this_computer_only(monkeypatch):
    from types import SimpleNamespace
    running = SimpleNamespace(should_exit=False)
    monkeypatch.setattr(server, "_server", running)
    with TestClient(server.app, client=("192.168.1.30", 50000)) as phone:
        phone.cookies.set(server.COOKIE, server.PHONE_KEY)
        assert phone.post("/api/quit").status_code == 403 and not running.should_exit  # not from the phone
    with TestClient(server.app, client=("127.0.0.1", 50000)) as pc:
        assert pc.post("/api/quit").json() == {"ok": True}
    assert running.should_exit  # uvicorn then shuts down, saving a recording in progress


def test_starting_a_new_version_stops_the_old_one_in_the_background():
    import http.server
    import threading

    def old_app(can_quit):
        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"settings": {}, "version": "1.0.0"}')

            def do_POST(self):
                self.send_response(200 if can_quit else 404)
                self.end_headers()
                self.wfile.write(b'{"ok": true}')
                if can_quit:
                    threading.Thread(target=srv.shutdown).start()

            def log_message(self, *a):
                pass
        srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=lambda: (srv.serve_forever(), srv.server_close()), daemon=True).start()
        return srv

    quits = old_app(True)
    assert server.port_owner(quits.server_port) == "old"
    assert server.stop_running(quits.server_port) is True and server.port_owner(quits.server_port) is None
    stuck = old_app(False)  # 1.7.0 and older have no Quit: the person closes its window
    try:
        assert server.stop_running(stuck.server_port) is False
    finally:
        stuck.shutdown()


def test_runs_in_the_background_and_stops(tmp_path):
    """run.bat / run.command start it in the background (no window to keep open): the launcher returns once the
    app answers. Starting again opens the one running; `run.bat stop` (or Quit in Settings) ends it."""
    import os
    import socket
    import subprocess
    import sys
    import urllib.request
    from app.config import ROOT
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    # its own data folder, and no keys from .env: the demo interview below makes no AI calls
    env = {**os.environ, "COPILOT_DATA_DIR": str(tmp_path), "ANTHROPIC_API_KEY": "", "OPENAI_API_KEY": "",
           "DEEPGRAM_API_KEY": ""}

    def run(*args):
        return subprocess.run([sys.executable, "-m", "app.server", "--port", str(port), "--no-browser", *args],
                              capture_output=True, text=True, env=env, cwd=ROOT, timeout=120)
    try:
        r = run("--background")
        assert r.returncode == 0 and "running in the background" in r.stdout, r.stdout + r.stderr
        assert server.port_owner(port) == "copilot"
        log = (tmp_path / "server.log").read_text(encoding="utf-8")
        assert f"running at http://127.0.0.1:{port}" in log and "Keep this window open" not in log
        r = run("--background")
        assert r.returncode == 0 and "already running" in r.stdout
        urllib.request.urlopen(urllib.request.Request(  # a recording in progress when it's stopped...
            f"http://127.0.0.1:{port}/api/start", data=b'{"demo": true}', headers={"Content-Type": "application/json"}))
        time.sleep(3)
    finally:
        r = run("--stop")
    assert r.returncode == 0 and "Stopped" in r.stdout and server.port_owner(port) is None
    assert "quitting" in (tmp_path / "server.log").read_text(encoding="utf-8")
    saved = list((tmp_path / "sessions").glob("*_demo.md"))  # ...is saved first
    assert len(saved) == 1 and "## Transcript" in saved[0].read_text(encoding="utf-8")
    assert "isn't running" in run("--stop").stdout


def test_http_and_https_on_one_port(tmp_path, monkeypatch):
    """Phone browsers that only open https:// links get the app too, on the same port as http."""
    import socket
    import ssl
    import threading
    import urllib.error
    import urllib.request

    import pytest
    import uvicorn
    monkeypatch.setattr(server, "DATA_DIR", tmp_path)
    monkeypatch.setattr(server, "lan_ip", lambda: "192.168.1.20")
    tls = server.tls_context()
    cert = (tmp_path / "tls.crt").read_bytes()
    server.tls_context()
    assert (tmp_path / "tls.crt").read_bytes() == cert  # made once, so phones only warn once

    sock = socket.create_server(("127.0.0.1", 0))
    sock.setblocking(False)
    port = sock.getsockname()[1]
    srv = server.OnePortServer(uvicorn.Config(server.app, log_level="warning", lifespan="off"), sock, tls)
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    for _ in range(500):
        if srv.started:
            break
        time.sleep(0.01)

    def get(scheme, ctx=None):
        with urllib.request.urlopen(f"{scheme}://127.0.0.1:{port}/api/info", context=ctx, timeout=5) as r:
            return json.load(r)

    idle = socket.create_connection(("127.0.0.1", port))  # a browser's spare connection that sends nothing yet
    try:
        assert "settings" in get("http")
        assert "settings" in get("https", ssl.create_default_context(cafile=str(tmp_path / "tls.crt")))
        with pytest.raises(urllib.error.URLError):  # a phone that turns the certificate down...
            get("https", ssl.create_default_context())
        assert "settings" in get("http")  # ...doesn't break the next visit
    finally:
        idle.close()
        srv.should_exit = True
        thread.join(5)
    assert not thread.is_alive()


def test_firewall_rule_is_added_once(monkeypatch):
    import subprocess
    import types
    monkeypatch.setattr(server.sys, "platform", "win32")
    exists = {"rule": False}
    monkeypatch.setattr(server.subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 0 if exists["rule"] else 1))
    prompts = []
    answer = {"code": 42}  # ShellExecuteW: > 32 means Windows ran it after the user said yes

    def shell_execute(hwnd, verb, exe, args, cwd, show):
        prompts.append((verb, exe, args))
        return answer["code"]
    monkeypatch.setattr(server.ctypes, "windll",
                        types.SimpleNamespace(shell32=types.SimpleNamespace(ShellExecuteW=shell_execute)), raising=False)

    assert server.ensure_firewall(8765) == "added"
    verb, exe, args = prompts[0]
    assert verb == "runas" and exe == "netsh" and "localport=8765" in args and "remoteip=localsubnet" in args
    answer["code"] = 5  # the user clicked No
    assert server.ensure_firewall(8765) == "declined"
    exists["rule"] = True
    assert server.ensure_firewall(8765) == "ok" and len(prompts) == 2  # never asks again once the rule exists
