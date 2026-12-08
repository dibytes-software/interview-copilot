"""Pictures of your screens for the AI, and watching them for a real change.

Nothing is saved: the pictures only go into the answer request.
"""
from __future__ import annotations

import io
import math
import threading
from collections import deque
from typing import Callable, Optional

import numpy as np
from PIL import Image

MAX_SIDE = 1568          # Claude's recommended longest side; bigger pictures only get shrunk again on its end
MAX_PIXELS = 1_150_000   # ~1.15 megapixels, for the same reason (and a smaller, faster upload)

# Watching: what counts as the screen changing. Each monitor is shrunk to a grid of cells; a change counts when
# enough cells differ from the pictures the AI last saw, have held still since, and aren't busy (busy cells only
# delay it). This only picks moments worth a look: the fast model then decides whether a new question is showing,
# so it leans towards looking too often (a pause in typing counts too). ponytail: fixed thresholds tuned on a
# practice exam at 1920x1080 and 1280x720; make them settings if real calls show misses.
INTERVAL_S = 1.0         # one check per second (~60 ms for two monitors)
THUMB = (160, 90)        # cells per monitor
CELL_DIFF = 24           # a cell changed when its brightness moved more than this (of 255)
SETTLE = 2               # checks a changed cell must hold still (a page still loading or text being typed)
BUSY_WINDOW = 15         # cells that moved more than BUSY_MOVES times in the last BUSY_WINDOW checks
BUSY_MOVES = 2           # are busy (a video, a scrolling transcript) and never count
MIN_AREA = 0.003         # 0.3% of one monitor: the next exam question is 0.5-4%, the mouse or a clock less.
                         # Picking an option or a typed sentence can pass too: the check then finds no new question.


class ScreenError(RuntimeError):
    pass


def to_jpeg(img: Image.Image) -> bytes:
    w, h = img.size
    scale = min(1.0, MAX_SIDE / max(w, h), math.sqrt(MAX_PIXELS / (w * h)))
    if scale < 1:
        img = img.resize((max(1, int(w * scale)), max(1, int(h * scale))), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=85)
    return buf.getvalue()


def _image(shot) -> Image.Image:
    return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")


def capture() -> list[bytes]:
    """One JPEG per monitor, so text stays readable when there are several. Raises ScreenError."""
    try:
        from mss import MSS
        with MSS() as sct:
            shots = [sct.grab(m) for m in sct.monitors[1:]]
    except Exception as e:  # no display (Linux on Wayland, a remote session), driver errors
        raise ScreenError(f"Couldn't take a picture of your screen: {e}") from e
    if not shots:
        raise ScreenError("Couldn't find a screen to look at.")
    return [to_jpeg(_image(s)) for s in shots]


class ChangeDetector:
    """Is the screen really different from what the AI last saw? Takes one grayscale grid per monitor."""

    def __init__(self) -> None:
        self.base: Optional[list[np.ndarray]] = None

    def rebaseline(self, frames: list[np.ndarray]) -> None:
        """The AI has seen this: compare later checks with it. Busy-ness history carries on."""
        cur = [f.astype(np.int16) for f in frames]
        if self.base is None or [c.shape for c in cur] != [b.shape for b in self.base]:
            self.prev = cur  # first check, or a monitor was plugged in or out
            self.still = [np.zeros(c.shape, np.int32) for c in cur]
            self.moves: deque = deque(maxlen=BUSY_WINDOW)
        self.base = cur

    def update(self, frames: list[np.ndarray]) -> bool:
        cur = [f.astype(np.int16) for f in frames]
        if self.base is None or [c.shape for c in cur] != [b.shape for b in self.base]:
            self.rebaseline(frames)
            return False
        moved = [np.abs(c - p) > CELL_DIFF for c, p in zip(cur, self.prev)]
        self.moves.append(moved)
        self.still = [np.where(m, 0, s + 1) for m, s in zip(moved, self.still)]
        self.prev = cur
        fired = False
        for i, (c, b, s) in enumerate(zip(cur, self.base, self.still)):
            busy = sum(mv[i].astype(np.int32) for mv in self.moves) > BUSY_MOVES
            fired |= bool(((np.abs(c - b) > CELL_DIFF) & (s >= SETTLE) & ~busy).mean() > MIN_AREA)
        return fired


def _thumb(shot) -> np.ndarray:
    return _grid(_image(shot))


def _grid(img: Image.Image) -> np.ndarray:
    return np.asarray(img.convert("L").resize(THUMB, Image.Resampling.BOX))


def jpeg_grids(shots: Optional[list[bytes]], monitors: int) -> Optional[list[np.ndarray]]:
    """The watcher's grids for capture()'s pictures (within 17 of 255 of the screen's own on a practice exam)."""
    try:
        grids = [_grid(Image.open(io.BytesIO(s))) for s in shots or []]
    except Exception:  # not a picture: compare with the screen as it is now instead
        return None
    return grids if len(grids) == monitors else None


class Watcher:
    """Checks the screens once a second in its own thread (mss wants the thread that opened it) and calls
    on_change while they're really different from what the AI last saw. Call rebaseline() once it looked."""

    def __init__(self, on_change: Callable[[], None], on_error: Callable[[str], None]):
        self.on_change, self.on_error = on_change, on_error
        self._stop, self._rebase = threading.Event(), threading.Event()
        self._rebase_shots: Optional[list[bytes]] = None
        self._thread = threading.Thread(target=self._run, name="screen-watch", daemon=True)

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def rebaseline(self, shots: Optional[list[bytes]] = None) -> None:
        """shots: the pictures the AI saw (from capture()). Compare with exactly those: a change made after
        they were taken but before the next check here still counts."""
        self._rebase_shots = shots
        self._rebase.set()

    def _run(self) -> None:
        detector = ChangeDetector()
        try:
            from mss import MSS
            with MSS() as sct:
                while not self._stop.wait(INTERVAL_S):
                    frames = [_thumb(sct.grab(m)) for m in sct.monitors[1:]]
                    if self._rebase.is_set():
                        self._rebase.clear()
                        detector.rebaseline(jpeg_grids(self._rebase_shots, len(frames)) or frames)
                    elif detector.update(frames):
                        self.on_change()
        except Exception as e:
            if not self._stop.is_set():
                self.on_error(f"Stopped watching your screen: {e}")
