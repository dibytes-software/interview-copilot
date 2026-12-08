"""Local web app: http://127.0.0.1:8765  (run with:  python -m app.server)"""
from __future__ import annotations

import argparse
import asyncio
import ctypes
import json
import logging
import os
import secrets
import socket
import ssl
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import uvicorn

from fastapi import FastAPI, File, HTTPException, Request, UploadFile, WebSocket
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import __version__
from .config import DATA_DIR, ROOT, STATIC_DIR
from .core import Core, SessionError

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s: %(message)s", datefmt="%H:%M:%S")
log = logging.getLogger("server")

core = Core()


@asynccontextmanager
async def lifespan(app: FastAPI):
    core.hub.loop = asyncio.get_running_loop()
    # The AI libraries take ~5 s to load the first time: load them now, off the event loop, or the first answer
    # or screen check would freeze the app (and every page's updates) for that long.
    threading.Thread(target=lambda: [__import__(m) for m in ("anthropic", "openai")], daemon=True).start()
    yield
    await core.watch_screen(False)
    if core.session:
        await core.stop_session()


app = FastAPI(title="Interview Copilot", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

# -- phone access ---------------------------------------------------------------------
# The app listens on your Wi-Fi so your phone can open it. Anything that isn't this computer
# needs the key inside the QR code (then a cookie), so others on the same network can't see
# your transcripts, answers or files.
COOKIE = "copilot_key"
_LOCAL = {"127.0.0.1", "::1"}
_port = int(os.environ.get("PORT", "8765"))
_server = None  # the running OnePortServer, so Quit can stop it


def _phone_key() -> str:
    path = DATA_DIR / "phone_key"
    try:
        return path.read_text(encoding="utf-8").strip()
    except OSError:
        key = secrets.token_urlsafe(18)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(key, encoding="utf-8")
        return key


PHONE_KEY = _phone_key()


def _allowed(host: Optional[str], key: Optional[str]) -> bool:
    return host in _LOCAL or secrets.compare_digest(key or "", PHONE_KEY)


def lan_ip() -> Optional[str]:
    """This computer's address on the local network (no packet is sent)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("8.8.8.8", 80))  # picks the interface with the default route (your Wi-Fi)
            ip = s.getsockname()[0]
        except OSError:
            return None
    return None if ip.startswith("127.") else ip


def ensure_firewall(port: int) -> str:
    """Windows: a one-time firewall rule so devices on your own network (your phone) can connect.
    Adding it needs admin rights, so Windows asks once. Returns ok, added, declined or skipped."""
    if sys.platform != "win32":
        return "skipped"
    name = f"Interview Copilot (port {port})"
    try:
        if subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", f"name={name}"],
                          capture_output=True, timeout=15).returncode == 0:
            return "ok"
    except (OSError, subprocess.SubprocessError):
        return "skipped"
    # Only devices on your own subnet, on any network type, so the Wi-Fi can stay "Public".
    args = (f'advfirewall firewall add rule name="{name}" dir=in action=allow protocol=TCP '
            f"localport={port} remoteip=localsubnet")
    shown = ctypes.windll.shell32.ShellExecuteW(None, "runas", "netsh", args, None, 0)  # Windows permission prompt
    return "added" if shown > 32 else "declined"


@app.middleware("http")
async def phone_key_gate(request: Request, call_next):
    host = request.client.host if request.client else None
    if _allowed(host, request.cookies.get(COOKIE)):
        return await call_next(request)
    if _allowed(None, request.query_params.get("k")):  # first visit from the QR code
        resp = RedirectResponse(str(request.url.remove_query_params("k")), status_code=303)
        resp.set_cookie(COOKIE, PHONE_KEY, max_age=30 * 86400, httponly=True, samesite="lax")
        return resp
    return PlainTextResponse("Scan the QR code under Phone in Interview Copilot on your computer to open it here.",
                             status_code=403)


def _devices() -> dict:
    try:
        from .audio_capture import list_devices
        return {"available": True, **list_devices()}
    except Exception as e:
        return {"available": False, "error": str(e), "mics": [], "speakers": []}


def _info() -> dict:
    docs, trimmed = core.docs.combined()
    return {
        "settings": core.settings.public(),
        "docs": core.docs.list(),
        "docs_trimmed": trimmed,
        "version": __version__,
    }


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})  # a new version shows at once


@app.get("/api/info")
async def info():
    return _info()


@app.get("/api/devices")
async def devices():
    return await asyncio.to_thread(_devices)


@app.get("/api/phone")
async def phone(request: Request):
    ip = lan_ip()
    if not ip:
        return {"url": None, "qr": None, "firewall": "skipped"}
    # Only when clicked on this computer: that's where Windows shows its permission prompt.
    local = request.client is not None and request.client.host in _LOCAL
    firewall = await asyncio.to_thread(ensure_firewall, _port) if local else "skipped"
    import segno
    url = f"http://{ip}:{_port}/?k={PHONE_KEY}"
    return {"url": url, "qr": segno.make(url, error="m").svg_data_uri(scale=8, dark="#000", light="#fff"),
            "firewall": firewall}


@app.post("/api/settings")
async def update_settings(changes: dict):
    # Audio/transcription changes apply the next time Record is pressed; AI changes apply immediately.
    try:
        core.settings.update(changes)
    except (TypeError, ValueError) as e:
        raise HTTPException(400, f"Invalid setting: {e}")
    return _info()


@app.post("/api/settings/clear-key/{name}")
async def clear_key(name: str):
    core.settings.clear_key(name)
    return _info()


class StartBody(BaseModel):
    demo: bool = False


@app.post("/api/start")
async def start(body: StartBody):
    try:
        await core.start_session(demo=body.demo)
    except SessionError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@app.post("/api/stop")
async def stop():
    path = await core.stop_session()
    return {"ok": True, "saved": path}


class AnswerBody(BaseModel):
    question: str = ""


@app.post("/api/answer")
async def answer(body: AnswerBody):
    try:
        await core.manual_answer(body.question)
    except SessionError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


class ScreenBody(BaseModel):
    watch: bool


@app.post("/api/screen")
async def screen_watch(body: ScreenBody):
    """The Screen button: on = look now, then answer again whenever the screen really changes."""
    try:
        await core.watch_screen(body.watch)
    except SessionError as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@app.post("/api/docs")
async def upload_docs(files: list[UploadFile] = File(...)):
    added, errors = [], []
    for f in files:
        data = await f.read()
        try:
            added.append(await asyncio.to_thread(core.docs.add_file, f.filename or "file", data))
        except ValueError as e:
            errors.append(str(e))
    return {**_info(), "added": added, "errors": errors}


class TextDoc(BaseModel):
    name: str = "Pasted notes"
    text: str


@app.post("/api/docs/text")
async def add_text_doc(body: TextDoc):
    try:
        core.docs.add_text(body.name, body.text)
    except ValueError as e:
        raise HTTPException(400, str(e))
    return _info()


@app.delete("/api/docs/{doc_id}")
async def delete_doc(doc_id: str):
    core.docs.remove(doc_id)
    return _info()


@app.post("/api/quit")
async def quit_app(request: Request):
    """Quit in Settings. The app runs in the background, so this (or `run.bat stop`) is how it ends;
    a recording in progress is saved first."""
    if not request.client or request.client.host not in _LOCAL:
        raise HTTPException(403, "Quit Interview Copilot on the computer it runs on.")
    log.info("quitting")
    if _server:
        _server.should_exit = True  # uvicorn finishes this reply, then shuts down
    return {"ok": True}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    if not _allowed(ws.client.host if ws.client else None, ws.cookies.get(COOKIE)):
        await ws.close(code=1008)
        return
    await ws.accept()
    await core.hub.serve(ws, {"info": _info()})


def port_owner(port: int) -> Optional[str]:
    """Who already listens on the port: "copilot" (this app, e.g. a window left open), "old" (another version of
    it), "other", or None."""
    try:
        with socket.create_connection(("127.0.0.1", port), timeout=0.5):
            pass
    except OSError:
        return None
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/api/info", timeout=2) as r:
            info = json.load(r)
    except (OSError, ValueError):
        return "other"
    if "settings" not in info:
        return "other"
    return "copilot" if info.get("version") == __version__ else "old"


def stop_running(port: int, wait: float = 15.0) -> bool:
    """Ask the copy running on the port to quit, as Quit in Settings does, and wait until it has.
    False if it can't be asked: 1.7.0 and older have no Quit, so the person closes its window."""
    try:
        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/quit", data=b"", method="POST"),
                               timeout=5).close()
    except (OSError, ValueError):
        return False
    end = time.monotonic() + wait
    while time.monotonic() < end:
        if port_owner(port) is None:
            return True
        time.sleep(0.2)
    return False


