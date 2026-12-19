"""测试专注倒计时，所有时间均由测试控制。"""
import pytest

from tracker.focus import FocusTimer


def test_choose_duration_and_reset():
    timer = FocusTimer()
    assert (timer.state, timer.minutes, timer.display) == ("idle", 25, "25:00")
    assert timer.select(5)
    assert timer.display == "05:00"
    timer.start()
    assert not timer.select(10)
    timer.pause()
    assert not timer.select(15)
    timer.reset()
    timer.pause()
    assert (timer.state, timer.remaining, timer.progress) == ("idle", 300, 0)
    assert not timer.tick()


def test_delayed_tick_finishes_once_and_can_restart():
    now = 100.0
    timer = FocusTimer(1, clock=lambda: now)
    timer.start()
    now += 30.25
    timer.start()
    assert timer.display == "00:30"
    assert timer.progress == pytest.approx(30.25 / 60)
    assert not timer.tick()
    now += 300
    timer.pause()
    assert timer.remaining == 0
    assert timer.tick()
    assert (timer.state, timer.display, timer.progress) == ("done", "00:00", 1)
    assert not timer.tick()
    timer.start()
    assert (timer.state, timer.display, timer.progress) == ("running", "01:00", 0)
    now += 60
    assert timer.tick()
    assert timer.select(15)
    assert timer.state == "idle" and timer.minutes == 15


def test_pausing_freezes_fractional_seconds_without_rounding_drift():
    now = 0.0
    timer = FocusTimer(1, clock=lambda: now)
    timer.start()
    for _ in range(4):
        now += 0.25
        timer.pause()
        paused = timer.progress
        now += 100
        assert not timer.tick()
        assert timer.progress == paused
        timer.start()
    assert timer.display == "00:59"
    now += 58.875
    assert timer.remaining == 1 and not timer.tick()
    now += 0.125
    assert timer.tick()


@pytest.mark.parametrize("invalid", [0, -2, 1.5, True, "25"])
def test_reject_invalid_minutes(invalid):
    with pytest.raises(ValueError):
        FocusTimer(invalid)
