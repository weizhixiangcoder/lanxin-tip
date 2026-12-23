"""Check local time and delivery state on scheduled and startup activations."""

import fcntl
import json
import os
import runpy
import sys
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Shanghai")
STATE = Path.home() / ".local/state/lanxin-reminders"
BRIEF = Path(__file__).with_name("brief.py")
SENDER = Path(__file__).with_name("send.py")
EXPECTED = {
    "water-1030",
    "water-1530",
    "brief-collect",
    "brief-publish",
    "weekly",
    "weekly-meeting",
}


def parse_time(value):
    hour, minute = map(int, value.split(":"))
    if not (0 <= hour <= 24 and 0 <= minute < 60 and (hour < 24 or minute == 0)):
        raise ValueError(f"无效时间 {value}")
    return hour * 60 + minute


def read_schedule():
    root = Path(__file__).resolve().parent
    path = root / "schedule.json"
    if not path.is_file():
        path = root.parent / "config/schedule.json"
    raw = json.loads(path.read_text())
    if set(raw) != EXPECTED:
        raise ValueError("schedule.json 任务名不完整或不匹配")
    jobs = {}
    for job, entry in raw.items():
        start = parse_time(entry["time"])
        end = parse_time(entry["until"])
        day = entry["weekday"]
        msg = entry["message"]
        if day is not None and (type(day) is not int or day not in range(7)):
            raise ValueError(f"星期配置有误 {job}")
        if start >= end:
            raise ValueError(f"截止时间必须晚于开始时间 {job}")
        if job.startswith("brief-"):
            if msg is not None:
                raise ValueError("早报任务的 message 应为 null")
        elif not isinstance(msg, str) or "提醒" not in msg or len(msg.encode()) > 1800:
            raise ValueError(f"消息应包含关键词提醒，且不能超过 1800 字节 {job}")
        jobs[job] = (start, end, day, msg)
    return jobs


SCHEDULE = read_schedule()


def due(job, now, since):
    start, end, weekday, _ = SCHEDULE[job]
    slot = now.replace(hour=start // 60, minute=start % 60, second=0, microsecond=0)
    return (
        slot >= since
        and start <= now.hour * 60 + now.minute < end
        and (weekday is None or weekday == now.weekday())
    )


def execute(job):
    STATE.mkdir(mode=0o700, parents=True, exist_ok=True)
    with (STATE / (job + ".lock")).open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        now = datetime.now(TZ)
        day = now.date().isoformat()
        status = STATE / (job + ".json")
        record = json.loads(status.read_text()) if status.exists() else {}
        if record.get("done") == day:
            print(job, "already completed today")
            return
        since = datetime.fromisoformat(record.get("since", "1970-01-01T00:00:00+08:00"))
        if not due(job, now, since):
            print(job, "outside active window")
            return
        message = SCHEDULE[job][3]
        if message is None:
            # brief.py uses its own cross-process lock and delivery history.
            os.execv(
                sys.executable, [sys.executable, "-I", str(BRIEF), job.split("-")[1]]
            )
        runpy.run_path(str(SENDER))["send"](message)
        record["done"] = day
        temp = status.with_suffix(".tmp")
        temp.write_text(json.dumps(record))
        temp.replace(status)
        print(job, "sent", day)


if __name__ == "__main__":
    os.umask(0o077)
    try:
        execute(sys.argv[1])
    except Exception as error:
        sys.exit(f"Lanxin scheduled task failed ({type(error).__name__})")
