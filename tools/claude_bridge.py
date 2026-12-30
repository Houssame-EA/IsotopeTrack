"""The small program that Claude Desktop starts to reach IsotopeTrack.

Claude Desktop talks to a *local MCP server*: a program that it starts itself, and that reads one JSON message on each
line of its input and answers on its output. This module is that program. It holds no data and runs no analysis: it
hands each question over to the IsotopeTrack that is open, through a connection that only exists on this computer (see
:mod:`results.ai.claude_link`), and gives back what comes.

It understands the present rules of MCP (2026-07-28, without a greeting) and the older ones (with ``initialize``).
Only the standard library is used, so that it starts at once, and nothing may be printed: the output belongs to
Claude Desktop.
"""

from __future__ import annotations

import json
import os
import socket
import sys
import threading
from pathlib import Path

ARGUMENT = "--claude-bridge"
"""What ``Run.py`` is started with to become this program."""

NEW_VERSION = "2026-07-28"
"""The rules without a greeting."""

OLD_VERSIONS = ("2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05")
"""The rules with a greeting, the newest first."""

LONGEST_WAIT = 90.0
"""Seconds to wait for IsotopeTrack. It answers earlier, also when the user has not clicked yet."""

META_VERSION = "io.modelcontextprotocol/protocolVersion"
META_SERVER = "io.modelcontextprotocol/serverInfo"

PARSE_ERROR, BAD_REQUEST, NO_METHOD, BAD_ARGUMENTS, OTHER_VERSION = -32700, -32600, -32601, -32602, -32022

NOT_OPEN = ("IsotopeTrack cannot be reached. Ask the user to open IsotopeTrack, and to turn on "
            "Settings > Claude Desktop > \"Let Claude Desktop use the open data\".")

INSTRUCTIONS = (
    "IsotopeTrack holds single-particle ICP-ToF-MS data that the user has open. Call describe_data first: it says "
    "which samples and isotopes there are and what code can use. Then answer questions with run_analysis, which runs "
    "Python on all particles on the user's computer and gives back text, tables and figures. State only numbers that "
    "came out of an analysis. The user sees every step in IsotopeTrack, and may have to click Run there.")

TOOLS = [
    {"name": "describe_data",
     "title": "Look at the open data",
     "description": "Describe the particle data that is open in IsotopeTrack: samples, isotopes, detection limits, data quality, "
                    "and the table, functions and figure helpers that run_analysis can use. Call it first, and again when the user "
                    "opened other data.",
     "inputSchema": {"type": "object", "properties": {}, "additionalProperties": False},
     "annotations": {"title": "Look at the open data", "readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}},
    {"name": "run_analysis",
     "title": "Run an analysis",
     "description": "Run Python on the open particle data and get back what it printed, its tables and its figures. The code sees `df` "
                    "(one row for each particle), numpy, pandas, scipy.stats, matplotlib and the functions that describe_data lists; it "
                    "has no files, no network and no imports. The user may have to allow it in IsotopeTrack: the answer then says how to "
                    "go on.",
     "inputSchema": {"type": "object", "properties": {
         "code": {"type": "string", "description": "The Python code."},
         "purpose": {"type": "string", "description": "What it finds out, in a few plain words for the user, such as: compare the Ti "
                                                      "mass of the samples."}},
         "required": ["code", "purpose"], "additionalProperties": False},
     "annotations": {"title": "Run an analysis", "readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}},
    {"name": "get_result",
     "title": "Get a result",
     "description": "Get the result of a run_analysis that was not ready, by the ticket that it gave.",
     "inputSchema": {"type": "object", "properties": {"ticket": {"type": "integer", "description": "The number that run_analysis gave."}},
                     "required": ["ticket"], "additionalProperties": False},
     "annotations": {"title": "Get a result", "readOnlyHint": True, "destructiveHint": False, "openWorldHint": False}},
]
"""What Claude can ask for."""


def link_file() -> Path:
    """Where the open IsotopeTrack writes how it can be reached. Only the user can read the file."""
    if sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    elif sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home())
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    return base / "IsotopeTrack" / "claude_link.json"


def seen_file() -> Path:
    """Where this program notes that Claude Desktop started it, so that IsotopeTrack knows that it is set up."""
    return link_file().with_name("claude_seen.json")


def note_start():
    """Write down which IsotopeTrack Claude Desktop starts."""
    path = seen_file()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"program": sys.executable, "script": os.path.abspath(sys.argv[0])}), encoding="utf-8")
    except OSError:
        pass


def text_result(text, failed=False) -> dict:
    """An answer of a tool that is only text."""
    return {"content": [{"type": "text", "text": text}], "isError": failed}


def ask_app(tool, arguments, where=None) -> dict:
    """Hand a question to the open IsotopeTrack.

    Args:
        tool (str): One of :data:`TOOLS`.
        arguments (dict): What Claude gave with it.
        where (Path): The file of :func:`link_file`.

    Returns:
        dict: The answer of the tool; it says what the user can do when IsotopeTrack cannot be reached.
    """
    try:
        link = json.loads((where or link_file()).read_text("utf-8"))
        with socket.create_connection(("127.0.0.1", int(link["port"])), timeout=5) as connection:
            connection.settimeout(LONGEST_WAIT)
            question = {"token": link["token"], "tool": tool, "arguments": arguments}
            connection.sendall(json.dumps(question).encode("utf-8") + b"\n")
            with connection.makefile("rb") as answer:
                line = answer.readline()
        given = json.loads(line)
        if isinstance(given, dict) and isinstance(given.get("content"), list):
            return {"content": given["content"], "isError": bool(given.get("isError"))}
    except TimeoutError:
        return text_result("IsotopeTrack is busy and did not answer in time. Try again.", failed=True)
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return text_result(NOT_OPEN, failed=True)


