"""Per-user installation, upgrade and removal for Linux with systemd."""

import argparse
import fcntl
import json
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime
from getpass import getpass
from pathlib import Path
from zoneinfo import ZoneInfoNotFoundError

ROOT = Path(__file__).resolve().parent
HOME = Path.home()
CONFIG = HOME / ".config/lanxin-tip"
APP = HOME / ".local/share/lanxin-tip"
STATE = HOME / ".local/state/lanxin-reminders"
UNITS = HOME / ".config/systemd/user"
OLD = HOME / ".config/lanxin-weekly"
SOURCE = ROOT / "src"
SCRIPTS = ("brief.py", "scheduled.py", "send.py")
MARKER = "# Managed by lanxin-tip"
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def run(*args, **opts):
    return subprocess.run(args, check=True, **opts)


def ctl(*args):
    run("systemctl", "--user", *args)


def render_units(schedule):
    files = {}
    for job, (start, end, weekday, _) in schedule.items():
        if not 0 <= start < end <= 1440 or weekday not in (*range(7), None):
            raise ValueError(f"时间配置有误 {job}")
        clock = f"{start // 60:02}:{start % 60:02}"
        calendar = (
            ("*-*-* " if weekday is None else WEEKDAYS[weekday] + " *-*-* ")
            + clock
            + ":00"
        )
        for ext in ["service", "timer"]:
            template = (ROOT / "systemd" / (ext + ".in")).read_text()
            files[f"lanxin-{job}.{ext}"] = template.format(
                job=job,
                clock=clock,
                calendar=calendar,
                timeout=270 if job.startswith("brief-") else 45,
            )
    return files


def write(path, text, mode=0o600):
    if path.is_symlink():
        raise ValueError(f"拒绝覆盖符号链接 {path}")
    with tempfile.NamedTemporaryFile(
        dir=path.parent, delete=False, mode="w", encoding="utf-8"
    ) as f:
        tmp = Path(f.name)
        try:
            f.write(text)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.replace(tmp, path)
        finally:
            tmp.unlink(missing_ok=True)


def credentials(folder):
    if folder is None:
        for source in [CONFIG, OLD]:
            if all((source / name).is_file() for name in ["webhook", "secret"]):
                folder = source
                break
    if folder is None:
        if not sys.stdin.isatty():
            raise ValueError(
                "首次安装需要交互终端，或用 --credentials-dir 指定配置目录。"
            )
        print("请从同一个蓝信机器人复制两项配置，输入不会回显。")
        hook = getpass("Webhook 地址：").strip()
        secret = getpass("加签密钥：").strip()
    else:
        hook = (folder / "webhook").read_text().strip()
        secret = (folder / "secret").read_text().strip()
    runpy.run_path(str(SOURCE / "send.py"))["validate_hook"](hook)
    if not secret or any(c.isspace() for c in secret):
        raise ValueError("加签密钥为空或含空白字符。")
    return {"webhook": hook + "\n", "secret": secret + "\n"}


def linger():
    result = run(
        "loginctl",
        "show-user",
        str(os.getuid()),
        "-p",
        "Linger",
        "--value",
        capture_output=True,
        text=True,
    )
    return result.stdout.strip() == "yes"


def verify(files):
    for name in SCRIPTS:
        compile((SOURCE / name).read_text(), name, "exec")
    with tempfile.TemporaryDirectory(prefix="lanxin-tip-") as tmp:
        for name, text in files.items():
            (Path(tmp) / name).write_text(text)
        run("systemd-analyze", "--user", "verify", *[str(Path(tmp) / n) for n in files])
    print("已验证程序及 6 组 systemd 配置。")
    codex = shutil.which("codex")
    print(
        "检测到 Codex CLI，摘要需要有效登录。"
        if codex
        else "未检测到 Codex，早报将使用标题版。"
    )


def known_files(files, remove=False):
    existing = []
    for name in files:
        path = UNITS / name
        if not path.exists() and not path.is_symlink():
            continue
        if path.is_symlink():
            raise ValueError(f"同名文件是链接，已停止操作 {path}")
        text = path.read_text()
        if not text.startswith(MARKER + "\n"):
            # Recognize earlier local units only as a matched timer/service pair.
            if remove:
                continue
            job = name[len("lanxin-") :].rsplit(".", 1)[0]
            service = UNITS / f"lanxin-{job}.service"
            expected = (
                "ExecStart=/usr/bin/python3 -I %h/.config/lanxin-weekly/scheduled.py "
                + job
            )
            if (
                not service.is_file()
                or expected not in service.read_text().splitlines()
                or (name.endswith(".timer") and "Description=Lanxin " not in text)
            ):
                raise ValueError(f"发现其他程序的同名配置，未覆盖 {path}")
        existing.append(name)
    return existing


def uninstall(files):
    existing = known_files(files, remove=True)
    timers = [n for n in existing if n.endswith(".timer")]
    services = [n for n in existing if n.endswith(".service")]
    if timers:
        ctl("disable", "--now", *timers)
    if services:
        ctl("stop", *services)
    for name in existing:
        (UNITS / name).unlink()
    if (APP / ".managed").is_file():
        for name in (*SCRIPTS, "schedule.json", ".managed"):
            (APP / name).unlink(missing_ok=True)
        if not any(APP.iterdir()):
            APP.rmdir()
    ctl("daemon-reload")
    print("已移除本项目管理的任务和程序，保留凭据、订阅、历史记录和用户 Linger 设置。")


