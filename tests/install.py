"""Install the project in a temporary home with simulated user services."""

import json
import os
import runpy
import subprocess
import tempfile
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with tempfile.TemporaryDirectory(prefix="lanxin tip ") as tmp:
    home = Path(tmp)
    env = dict(
        os.environ,
        HOME=tmp,
        PATH=tmp + ":/usr/bin:/bin",
        XDG_CONFIG_HOME=tmp + "/.config",
    )
    for name, cmd in [
        (
            "systemctl",
            'echo "$@" >> "$HOME/log"; if [ "$2" = "enable" ] && [ -e "$HOME/fail" ]; then exit 1; fi',
        ),
        (
            "loginctl",
            'case "$1" in enable-linger) touch "$HOME/linger";; show-user) if [ -e "$HOME/linger" ]; then echo yes; else echo no; fi;; esac',
        ),
        ("systemd-analyze", 'test "$2" = verify && test "$#" -eq 14'),
    ]:
        path = home / name
        path.write_text("#!/bin/sh\n" + cmd + "\n")
        path.chmod(0o700)

    def call(*args, fail=False):
        result = subprocess.run(
            [str(ROOT / "install.sh"), *args],
            cwd=tmp,
            env=env,
            input="",
            text=True,
            capture_output=True,
        )
        assert bool(result.returncode) == fail, result.stderr
        assert "test-token" not in result.stdout + result.stderr
        assert "fake-secret" not in result.stdout + result.stderr

    cred = home / "auth"
    cred.mkdir()
    (cred / "webhook").write_text(
        "https://example.invalid/open/apigw/v1/bot/hook/messages/create?hook_token=test-token"
    )
    (cred / "secret").write_text("fake-secret")
    conf = home / ".config/lanxin-tip"
    units = home / ".config/systemd/user"
    app = home / ".local/share/lanxin-tip"
    state = home / ".local/state/lanxin-reminders"
    call("--check", "--credentials-dir", "auth")
    assert not conf.exists()
    call("--credentials-dir", "auth")
    assert (home / "linger").is_file()
    assert (
        len(list(units.glob("*.timer"))) == 6
        and len(list(units.glob("*.service"))) == 6
    )
    assert len(list(state.glob("*.json"))) == 6
    assert (conf / "secret").stat().st_mode & 0o777 == 0o600
    assert (conf / "webhook").read_text().strip() == (cred / "webhook").read_text()
    assert "10:30:00 Asia/Shanghai" in (units / "lanxin-water-1030.timer").read_text()
    for t in units.glob("*.timer"):
        assert (
            "Persistent=true" in t.read_text() and "OnStartupSec=90s" in t.read_text()
        )
    for file in [*units.iterdir(), *app.iterdir()]:
        assert (
            "test-token" not in file.read_text()
            and "fake-secret" not in file.read_text()
        )
    with patch.dict(os.environ, env):
        bot = runpy.run_path(str(app / "send.py"))
        with patch("http.client.HTTPSConnection") as mock:
            client = mock.return_value
            client.getresponse.return_value.status = 200
            client.getresponse.return_value.read.return_value = b'{"errCode":0}'
            bot["send"]("【提醒】测试")
            sent = json.loads(client.request.call_args.args[2])
            assert (
                sent["sign"]
                and sent["timestamp"]
                and sent["msgData"]["text"]["content"] == "【提醒】测试"
            )
            client.getresponse.return_value.read.return_value = b'{"errCode":59002}'
            try:
                bot["send"]("【提醒】测试")
            except SystemExit as ex:
                assert "59002" in str(ex)
            else:
                raise AssertionError("Rejection went unreported")
    (state / "weekly.json").write_text('{"done":"2026-12-23"}')
    (conf / "feeds.tsv").write_text("custom https://example.org/feed")
    call()
    assert json.loads((state / "weekly.json").read_text())["done"] == "2026-12-23"
    assert (conf / "feeds.tsv").read_text().startswith("custom")
    (app / "brief.py").write_text("# rollback marker")
    (home / "fail").touch()
    call(fail=True)
    assert (app / "brief.py").read_text() == "# rollback marker"
    (home / "fail").unlink()
    (units / "unrelated.timer").write_text("keep")
    call("--uninstall")
    assert not app.exists() and (conf / "secret").exists()
    assert list(units.iterdir()) == [units / "unrelated.timer"]
    call("--uninstall")
    (units / "lanxin-weekly.timer").write_text("foreign")
    call(fail=True)
    assert (units / "lanxin-weekly.timer").read_text() == "foreign"
print("Isolated install, upgrade, rollback and uninstall passed")
