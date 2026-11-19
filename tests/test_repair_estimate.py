"""The repair clock says something steady and true: waiting for fitters is not a countdown."""
from types import SimpleNamespace

from fow import maintenance as MT


def _vehicle(**ai):
    v = SimpleNamespace(parts={"radio": 1}, ai=dict(ai), crew=3, vt=SimpleNamespace(speed=10))
    return v


def test_a_job_that_needs_fitters_has_no_minutes_yet():
    v = _vehicle(maint={"radio": 900.0}, maint_rate=0.0)
    job, mins, why = MT.work_left(v)
    assert (job, mins, why) == ("radio", None, "fitters")


def test_finished_work_waits_for_parts():
    v = _vehicle(maint={"radio": MT.JOBS["radio"][1]}, maint_rate=3.0)
    assert MT.work_left(v) == ("radio", None, "parts")


def test_minutes_are_rounded_so_the_estimate_does_not_chatter():
    v = _vehicle(maint={"radio": 2000.0}, maint_rate=4.0)      # 1600 man-seconds left at 4/s
    job, mins, why = MT.work_left(v)
    assert job == "radio" and why == "" and mins % 2 == 0
    assert mins == 6