def _phone_hint() -> str:
    return ("On your phone (same Wi-Fi): click Phone in the app and scan the QR code." if lan_ip()
            else "Phone access needs this computer to be on Wi-Fi or a network.")


def _stop_hint() -> str:
    return "run.bat stop" if sys.platform == "win32" else "./run.command stop"


def start_background(port: int, open_browser: bool) -> int:
    """run.bat / run.command: start the app with no window of its own, wait until it answers, then return,
    so the window that started it can close. Its output goes to data/server.log."""
    url, log_path = f"http://127.0.0.1:{port}", DATA_DIR / "server.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    # Its own (hidden) console on Windows, its own session elsewhere: closing the starting window doesn't end it.
    detach = ({"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP}
              if sys.platform == "win32" else {"start_new_session": True})
    with open(log_path, "w", encoding="utf-8") as out:
        child = subprocess.Popen([sys.executable, "-m", "app.server", "--port", str(port), "--no-browser"],
                                 stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, cwd=ROOT,
                                 env={**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8"}, **detach)
    end = time.monotonic() + 90  # the first start after an update loads a lot
    while port_owner(port) != "copilot":
        if child.poll() is not None or time.monotonic() > end:
            lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()[-25:]
            print(f"\n  Interview Copilot didn't start. The end of {log_path}:\n\n" + "\n".join(lines) + "\n")
            if child.poll() is None:
                child.kill()
            return 1
        time.sleep(0.25)
    if open_browser:
        webbrowser.open(url)
    print(f"\n  Interview Copilot {__version__} is running in the background at {url}\n  {_phone_hint()}\n"
          f"  You can close this window. To quit, click Quit in the app's Settings, or run: {_stop_hint()}\n")
    return 0


def stop_command(port: int) -> int:
    """run.bat stop / ./run.command stop"""
    owner = port_owner(port)
    if owner is None:
        print(f"\n  Interview Copilot isn't running (nothing at http://127.0.0.1:{port}).\n")
        return 0
    if owner == "other":
        print(f"\n  Port {port} is used by another program, not Interview Copilot.\n")
        return 1
    if stop_running(port):
        print("\n  Stopped Interview Copilot.\n")
        return 0
    print("\n  Couldn't stop it this way (versions before 1.8.0): close the window it runs in.\n")
    return 1


def tls_context() -> ssl.SSLContext:
    """A self-signed certificate, made on first run. Phone browsers that only open https:// links then
    show a one-time "not private" warning you can tap past, not "This site can't provide a secure connection"."""
    crt, key = DATA_DIR / "tls.crt", DATA_DIR / "tls.key"
    if not (crt.exists() and key.exists()):
        _make_cert(crt, key)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key)
    return ctx


def _make_cert(crt: Path, key: Path) -> None:
    import datetime
    import ipaddress

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import ec
    from cryptography.x509.oid import ExtendedKeyUsageOID, NameOID

    pk = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, "Interview Copilot")])
    now = datetime.datetime.now(datetime.timezone.utc)
    hosts = [x509.DNSName("localhost")] + [x509.IPAddress(ipaddress.ip_address(ip)) for ip in ("127.0.0.1", lan_ip()) if ip]
    cert = (x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(pk.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(now - datetime.timedelta(days=1))
            .not_valid_after(now + datetime.timedelta(days=800))  # Apple devices refuse more than 825 days
            .add_extension(x509.SubjectAlternativeName(hosts), critical=False)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.SERVER_AUTH]), critical=False)
            .sign(pk, hashes.SHA256()))
    crt.parent.mkdir(parents=True, exist_ok=True)
    with open(os.open(key, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f:  # private to you
        f.write(pk.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                 serialization.NoEncryption()))
    crt.write_bytes(cert.public_bytes(serialization.Encoding.PEM))


async def _peek(conn: socket.socket, wait: float = 10.0) -> bytes:
    """The first byte a client sent, left unread for whoever handles the connection; b"" if none came."""
    conn.setblocking(False)
    for _ in range(int(wait / 0.01)):  # ponytail: polls; a selector thread if hundreds of idle sockets ever matter
        try:
            return conn.recv(1, socket.MSG_PEEK)
        except BlockingIOError:
            await asyncio.sleep(0.01)
    return b""


class OnePortServer(uvicorn.Server):
    """http and https on one port. Phone browsers try https:// first and some never fall back to http;
    the first byte of a connection tells which one it speaks."""

    def __init__(self, config: uvicorn.Config, sock: socket.socket, tls: ssl.SSLContext):
        super().__init__(config)
        self.sock, self.tls, self.opening = sock, tls, set()

    async def startup(self, sockets=None) -> None:
        await super().startup(sockets=[])  # starts the app; connections are accepted below instead
        self.accepting = asyncio.create_task(self._accept())

    async def shutdown(self, sockets=None) -> None:
        self.accepting.cancel()
        try:
            await super().shutdown(sockets)  # stops a recording and saves its transcript
        finally:
            self.sock.close()  # last, so a free port means it has finished: `run.bat stop` and a newer version wait

    async def _accept(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            try:
                conn, _ = await loop.sock_accept(self.sock)
            except OSError:  # a client that hung up mid-accept, or out of file handles for a moment
                await asyncio.sleep(0.1)
                continue
            task = loop.create_task(self._open(conn))
            self.opening.add(task)
            task.add_done_callback(self.opening.discard)

    async def _open(self, conn: socket.socket) -> None:
        try:
            first = await _peek(conn)
            if first:
                tls = {"ssl": self.tls} if first == b"\x16" else {}  # 0x16 starts a TLS handshake
                await asyncio.get_running_loop().connect_accepted_socket(self._protocol, conn, **tls)
                return
        except (OSError, asyncio.TimeoutError):
            pass  # e.g. the browser turned down the self-signed certificate; it falls back to http or asks you
        conn.close()

    def _protocol(self) -> asyncio.Protocol:
        c = self.config
        return c.http_protocol_class(config=c, server_state=self.server_state, app_state=self.lifespan.state)


def main() -> None:
    global _port, _server

    parser = argparse.ArgumentParser(description="Interview Copilot")
    parser.add_argument("--port", type=int, default=_port)
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--background", action="store_true", help="run with no window (run.bat, run.command)")
    parser.add_argument("--stop", action="store_true", help="stop the copy running in the background")
    args = parser.parse_args()

    if args.stop:
        sys.exit(stop_command(args.port))
    _port = args.port
    url = f"http://127.0.0.1:{args.port}"
    owner = port_owner(args.port)
    if owner == "copilot":
        print(f"\n  Interview Copilot is already running at {url}. Opening it.\n"
              f"  To quit, click Quit in the app's Settings, or run: {_stop_hint()}\n")
        if not args.no_browser:
            webbrowser.open(url)
        return
    if owner == "old":
        if not stop_running(args.port):
            print(f"\n  An older version of Interview Copilot is still running at {url}.\n"
                  f"  Close its window (or press Ctrl+C in it), then start again to use version {__version__}.\n")
            sys.exit(1)
        print(f"\n  Stopped the older version that was running, to start version {__version__}.")
    if owner == "other":
        print(f"\n  Port {args.port} is being used by another program. Close that program, or add the line\n"
              f"  PORT={args.port + 1} to the .env file in this folder and start again.\n")
        sys.exit(1)
    if args.background:
        sys.exit(start_background(args.port, not args.no_browser))
    if not args.no_browser:
        threading.Timer(1.5, lambda: webbrowser.open(url)).start()
    quit_hint = ("Keep this window open. Press Ctrl+C to quit." if sys.stdout.isatty()  # else: in the background
                 else f"To quit, click Quit in the app's Settings, or run: {_stop_hint()}")
    print(f"\n  Interview Copilot {__version__} is running at {url}\n  {_phone_hint()}\n  {quit_hint}\n")
    # All interfaces so your phone can connect; phone_key_gate keeps other devices out.
    config = uvicorn.Config(app, log_level="warning")
    sock = socket.create_server(("0.0.0.0", args.port), backlog=config.backlog)
    sock.setblocking(False)
    _server = OnePortServer(config, sock, tls_context())
    _server.run()


if __name__ == "__main__":
    main()
