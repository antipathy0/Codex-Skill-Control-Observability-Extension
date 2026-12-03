"""Start a private Codex App Server and collect minimal skill invocation events."""

from contextlib import contextmanager
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import queue
import re
import shutil
import subprocess
import threading
import time
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

import yaml

from catalog import path_key, read_json, skill_metadata, tree_files, tree_hash


class Blocked(RuntimeError):
    """The requested run cannot satisfy its local preconditions."""


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        return None


def local_provider(url, model):
    parts = urlsplit(url)
    if (parts.scheme, parts.hostname, parts.path) != ("http", "127.0.0.1", "/v1") or (
        parts.username or parts.password or parts.query or parts.fragment or not parts.port
    ):
        raise Blocked("模型端点须为 http://127.0.0.1:<端口>/v1")
    if not model.strip():
        raise Blocked("请填写本地模型 ID。")
    try:
        with build_opener(ProxyHandler({}), NoRedirect()).open(url + "/models", timeout=3) as response:
            models = json.loads(response.read(1024 * 1024))["data"]
    except (OSError, URLError, ValueError, KeyError) as error:
        raise Blocked("没有连接到已就绪的本地模型端点。") from error
    if not any(isinstance(item, dict) and item.get("id") == model for item in models):
        raise Blocked("本地模型目录未返回所填模型 ID。")


@contextmanager
def provider_relay(destination):
    """Allow only non-redirecting inference requests to the vetted local service."""

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass

        def do_GET(self):
            self.relay(None, "/v1/models")

        def do_POST(self):
            try:
                amount = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                amount = 0
            if not 0 < amount <= 32 * 1024 * 1024:
                self.send_error(413)
                return
            self.relay(self.rfile.read(amount), "/v1/responses")

        def relay(self, data, route):
            if self.path != route:
                self.send_error(404)
                return
            opener = build_opener(ProxyHandler({}), NoRedirect())
            request = Request(destination + route.removeprefix("/v1"), data,
                              headers={"Content-Type":"application/json", "Accept":"text/event-stream, application/json"})
            try:
                with opener.open(request, timeout=180) as response:
                    self.send_response(response.status)
                    self.send_header("Content-Type", response.headers.get("Content-Type", "application/json"))
                    self.send_header("Connection", "close")
                    self.end_headers()
                    while chunk := response.read1(8192):
                        self.wfile.write(chunk)
                        self.wfile.flush()
            except HTTPError as error:
                error.close()
                self.send_error(502, f"Local provider returned HTTP {error.code}.")
            except (URLError, TimeoutError):
                self.send_error(502, "Local provider did not respond.")
            except (ConnectionError, OSError):
                pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}/v1"
        finally:
            server.shutdown()
            worker.join()


def toml(value):
    return json.dumps(value, ensure_ascii=False)


def config_text(url, model, telemetry, disabled, cwd):
    rules = ",".join("{path=" + toml(str(p)) + ",enabled=false}" for p in disabled)
    return f"""model = {toml(model)}
model_provider = "panel_local"
approval_policy = "never"
sandbox_mode = "read-only"
web_search = "disabled"

[model_providers.panel_local]
name = "Skill Control Panel local"
base_url = {toml(url)}
wire_api = "responses"
requires_openai_auth = false
supports_websockets = false
request_max_retries = 0
stream_max_retries = 0

[analytics]
enabled = false

[features]
apps = false
plugins = false
remote_plugin = false
hooks = false
memories = false
shell_snapshot = false
skill_mcp_dependency_install = false

[projects.{toml(str(cwd))}]
trust_level = "untrusted"

[skills]
config = [{rules}]
include_instructions = true
max_context_tokens = 10000

[skills.bundled]
enabled = false

[otel]
log_user_prompt = false
log_agent_responses = false
exporter = {{otlp-http={{endpoint={toml(telemetry)},protocol="json"}}}}
"""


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

    def turn(self, model, prompt, refs, emit, cancelled):
        response = self.rpc("thread/start", {
            "cwd": str(self.cwd), "ephemeral": True, "model": model, "modelProvider": "panel_local",
            "approvalPolicy": "never", "sandbox": "read-only",
        }, cancelled)
        thread = response["thread"]["id"]
        parameters = {"threadId": thread, "input": [
            {"type": "text", "text": prompt}, *refs,
        ]}
        turn = self.rpc("turn/start", parameters, cancelled)["turn"]
        turn_id = turn["id"]
        emit("ids", {"thread": thread, "turn": turn_id})
        deadline = time.monotonic() + 3600
        try:
            while True:
                notice = self.receive(deadline, cancelled)
                params = notice.get("params") or {}
                if notice.get("method") == "item/agentMessage/delta" and params.get("turnId") == turn_id:
                    emit("delta", params.get("delta", ""))
                if notice.get("method") == "turn/completed" and params.get("turn", {}).get("id") == turn_id:
                    status = params["turn"]["status"]
                    if status != "completed":
                        detail = (params["turn"].get("error") or {}).get("message", status)
                        raise Blocked(f"Codex 任务结束：{detail}")
                    return thread, turn_id
        except Blocked:
            if cancelled.is_set():
                try:
                    self.send({"jsonrpc": "2.0", "id": self.next_id + 1, "method": "turn/interrupt",
                               "params": {"threadId": thread, "turnId": turn_id}})
                except OSError:
                    pass
            raise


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
                yield {**{key: str(attrs[key])[:256] for key in fields},
                       "time": str(record.get("timeUnixNano", ""))[:32]}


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