def install(files, schedule, args):
    existing = known_files(files)
    if APP.exists() and any(APP.iterdir()) and not (APP / ".managed").exists():
        raise ValueError(f"目标目录已被占用 {APP}")
    secrets = credentials(args.credentials_dir)
    if not args.login_only and not linger():
        print("启用开机自启，系统可能请求授权。")
        run("loginctl", "enable-linger", str(os.getuid()))
        if not linger():
            raise ValueError("Linger 未启用，请检查系统登录管理服务。")
    for directory in [CONFIG, APP, STATE, UNITS]:
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    CONFIG.chmod(0o700)
    now = datetime.now(schedule["TZ"]).isoformat()
    # Each job gets a separate cutoff, preserved on upgrades.
    for job in schedule["SCHEDULE"]:
        path = STATE / (job + ".json")
        if not path.exists():
            write(path, json.dumps({"since": now}) + "\n")
    if not (CONFIG / "feeds.tsv").exists():
        previous = HOME / ".local/share/lanxin-brief/feeds.tsv"
        feed = (
            previous if previous.is_file() and existing else ROOT / "config/feeds.tsv"
        )
        write(CONFIG / "feeds.tsv", feed.read_text())
    updates = {APP / name: (SOURCE / name).read_text() for name in SCRIPTS}
    updates[APP / "schedule.json"] = (ROOT / "config/schedule.json").read_text()
    updates[APP / ".managed"] = MARKER + "\n"
    updates.update({UNITS / name: text for name, text in files.items()})
    updates.update({CONFIG / name: text for name, text in secrets.items()})
    if shutil.which("codex"):
        bins = [
            str(Path(shutil.which(cmd)).parent)
            for cmd in ("codex", "node")
            if shutil.which(cmd)
        ]
        updates[CONFIG / "codex-bin"] = os.pathsep.join(dict.fromkeys(bins)) + "\n"
    previous = {p: p.read_text() if p.exists() else None for p in updates}
    timers = [name for name in files if name.endswith(".timer")]
    old_timers = [name for name in timers if name in existing]
    if old_timers:
        ctl("stop", *old_timers)
    try:
        for path, text in updates.items():
            write(path, text)
        ctl("daemon-reload")
        ctl("enable", "--now", *timers)
        for name in timers:
            ctl("is-enabled", "--quiet", name)
            ctl("is-active", "--quiet", name)
    except (Exception, KeyboardInterrupt):
        print("安装失败，恢复原文件。", file=sys.stderr)
        new = [n for n in timers if n not in old_timers]
        if new:
            subprocess.run(
                ["systemctl", "--user", "disable", "--now", *new], check=False
            )
        for path, old in previous.items():
            if old is None:
                path.unlink(missing_ok=True)
            elif not path.is_symlink():
                write(path, old)
        ctl("daemon-reload")
        if old_timers:
            ctl("restart", *old_timers)
        raise
    print("安装完成。6 项任务均已启用，时间按北京时间计算。")
    if args.login_only:
        print("未修改用户 Linger，未登录时运行取决于系统设置。")
    ctl("list-timers", "--all", "lanxin-*", "--no-pager")


def main():
    parser = argparse.ArgumentParser(description="蓝信 AI 桌面研发早报及提醒")
    actions = parser.add_mutually_exclusive_group()
    actions.add_argument("--check", action="store_true", help="只检查安装环境和模板")
    actions.add_argument(
        "--uninstall", action="store_true", help="卸载本项目的程序和任务"
    )
    parser.add_argument(
        "--credentials-dir", type=Path, help="目录中应有 webhook 和 secret 两个文件"
    )
    parser.add_argument(
        "--login-only", action="store_true", help="不更改 Linger，仅设置用户任务"
    )
    args = parser.parse_args()
    if os.geteuid() == 0:
        raise ValueError("请使用运行机器人的普通用户执行，不要使用 sudo 运行安装脚本。")
    os.umask(0o077)
    schedule = runpy.run_path(str(SOURCE / "scheduled.py"))
    files = render_units(schedule["SCHEDULE"])
    ctl("show", "--property=Version", "--value")
    if args.check:
        verify(files)
        known_files(files)
        if args.credentials_dir:
            credentials(args.credentials_dir)
        print(
            "开机运行已启用。"
            if linger()
            else "当前未启用 Linger，默认安装会尝试启用。"
        )
        return
    # Serialize installations without creating a lock file inside the project.
    fd = os.open(HOME, os.O_RDONLY | os.O_DIRECTORY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if args.uninstall:
            uninstall(files)
        else:
            verify(files)
            install(files, schedule, args)
    finally:
        os.close(fd)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(
            f"{exc.cmd[0]} 执行失败，请检查当前用户的 systemd 会话或 Linger 权限。"
        )
    except ZoneInfoNotFoundError:
        sys.exit("缺少 Asia/Shanghai 时区，请安装 tzdata。")
    except (OSError, ValueError, EOFError, KeyError, TypeError, AttributeError) as exc:
        sys.exit(f"安装检查未通过。{exc}")
