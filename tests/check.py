import runpy
import tempfile
from datetime import datetime
from pathlib import Path
from subprocess import TimeoutExpired
from unittest.mock import Mock, patch

app = runpy.run_path(str(Path(__file__).resolve().parents[1] / "src/brief.py"))
g = app["main"].__globals__
now = datetime(2026, 12, 23, 9, 0, tzinfo=g["TZ"])
row = dict(
    topic="大模型",
    title="发布大模型",
    url="https://example.org/model",
    score=2,
    date="12/23",
    source="测试",
)
assert g["select"]([row, row], set()) == [row]
assert g["select"]([row], {row["url"]}) == []
other = dict(row, title="其他标题")
assert g["select"]([other], {row["url"]}) == []
answer = dict(
    items=[dict(id=1, summary="桌面更新支持语音输入。")],
    focus=1,
    idea="对比两种输入方式的延迟。",
)
analysis = g["validate"](answer, 1)
for bad in [
    dict(answer, focus=2),
    dict(answer, items=[]),
    dict(answer, idea="点击 https://example.org"),
    dict(answer, idea="通知@所有人"),
    dict(answer, items=answer["items"] * 2),
]:
    try:
        g["validate"](bad, 1)
    except ValueError:
        pass
    else:
        raise AssertionError
sample = [
    dict(row, title="测试" + str(i), url="https://example.org/" + str(i))
    for i in range(1, 6)
]
text, used = g["render"](
    sample, now, 15, ({i: "摘要" + str(i) for i in range(1, 6)}, 4, "关注响应速度。")
)
assert (
    used[0] == sample[3]
    and "摘要4" in text
    and "关注响应速度。" in text
    and len(text.encode()) <= 1800
)
g["summarize"] = Mock(return_value=analysis)
with tempfile.TemporaryDirectory() as tmp:
    g["STATE"] = g["CONFIG"] = Path(tmp)
    (Path(tmp) / "feeds.tsv").write_text("test https://example.org/rss")
    g["datetime"] = Mock(now=Mock(return_value=now))
    g["fetch"] = Mock(return_value=[row])
    fake = Mock()
    with patch.object(runpy, "run_path", return_value={"send": fake}):
        g["main"]("collect")
        fake.assert_not_called()
        assert g["load"]("draft.json", {})["edition"] == "codex"
        g["summarize"].side_effect = TimeoutExpired("codex", 100)
        fallback = g["collect"](now, set())
        assert fallback["edition"] == "titles" and row["url"] in fallback["message"]
        g["summarize"].side_effect = None
        g["main"]("publish")
        g["main"]("publish")
        fake.assert_called_once()
        assert (
            "【提醒】" in fake.call_args.args[0]
            and answer["idea"] in fake.call_args.args[0]
            and row["url"] in fake.call_args.args[0]
        )
        g["datetime"].now.return_value = now.replace(day=24)
        g["fetch"].return_value = None
        try:
            g["main"]("publish")
        except RuntimeError as err:
            assert "No usable" in str(err)
        else:
            raise AssertionError
        fake.assert_called_once()
        g["fetch"].return_value = [row]
        g["main"]("publish")
        assert fake.call_count == 2 and row["url"] not in fake.call_args.args[0]
        g["datetime"].now.return_value = now.replace(day=25)
        fake.side_effect = SystemExit("test rejection")
        try:
            g["main"]("publish")
        except SystemExit:
            assert "2026-12-25" not in g["load"]("history.json", {})
        else:
            raise AssertionError
print("Offline checks passed")