@dataclass
class Staged:
    skill: object
    file: Path
    policy: str
    selected: bool


def stage(skill, root, policy, selected, expected=""):
    if not skill.available or not skill.path.is_file():
        raise Blocked(f"{skill.name}：当前入口不可用。")
    if skill.dependency_tools or skill.bundle_tools:
        raise Blocked(f"{skill.name}：需要其原插件的 MCP 或工具环境。当前本地运行器未连接这些工具。")
    source = skill.path.parent
    for relative in skill.relative:
        candidate = (source / relative).resolve()
        if not candidate.is_relative_to(source.resolve()) or not candidate.exists():
            raise Blocked(f"{skill.name}：依赖未包含在当前技能目录中（{relative}）。")
    fingerprint = tree_hash(source)
    if expected and fingerprint != expected:
        raise Blocked(f"{skill.name}：源内容已变化，请刷新后重新选择。")
    location = root / f"{len(list(root.iterdir())):03d}-{source.name}"
    location.mkdir()
    for item in tree_files(source):
        target = location / item.relative_to(source)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
    if fingerprint != tree_hash(location):
        raise Blocked(f"{skill.name}：复制时源文件发生变化。")
    if skill.package_root:
        for notice in skill.package_root.iterdir():
            if notice.is_file() and notice.name.upper().startswith(("LICENSE", "NOTICE", "COPYING")):
                if not (location / notice.name).exists():
                    shutil.copy2(notice, location / notice.name)
    path = location / "SKILL.md"
    _, _, manual, front_manual, _ = skill_metadata(path)
    if manual != (policy == "manual") or (policy == "auto" and front_manual):
        yaml_file = location / "agents" / "openai.yaml"
        yaml_file.parent.mkdir(exist_ok=True)
        data = yaml.safe_load(yaml_file.read_text(encoding="utf-8-sig")) if yaml_file.exists() else {}
        data = data or {}
        data.setdefault("policy", {})["allow_implicit_invocation"] = policy == "auto"
        yaml_file.write_text(yaml.safe_dump(data, allow_unicode=True, sort_keys=False), encoding="utf-8")
        json_file = location / "SKILL.json"
        if json_file.exists():
            other = read_json(json_file, {})
            other.setdefault("policy", {})["allow_implicit_invocation"] = policy == "auto"
            other["policy"].pop("allowImplicitInvocation", None)
            json_file.write_text(json.dumps(other, ensure_ascii=False, indent=2), encoding="utf-8")
        if policy == "auto" and front_manual:
            original = path.read_text(encoding="utf-8-sig")
            path.write_text(re.sub(r"(?m)^(disable-model-invocation:\s*)true\s*$", r"\g<1>false",
                                   original, count=1), encoding="utf-8")
    return Staged(skill, path, policy, selected)


def verify_catalog(actual, planned):
    expected = {path_key(row.file): row for row in planned}
    effective = {path_key(row["path"]): row for row in actual["skills"] if row["enabled"]}
    if effective.keys() != expected.keys():
        extra = [item["name"] for key, item in effective.items() if key not in expected]
        absent = [item.skill.name for key, item in expected.items() if key not in effective]
        raise Blocked(f"运行器目录和计划不一致。额外：{', '.join(extra[:5]) or '无'}。"
                      f"缺少：{', '.join(absent[:5]) or '无'}。")
    refs = []
    for key, item in expected.items():
        if item.selected:
            refs.append({"type": "skill", "name": effective[key]["name"], "path": effective[key]["path"]})
    return refs


def run_staged(home, cwd, model, url, planned, prompt, emit, cancelled, isolated=False, probe=None):
    with collector() as (logs, events), provider_relay(url) as local_url:
        config_path = home / "config.toml"
        config_path.write_text(config_text(local_url, model, logs, [], cwd), encoding="utf-8")
        with AppServer(home, cwd) as discovery:
            discovered = discovery.skills()
        keep = {path_key(entry.file) for entry in planned}
        outside = [row["path"] for row in discovered["skills"] if row["enabled"] and
                   path_key(row["path"]) not in keep]
        if isolated and outside:
            raise Blocked("容器发现白名单之外的技能。")
        config_path.write_text(config_text(local_url, model, logs, outside, cwd), encoding="utf-8")
        ids = {}

        def observe(event, data):
            if event == "ids":
                ids.update(data)
            emit(event, data)

        def flush():
            seen = set()
            while not events.empty():
                row = events.get()
                if row["conversation.id"] == ids.get("thread") and row["turn.id"] == ids.get("turn"):
                    key = (row["skill.name"], row["skill.invocation_type"])
                    if key not in seen:
                        emit("audit", row)
                        seen.add(key)

        with AppServer(home, cwd) as client:
            actual = client.skills()
            if actual.get("errors"):
                raise Blocked("Codex 报告技能解析错误。请检查所选项目和可用技能。")
            refs = verify_catalog(actual, planned)
            if probe is not None:
                probe(client)
            emit("status", f"Codex 已确认 {len(planned)} 个可用技能入口，开始任务。")
            try:
                client.turn(model, prompt, refs, observe, cancelled)
            finally:
                if ids:
                    cancelled.wait(5.5)
                    flush()
