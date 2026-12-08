"""Screen pictures: sizing for the model, and what counts as the screen really changing."""
import io

import numpy as np
from PIL import Image

from app import screen
from app.screen import BUSY_WINDOW, ChangeDetector

H, W = screen.THUMB[1], screen.THUMB[0]
BLANK = np.full((H, W), 200, np.uint8)


def test_pictures_are_sized_for_the_model():
    for size in [(3840, 2160), (1920, 1080), (1280, 720), (800, 3000)]:
        out = Image.open(io.BytesIO(screen.to_jpeg(Image.new("RGB", size, "white"))))
        w, h = out.size
        assert out.format == "JPEG" and max(w, h) <= screen.MAX_SIDE and w * h <= screen.MAX_PIXELS
        assert abs(w / h - size[0] / size[1]) < 0.01  # same shape
    assert Image.open(io.BytesIO(screen.to_jpeg(Image.new("RGB", (1280, 720))))).size == (1280, 720)  # small: untouched


def with_block(rows, cols, value, frame=BLANK):
    out = frame.copy()
    out[rows, cols] = value
    return out


def test_a_new_problem_on_screen_counts_once_it_holds_still():
    d = ChangeDetector()
    assert d.update([BLANK, BLANK]) is False  # the first check is what the AI saw
    assert not any(d.update([BLANK, BLANK]) for _ in range(5))  # nothing changes
    problem = with_block(slice(10, 60), slice(20, 100), 40)  # a big block on the second monitor
    # appears (still moving) -> held still once -> held still twice: now it counts, and keeps counting
    assert [d.update([BLANK, problem]) for _ in range(4)] == [False, False, True, True]
    d.rebaseline([BLANK, problem])  # the AI looked
    assert not any(d.update([BLANK, problem]) for _ in range(5))


def test_the_next_question_counts_even_if_it_came_before_the_watcher_caught_up():
    q2 = with_block(slice(50, 60), slice(20, 42), 60)
    q3 = with_block(slice(50, 60), slice(20, 42), 140)  # 1.5% of the screen
    d = ChangeDetector()
    d.update([q2])
    d.update([q3])  # Next was clicked just after the check took its pictures of Q2...
    d.rebaseline([q2])  # ...so the watcher compares with what the check saw, not with the screen now
    assert [d.update([q3]) for _ in range(2)] == [False, True]


def test_typing_counts_now_and_then_and_the_check_decides():
    d = ChangeDetector()
    d.update([BLANK])
    typed, fired = BLANK, []
    for step in range(60):  # a few cells of new text a second for a minute: 240 cells, 1.7% of the screen
        col = 20 + 4 * (step % 20)
        typed = with_block(20 + step // 20, slice(col, col + 4), 60, typed)
        if d.update([typed]):
            fired.append(step)
            d.rebaseline([typed])  # the check looked
    assert 3 <= len(fired) <= 6  # about one look per 45 typed cells, not one a second


def test_video_mouse_and_clock_do_not_count():
    d = ChangeDetector()
    d.update([BLANK, BLANK])
    # a video tile (a quarter of the screen) changing every check
    for i in range(10):
        assert not d.update([with_block(slice(0, 45), slice(0, 80), 60 if i % 2 else 140), BLANK])
    # ...then pausing for a few seconds: still busy, so it still doesn't count
    paused = with_block(slice(0, 45), slice(0, 80), 60)
    assert not any(d.update([paused, BLANK]) for _ in range(4))
    # a mouse pointer or a clock: a few cells
    assert not any(d.update([paused, with_block(slice(80, 83), slice(150, 153), 0)]) for _ in range(4))


def test_a_long_paused_video_counts_again_and_monitor_changes_rebaseline():
    d = ChangeDetector()
    d.update([BLANK])
    for i in range(6):
        d.update([with_block(slice(0, 45), slice(0, 80), 60 if i % 2 else 140)])
    paused = with_block(slice(0, 45), slice(0, 80), 60)
    fired = [d.update([paused]) for _ in range(BUSY_WINDOW + 2)]
    assert not fired[0] and fired[-1]  # once it's been still for the whole busy window, it's a real change
    assert d.update([BLANK, BLANK]) is False  # a monitor plugged in: start over, no false alarm
