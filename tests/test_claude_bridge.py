"""The program that Claude Desktop starts, and its entry in the settings of Claude Desktop."""
from __future__ import annotations

import json
import subprocess
import sys
import threading
import time
import zipfile
from pathlib import Path

import pytest

from tools import claude_bridge as B
from tools import claude_desktop as T

ROOT = Path(__file__).resolve().parents[1]


class Talk:
    """A bridge without pipes and without an app."""

    def __init__(self, ask=None):
        self.said, self.asked = [], []
        self.bridge = B.Bridge(self.said.append, "9.9", ask or self._ask)

    def _ask(self, tool, arguments):
        self.asked.append((tool, arguments))
        return B.text_result("42")

    def __call__(self, method, number=1, **params):
        self.bridge.take({"jsonrpc": "2.0", "method": method, "params": params, **({} if number is None else {"id": number})})
        end = time.time() + 5
        while number is not None and not self.said and time.time() < end:
            time.sleep(0.005)
        return self.said.pop() if self.said else None


def test_the_rules_with_a_greeting():
    talk = Talk()
    hello = talk("initialize", protocolVersion="2025-06-18", capabilities={}, clientInfo={"name": "x", "version": "1"})["result"]
    assert hello["protocolVersion"] == "2025-06-18" and hello["serverInfo"]["version"] == "9.9" and "tools" in hello["capabilities"]
    assert talk("initialize", protocolVersion="1999-01-01")["result"]["protocolVersion"] == B.OLD_VERSIONS[0]
    assert talk("notifications/initialized", number=None) is None
    assert talk("ping")["result"] == {}
    listed = talk("tools/list")["result"]
    assert [tool["name"] for tool in listed["tools"]] == ["describe_data", "run_analysis", "get_result"] and "resultType" not in listed
    assert talk("tools/call", name="run_analysis", arguments={"code": "1", "purpose": "p"})["result"] == B.text_result("42")
    assert talk.asked == [("run_analysis", {"code": "1", "purpose": "p"})]


def test_the_rules_without_a_greeting():
    talk, meta = Talk(), {B.META_VERSION: B.NEW_VERSION}
    found = talk("server/discover", _meta=meta)["result"]
    assert found["supportedVersions"][0] == B.NEW_VERSION and found["resultType"] == "complete" and found["cacheScope"] == "private"
    listed = talk("tools/list", _meta=meta)["result"]
    assert listed["resultType"] == "complete" and "ttlMs" in listed and listed["_meta"][B.META_SERVER]["name"] == "isotopetrack"
    given = talk("tools/call", name="describe_data", _meta=meta)["result"]
    assert given["resultType"] == "complete" and given["content"][0]["text"] == "42"
    other = talk("tools/list", _meta={B.META_VERSION: "2030-01-01"})["error"]
    assert other["code"] == B.OTHER_VERSION and B.NEW_VERSION in other["data"]["supported"]


@pytest.mark.parametrize("method, params, code", [("resources/list", {}, B.NO_METHOD), ("tools/call", {"name": "delete"}, B.BAD_ARGUMENTS),
                                                  ("tools/call", {"name": "describe_data", "arguments": [1]}, B.BAD_ARGUMENTS)])
def test_what_it_does_not_know(method, params, code):
    assert Talk()(method, **params)["error"]["code"] == code


def test_a_message_that_is_no_request():
    talk = Talk()
    talk.bridge.take([1])
    assert talk.said.pop()["error"]["code"] == B.BAD_REQUEST
    talk.bridge.take({"jsonrpc": "2.0", "id": 4, "result": {}})
    assert not talk.said


def test_an_answer_that_nobody_wants_any_more():
    go = threading.Event()
    talk = Talk(lambda tool, arguments: go.wait(5) and B.text_result("late"))
    talk.bridge.take({"jsonrpc": "2.0", "id": 7, "method": "tools/call", "params": {"name": "describe_data"}})
    assert talk("ping", number=8)["id"] == 8
    talk("notifications/cancelled", number=None, requestId=7)
    go.set()
    time.sleep(0.1)
    assert not talk.said


@pytest.mark.parametrize("words", [None, "nothing", "{}", '{"port": 1, "token": "x"}'])
def test_without_the_app(tmp_path, words):
    where = tmp_path / "link.json"
    if words is not None:
        where.write_text(words)
    answer = B.ask_app("describe_data", {}, where)
    assert answer["isError"] and "open IsotopeTrack" in answer["content"][0]["text"]


def test_run_py_becomes_the_bridge(tmp_path):
    """It starts at once, without the app, and only answers on its output."""
    messages = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-11-25"}}, {"jsonrpc": "2.0", "id": 2, "method": "ping"}]
    done = subprocess.run([sys.executable, str(ROOT / "Run.py"), B.ARGUMENT], input="not json\n\n" + "\n".join(map(json.dumps, messages)) + "\n",
                          capture_output=True, text=True, timeout=30, cwd=tmp_path, env={"HOME": str(tmp_path), "PATH": ""})
    answers = [json.loads(line) for line in done.stdout.splitlines()]
    assert done.returncode == 0 and [answer["id"] for answer in answers] == [None, 1, 2]
    assert answers[0]["error"]["code"] == B.PARSE_ERROR and answers[1]["result"]["serverInfo"]["name"] == "isotopetrack"