class Bridge:
    """Answers the messages of Claude Desktop.

    Args:
        send (Callable[[dict], None]): Takes a message for Claude Desktop.
        version (str): Of IsotopeTrack.
        ask (Callable[[str, dict], dict]): Asks the app, see :func:`ask_app`.
    """

    def __init__(self, send, version="", ask=ask_app):
        self._send, self._ask = send, ask
        self._info = {"name": "isotopetrack", "title": "IsotopeTrack", "version": version or "0"}
        self._stopped = set()

    def take(self, message):
        """Answer one message. A question to the app is answered later, from a thread of its own.

        Args:
            message (dict): As it came.
        """
        if not isinstance(message, dict) or not isinstance(message.get("method"), str):
            if isinstance(message, dict) and ("result" in message or "error" in message):
                return
            self._fail(None, BAD_REQUEST, "Not a request")
            return
        number, method, given = message.get("id"), message["method"], message.get("params")
        given = given if isinstance(given, dict) else {}
        if number is None:
            if method == "notifications/cancelled":
                self._stopped.add(given.get("requestId"))
            return
        meta = given.get("_meta")
        asked = meta.get(META_VERSION) if isinstance(meta, dict) else None
        if asked is not None and asked != NEW_VERSION and asked not in OLD_VERSIONS:
            self._fail(number, OTHER_VERSION, "Unsupported protocol version", {"supported": [NEW_VERSION, *OLD_VERSIONS], "requested": asked})
            return
        new = asked == NEW_VERSION or method == "server/discover"
        if method == "initialize":
            wanted = given.get("protocolVersion")
            self._answer(number, {"protocolVersion": wanted if wanted in OLD_VERSIONS else OLD_VERSIONS[0], "capabilities": {"tools": {}},
                                  "serverInfo": self._info, "instructions": INSTRUCTIONS}, new=False)
        elif method == "server/discover":
            self._answer(number, {"supportedVersions": [NEW_VERSION, *OLD_VERSIONS], "capabilities": {"tools": {}}, "instructions": INSTRUCTIONS,
                                  "ttlMs": 0, "cacheScope": "private"}, new)
        elif method == "ping":
            self._answer(number, {}, new)
        elif method == "tools/list":
            self._answer(number, {"tools": TOOLS, **({"ttlMs": 0, "cacheScope": "private"} if new else {})}, new)
        elif method == "tools/call":
            self._call(number, given, new)
        else:
            self._fail(number, NO_METHOD, f"Method not found: {method}")

    def _call(self, number, given, new):
        """Ask the app in a thread, so that other messages are still read."""
        tool, arguments = given.get("name"), given.get("arguments") or {}
        if tool not in {one["name"] for one in TOOLS} or not isinstance(arguments, dict):
            self._fail(number, BAD_ARGUMENTS, f"Unknown tool: {tool}")
            return

        def work():
            answer = self._ask(tool, arguments)
            if number in self._stopped:
                self._stopped.discard(number)
                return
            self._answer(number, answer, new)
        threading.Thread(target=work, daemon=True).start()

    def _answer(self, number, result, new):
        if new:
            result = {"resultType": "complete", **result, "_meta": {META_SERVER: self._info}}
        self._send({"jsonrpc": "2.0", "id": number, "result": result})

    def _fail(self, number, code, text, data=None):
        error = {"code": code, "message": text, **({"data": data} if data else {})}
        self._send({"jsonrpc": "2.0", "id": number, "error": error})


def _pipes():
    """The input and output as bytes, also in a Windows app without a console, where Python does not open them."""
    if sys.stdin is not None and sys.stdout is not None:
        return sys.stdin.buffer, sys.stdout.buffer
    import ctypes
    import msvcrt
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetStdHandle.restype = ctypes.c_void_p
    read, write = (msvcrt.open_osfhandle(kernel.GetStdHandle(which), flags) for which, flags in ((-10, os.O_RDONLY), (-11, 0)))
    return os.fdopen(read, "rb"), os.fdopen(write, "wb")


def main():
    """Read messages until Claude Desktop closes the input."""
    source, target = _pipes()
    turn = threading.Lock()

    def send(message):
        with turn:
            target.write(json.dumps(message).encode("utf-8") + b"\n")
            target.flush()
    try:
        from utils.app_version import __version__ as version
    except ImportError:
        version = ""
    bridge, heard = Bridge(send, version), False
    for line in iter(source.readline, b""):
        if not line.strip():
            continue
        try:
            message = json.loads(line)
        except ValueError:
            send({"jsonrpc": "2.0", "id": None, "error": {"code": PARSE_ERROR, "message": "Not JSON"}})
            continue
        if not heard:
            heard = True
            note_start()
        for one in message if isinstance(message, list) else [message]:
            bridge.take(one)


if __name__ == "__main__":
    main()
