"""Simulate restarts and network failure without calling Lanxin or Codex."""

import runpy
import tempfile
from datetime import datetime, timedelta
from pathlib import Path
from unittest.mock import Mock, patch

ROOT = Path(__file__).resolve().parents[1] / "src"
g = runpy.run_path(str(ROOT / ("scheduled.py")))["execute"].__globals__
b = runpy.run_path(str(ROOT / "brief.py"))["main"].__globals__
s = runpy.run_path(str(ROOT / ("send.py")))["send"].__globals__
wed = datetime(2026, 12, 30, 0, 0, tzinfo=g["TZ"])
start = wed - timedelta(days=1)


def jobs(minute, day=wed):
    now = day + timedelta(minutes=minute)
    return {k for k in g["SCHEDULE"] if g["due"](k, now, start)}


assert jobs(510) == set()
assert jobs(525) == {"brief-collect"}
assert jobs(540) == {"brief-publish"}
assert jobs(629) == {"brief-publish", "weekly"}
assert jobs(630) == {"brief-publish", "weekly", "water-1030"}
assert jobs(720) == {"weekly", "water-1030"}
assert jobs(929) == {"weekly", "water-1030"}
assert jobs(930) == {"weekly", "water-1530"}
assert jobs(1020) == {"weekly", "water-1530", "weekly-meeting"}
assert jobs(0, wed + timedelta(days=1)) == set()
assert jobs(1020, wed + timedelta(days=1)) == {"water-1530"}
assert not g["due"]("water-1030", wed.replace(hour=11), wed.replace(hour=10, minute=31))

with tempfile.TemporaryDirectory() as tmp:
    g["STATE"] = b["STATE"] = Path(tmp)
    clock = g["datetime"] = b["datetime"] = Mock()
    clock.fromisoformat = datetime.fromisoformat
    clock.now.return_value = wed.replace(hour=11, minute=5)
    fake = Mock()
    with patch.object(runpy, "run_path", return_value={"send": fake}):
        fake.side_effect = SystemExit(75)
        try:
            g["execute"]("water-1030")
        except SystemExit as error:
            assert error.code == 75
        assert not (Path(tmp) / "water-1030.json").exists()
        fake.side_effect = None
        fake.reset_mock()
        for _ in range(2):
            for job in ["water-1030", "water-1530", "weekly", "weekly-meeting"]:
                g["execute"](job)
        assert fake.call_count == 2
        b["collect"] = Mock(
            return_value=dict(day=str(wed.date()), items=[], message="test")
        )
        b["main"]("publish")
        b["main"]("publish")
        assert fake.call_count == 3 and b["collect"].call_count == 1
        clock.now.return_value = wed.replace(hour=17, minute=30)
        for _ in range(2):
            for job in ["water-1030", "water-1530", "weekly", "weekly-meeting"]:
                g["execute"](job)
        assert fake.call_count == 5
        clock.now.return_value = wed.replace(day=31, hour=12)
        b["main"]("publish")
        assert fake.call_count == 5 and b["collect"].call_count == 1
        g["execute"]("water-1030")
        assert fake.call_count == 6

with (
    patch("http.client.HTTPSConnection") as https,
    patch.object(
        Path,
        "read_text",
        side_effect=[
            "https://example.invalid/open/apigw/v1/bot/hook/messages/create?hook_token=dummy",
            "test",
        ],
    ),
):
    https.return_value.connect.side_effect = OSError()
    try:
        s["send"]("test")
    except SystemExit as e:
        assert e.code == 75
    else:
        raise AssertionError
    https.return_value.request.assert_not_called()
print("Recovery simulations passed")