def test_the_bridge_needs_only_the_standard_library():
    code = "import sys; before = set(sys.modules); import tools.claude_bridge; print([m for m in ('numpy', 'PySide6', 'pandas') if m in sys.modules])"
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT, timeout=30)
    assert done.stdout.strip() == "[]"


@pytest.fixture
def claude(tmp_path, monkeypatch):
    """The folder of a Claude Desktop with settings of its own."""
    folder = tmp_path / "Claude"
    folder.mkdir()
    monkeypatch.setattr(T, "folders", lambda: [folder] if folder.is_dir() else [])
    monkeypatch.setattr(T, "link_file", lambda: tmp_path / "link.json")
    monkeypatch.setattr(T, "seen_file", lambda: tmp_path / "seen.json")
    return folder


def test_set_up_touches_only_its_entry(claude):
    before = {"globalShortcut": "é", "mcpServers": {"Other": {"command": "x", "args": []}}}
    (claude / T.FILE).write_text(json.dumps(before), "utf-8")
    assert T.state() == T.MISSING
    assert T.set_up_by_file().worked and T.state() == T.READY
    now = json.loads((claude / T.FILE).read_text("utf-8"))
    assert now["globalShortcut"] == "é" and now["mcpServers"]["Other"] == before["mcpServers"]["Other"]
    assert now["mcpServers"][T.NAME] == T.entry() and now["mcpServers"][T.NAME]["args"][-1] == B.ARGUMENT
    assert json.loads((claude / T.COPY).read_text("utf-8")) == before
    assert T.take_out().worked and json.loads((claude / T.FILE).read_text("utf-8")) == before
    assert sorted(path.name for path in claude.iterdir()) == sorted([T.FILE, T.COPY])


def test_set_up_without_a_file(claude):
    assert T.state() == T.MISSING and T.set_up_by_file().worked and T.state() == T.READY


def test_another_isotopetrack(claude):
    (claude / T.FILE).write_text(json.dumps({"mcpServers": {T.NAME: {"command": "/old/IsotopeTrack", "args": [B.ARGUMENT]}}}))
    assert T.state() == T.OTHER
    assert T.set_up_by_file().worked and T.state() == T.READY


@pytest.mark.parametrize("words", ["{ not json", "[]", '{"mcpServers": []}'])
def test_a_file_that_cannot_be_read_is_not_changed(claude, words):
    (claude / T.FILE).write_text(words)
    assert T.state() == T.BROKEN and not T.set_up_by_file().worked
    assert (claude / T.FILE).read_text() == words and not (claude / T.COPY).exists()


def test_without_claude_desktop(claude):
    claude.rmdir()
    assert T.state() == T.NO_CLAUDE and "not found" in T.set_up_by_file().words


def test_the_extension(claude, monkeypatch, tmp_path):
    """Claude Desktop is asked to install it, and once it has started IsotopeTrack, it is known to be there."""
    opened = []
    monkeypatch.setattr(T, "_open_extension", lambda path: opened.append(path) or True)
    done = T.set_up()
    assert done.worked and done.words == T.INSTALL and not (claude / T.FILE).exists()
    with zipfile.ZipFile(opened[0]) as file:
        told = json.loads(file.read("manifest.json"))
        assert told["server"]["entry_point"] in file.namelist()
    given = told["server"]["mcp_config"]
    assert {"command": given["command"], "args": given["args"]} == T.entry() and [tool["name"] for tool in told["tools"]] == [tool["name"] for tool in B.TOOLS]
    assert T.state() == T.MISSING, "not before the user clicked Install"
    message = {"jsonrpc": "2.0", "id": 1, "method": "ping"}
    subprocess.run([given["command"], *given["args"]], input=json.dumps(message) + "\n", text=True, capture_output=True, timeout=30,
                   env={"HOME": str(tmp_path), "PATH": "", "XDG_DATA_HOME": str(tmp_path), "LOCALAPPDATA": str(tmp_path)}, check=True)
    [seen] = tmp_path.rglob("claude_seen.json")
    monkeypatch.setattr(T, "seen_file", lambda: seen)
    assert T.state() == T.INSTALLED
    seen.write_text(json.dumps({"program": "/old/IsotopeTrack", "script": "/old/IsotopeTrack"}))
    assert T.state() == T.MISSING, "another IsotopeTrack was started"
    seen.write_text("not json")
    assert T.state() == T.MISSING


def test_the_settings_file_is_used_when_the_extension_cannot_be_opened(claude, monkeypatch):
    monkeypatch.setattr(T, "_open_extension", lambda path: False)
    done = T.set_up()
    assert done.worked and "open it again" in done.words and T.state() == T.READY
    (claude / T.FILE).write_text(json.dumps({"mcpServers": {T.NAME: {"command": "/old/IsotopeTrack", "args": [B.ARGUMENT]}}}))
    monkeypatch.setattr(T, "_open_extension", lambda path: pytest.fail("it would be there twice"))
    assert T.set_up().worked and T.state() == T.READY


def test_it_is_off_and_careful_until_the_user_chooses():
    assert T.DEFAULTS == {T.ENABLED: False, T.PRIVATE: True, T.ASK: True, T.SHOWN: False}
