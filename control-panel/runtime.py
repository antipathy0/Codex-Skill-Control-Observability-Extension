"""Start a private Codex App Server and collect minimal skill invocation events."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import shutil
import subprocess
import threading
import time


class Blocked(RuntimeError):
    """The requested run cannot satisfy its local preconditions."""


def environment(home):
    keep = {"path", "pathext", "systemroot", "systemdrive", "windir", "comspec", "userprofile", "home",
            "homedrive", "homepath", "lang", "lc_all", "username", "computername"}
    result = {k: v for k, v in os.environ.items() if k.casefold() in keep}
    result.update(CODEX_HOME=str(home), NO_PROXY="127.0.0.1,localhost", TEMP=str(home / "tmp"),
                  TMP=str(home / "tmp"), TMPDIR=str(home / "tmp"))
    return result


def cancel_windows_read(thread):
    import ctypes
    from ctypes import wintypes

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenThread.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenThread.restype = wintypes.HANDLE
    kernel.CancelSynchronousIo.argtypes = [wintypes.HANDLE]
    kernel.CancelSynchronousIo.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    # CancelSynchronousIo requires this access right on our own reader thread.
    thread_terminate = 0x0001
    handle = kernel.OpenThread(thread_terminate, False, thread.native_id)
    if handle:
        try:
            kernel.CancelSynchronousIo(handle)
        finally:
            kernel.CloseHandle(handle)


class AppServer:
    def __init__(self, home, cwd, *, native=False, overrides=(), process_env=None, executable=None):
        if executable is None:
            executable = shutil.which("codex")
            if not executable:
                raise Blocked("未找到本机 codex 可执行文件。")
        elif not Path(executable).is_file():
            raise Blocked("Codex 桌面安装包内缺少 codex.exe。")
        self.home, self.cwd = home, cwd
        self.native, self.overrides = native, overrides
        self.process_env = process_env
        self.executable = executable
        self.messages = queue.Queue()
        self.next_id = 0

    def __enter__(self):
        if not self.native:
            (self.home / "tmp").mkdir(exist_ok=True)
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        command = [self.executable, "app-server", "--listen", "stdio://"]
        for value in self.overrides:
            command.extend(("-c", value))
        self.process = subprocess.Popen(
            command, cwd=self.cwd if self.native else self.home,
            env=self.process_env if self.native else environment(self.home),
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            encoding="utf-8", text=True, creationflags=flags,
        )
        self.reader_stop = threading.Event()
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()
        try:
            self.rpc("initialize", {"clientInfo": {"name": "personal-skill-control-panel", "version": "1.0.0"},
                                    "capabilities": {"experimentalApi": True}})
            self.send({"jsonrpc": "2.0", "method": "initialized"})
        except BaseException:
            self.__exit__()
            raise
        return self

    def __exit__(self, *_):
        try:
            self.process.stdin.close()
        except BrokenPipeError:
            pass
        if self.process.poll() is None:
            try:
                self.process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait(timeout=4)
        self.reader_stop.set()
        self.reader.join(timeout=0.2)
        if self.reader.is_alive() and os.name == "nt":
            # A descendant may still hold the write end after the server exits.
            cancel_windows_read(self.reader)
            self.reader.join(timeout=0.5)

    def read(self):
        try:
            with self.process.stdout as output:
                for line in output:
                    if self.reader_stop.is_set():
                        break
                    try:
                        self.messages.put(json.loads(line))
                    except ValueError:
                        continue
        except OSError:
            # An interrupted or closed pipe is reported as an ended server.
            pass
        finally:
            self.messages.put(None)

    def send(self, value):
        self.process.stdin.write(json.dumps(value, ensure_ascii=False) + "\n")
        self.process.stdin.flush()

    def receive(self, deadline, cancelled=None):
        while time.monotonic() < deadline:
            if cancelled and cancelled.is_set():
                raise Blocked("任务已取消。")
            try:
                message = self.messages.get(timeout=0.2)
            except queue.Empty:
                continue
            if message is None:
                raise Blocked("Codex App Server 已退出。")
            if "method" in message and "id" in message:
                self.send({"jsonrpc":"2.0", "id":message["id"],
                           "error":{"code":-32000, "message":"Panel disallows runtime escalation and external tools."}})
                continue
            return message
        raise Blocked("等待 Codex 响应超时。")

    def rpc(self, method, params, cancelled=None):
        self.next_id += 1
        self.send({"jsonrpc": "2.0", "id": self.next_id, "method": method, "params": params})
        deadline = time.monotonic() + 25
        while True:
            response = self.receive(deadline, cancelled)
            if response.get("id") == self.next_id:
                if "error" in response:
                    raise Blocked(f"{method}：{response['error'].get('message', '调用失败')}")
                return response["result"]

    def skills(self):
        response = self.rpc("skills/list", {"cwds": [str(self.cwd)], "forceReload": True})
        return response["data"][0]


def invocation_time(record):
    # A zero OTLP timestamp means the event has no usable clock.
    for field in ("timeUnixNano", "observedTimeUnixNano"):
        value = record.get(field)
        if isinstance(value, (str, int)) and not isinstance(value, bool):
            raw = str(value)
            if raw.isascii() and raw.isdecimal() and len(raw) <= 20 and 0 < int(raw) < 2**64:
                return {"time": raw, "timeSource": field}
    return {"time": str(time.time_ns()), "timeSource": "received"}


def otel_records(payload):
    for resource in payload.get("resourceLogs", []):
        for scope in resource.get("scopeLogs", []):
            for record in scope.get("logRecords", []):
                attrs = {item.get("key"): item.get("value", {}).get("stringValue") for item in
                         record.get("attributes", [])}
                name = record.get("eventName") or attrs.get("event.name") or record.get("body", {}).get("stringValue")
                fields = ("skill.name", "skill.invocation_type", "conversation.id", "turn.id")
                if name != "codex.skill_invocation" or not all(attrs.get(k) for k in fields):
                    continue
                if attrs["skill.invocation_type"] not in ("explicit", "implicit"):
                    continue
                event = {**{key: str(attrs[key])[:256] for key in fields},
                         **invocation_time(record)}
                if attrs.get("skill.plugin_id"):
                    event["skill.plugin_id"] = str(attrs["skill.plugin_id"])[:256]
                yield event


@contextmanager
def collector(*, endpoint_path="/v1/logs"):
    events = queue.Queue()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_POST(self):
            try:
                length = int(self.headers.get("Content-Length", "0"))
                if self.path != endpoint_path or not 0 < length <= 4 * 1024 * 1024:
                    self.send_error(400)
                    return
                for row in otel_records(json.loads(self.rfile.read(length))):
                    events.put(row)
            except (ValueError, TypeError, AttributeError):
                self.send_error(400)
                return
            data = b"{}"
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            yield f"http://127.0.0.1:{server.server_port}{endpoint_path}", events
        finally:
            server.shutdown()
