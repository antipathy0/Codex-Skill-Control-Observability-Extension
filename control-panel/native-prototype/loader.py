"""Launch a disposable Codex desktop instance over a private Windows DevTools pipe."""

from contextlib import ExitStack, contextmanager
import argparse
from base64 import b64decode
from hashlib import sha256
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
from secrets import token_hex
from socket import create_connection
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
import tomllib
from urllib.parse import urlsplit

import mount_state


ROOT = Path(__file__).resolve().parent
CAPABILITIES = ("mount", "session", "draft", "audit")
SCHEMA_TYPES = {
    "v1": ("Initialize",),
    "v2": ("ThreadList", "ThreadRead", "ThreadTurnsList", "SkillsList"),
}
MAIN_WINDOW = "app://-/index.html"
WORLD = "personal-skills-native-prototype"
THREAD = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


class ProbeError(RuntimeError):
    pass


def desktop_package(expected=None):
    powershell = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        result = subprocess.run(
            [str(powershell), "-NoProfile", "-NonInteractive", "-File", str(ROOT / "Get-HostPackage.ps1")],
            check=True, capture_output=True, encoding="utf-8", errors="replace", timeout=25,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        package = json.loads(result.stdout)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise ProbeError("无法核对 Windows 注册的 Codex 包及签名。") from exc
    if expected is not None and package["fullName"] != expected:
        raise ProbeError("Codex 安装包已变化，请重新启动加载器。")
    exe = Path(package["path"])
    if not exe.is_absolute() or not exe.is_file():
        raise ProbeError("找不到注册的 Codex 可执行文件。")
    return package


def manifest_builds():
    try:
        registry = json.loads((ROOT / "compatibility.json").read_text(encoding="utf-8"))
        if registry["schema"] != 1 or not isinstance(registry["builds"], dict):
            raise ValueError
        return registry["builds"]
    except (ValueError, OSError, KeyError, TypeError) as exc:
        raise ProbeError("原生构建兼容性记录无效。") from exc


def verified_capabilities(build):
    features = manifest_builds().get(build)
    if not isinstance(features, dict) or any(type(features.get(name)) is not bool for name in CAPABILITIES):
        raise ProbeError("此构建的原生工具栏待验收。")
    if not features["mount"]:
        raise ProbeError("此构建的原生工具栏已停用。")
    if (features["draft"] or features["audit"]) and not features["session"]:
        raise ProbeError("原生草稿和审计能力都要求已验收的会话桥。")
    verified = {name: features[name] for name in CAPABILITIES}
    if "nameDraft" in features:
        if type(features["nameDraft"]) is not bool or features["nameDraft"] and not features["draft"]:
            raise ProbeError("按名称填入需要已验收的草稿能力。")
        verified["nameDraft"] = features["nameDraft"]
    if "pickerDraft" in features:
        if type(features["pickerDraft"]) is not bool or features["pickerDraft"] and not verified.get("nameDraft"):
            raise ProbeError("原生选择器需要已验收的文本草稿能力。")
        verified["pickerDraft"] = features["pickerDraft"]
    return verified


def mount_binding(package, toolbar):
    base = Path(__file__).resolve().parent
    sources = [base / name for name in ("loader.py", "mount_state.py", "acceptance.py")]
    sources.extend(base.parent / name for name in
                   ("native_panel.py", "runtime.py", "catalog.py", "client_view.py", "controller.py", "native.py",
                    "usage_report.py"))
    return mount_state.identity(package, b"\0".join(path.read_bytes() for path in sources), toolbar)


UI_SECTIONS = ("theme", "filters", "statistics", "hints", "render")


def toolbar_core(source):
    """Exclude marked presentation blocks only. Unknown layouts require an exact match."""
    markers = re.findall(r"(?m)^  // ui:(start|end) (\w+)$", source)
    if markers != [(edge, name) for name in UI_SECTIONS for edge in ("start", "end")]:
        return None
    return re.sub(r"(?ms)^  // ui:start (\w+)$.*?^  // ui:end \1$", r"// ui:\1", source)


def ui_binding(binding, toolbar):
    try:
        core = toolbar_core(toolbar.decode("utf-8").replace("\r\n", "\n"))
    except UnicodeError:
        return None
    if core is None:
        return None
    return {"loaderSha256": binding["loaderSha256"], "coreSha256": sha256(core.encode()).hexdigest()}


def state_root():
    # Installation upgrades replace runtime files only. Source checkouts retain their own state.
    if (ROOT.parent.parent / "runtime").is_dir():
        return Path.home() / ".personal-skills" / "SkillBar"
    return ROOT.parent / "data"


def mount_receipt_root():
    return state_root() / "native-mount"


def mount_status(package, toolbar, *, simulation_root=None):
    build = package["build"]
    if simulation_root is None and build in manifest_builds():
        try:
            features = verified_capabilities(build)
        except ProbeError as exc:
            return {"build": build, "nativeEligible": False, "shouldProbe": False, "reason": str(exc)}
        return {"build": build, "nativeEligible": True, "shouldProbe": False, "capabilities": features}

    root = simulation_root or mount_receipt_root()
    binding = mount_binding(package, toolbar)
    attempt = mount_state.local_attempt(root, binding, ui_binding=ui_binding(binding, toolbar))
    profile = mount_state.local_root()
    sending_allowed = mount_state.test_message_allowed(profile)
    if attempt and attempt.get("registered") is True and mount_state.mount_passed(attempt.get("evidence")):
        evidence = attempt["evidence"]
        return {"build": build, "nativeEligible": True, "shouldProbe": False,
                "automatic": True, "uiOnlyChange": attempt["identity"] != binding,
                "capabilities": mount_state.acceptance_capabilities(evidence),
                "testMessageAuthorized": sending_allowed, "acceptance": evidence.get("acceptance")}
    prepared = (mount_state.ready(root) and mount_state.directory_is_local(profile.parent)
                and mount_state.directory_is_local(profile))
    evidence = attempt.get("evidence") if attempt else None
    return {"build": build, "nativeEligible": False, "basicEligible": True,
            "capabilities": mount_state.MOUNT_ONLY.copy(), "shouldProbe": prepared and attempt is None,
            "profilePrepared": prepared, "lastAttempt": evidence.get("state") if isinstance(evidence, dict) else None,
            "reason": "基础模式，完整功能待诊断。"}


def protocol_fingerprints(folder):
    fingerprints = {}
    for protocol, methods in SCHEMA_TYPES.items():
        for method in methods:
            for kind in ("Params", "Response"):
                path = folder / protocol / f"{method}{kind}.json"
                name = f"{protocol}/{path.name}"
                if not path.is_file():
                    fingerprints[name] = None
                    continue
                schema = json.loads(path.read_text(encoding="utf-8"))
                encoded = json.dumps(schema, ensure_ascii=False, sort_keys=True).encode("utf-8")
                fingerprints[name] = sha256(encoded).hexdigest()
    return fingerprints


def compatibility_diagnostics(package, directory, baseline):
    build = package["build"]
    result = {"build": build, "state": "diagnostic", "signatureVerified": True,
              "nativeEligible": False}
    result.update(mount_status(package, (ROOT / "toolbar.js").read_bytes()))
    cli = Path(package["path"]).parent / "resources" / "codex.exe"
    environment = test_profile_env(directory)

    def call_cli(*arguments):
        return subprocess.run([str(cli), *arguments], env=environment, cwd=directory,
                              capture_output=True, encoding="utf-8", errors="replace",
                              check=True, timeout=25, creationflags=subprocess.CREATE_NO_WINDOW).stdout

    try:
        result["cli"] = call_cli("--version").strip()
        schema = directory / "schema"
        call_cli("app-server", "generate-json-schema", "--experimental", "--out", str(schema))
        result["protocol"] = protocol_fingerprints(schema)
        if baseline is not None:
            if not baseline.is_dir():
                raise ProbeError("指定的协议基线目录不存在。")
            previous = protocol_fingerprints(baseline)
            result["protocolChanged"] = [name for name, digest in result["protocol"].items()
                                         if previous[name] != digest]
    except (ValueError, OSError, subprocess.SubprocessError, ProbeError) as exc:
        result["schemaError"] = ("随包 CLI 或协议导出失败。"
                                 if isinstance(exc, subprocess.SubprocessError) else str(exc))
    return result


def test_profile_env(directory):
    for name in ("profile", "codex-home", "temp"):
        (directory / name).mkdir()
    return test_profile_process_env(directory)


def test_profile_process_env(directory):
    # Do not inherit an agent session, service endpoint, or API key.
    names = {"appdata", "localappdata", "systemroot", "windir", "comspec", "path", "pathext",
             "userprofile", "username", "userdomain", "homedrive", "homepath", "programfiles",
             "programfiles(x86)", "programw6432", "programdata", "allusersprofile", "public",
             "number_of_processors", "processor_architecture", "systemdrive"}
    state = directory / "profile"
    home = directory / "codex-home"
    temp = directory / "temp"
    result = {key: value for key, value in os.environ.items() if key.lower() in names}
    result.update(CODEX_ELECTRON_USER_DATA_PATH=str(state), CODEX_HOME=str(home),
                  TEMP=str(temp), TMP=str(temp))
    return result


class DevToolsPipe:
    def __init__(self, reader, writer, process):
        self.reader = reader
        self.writer = writer
        self.process = process
        self.messages = Queue()
        self.next_id = 0
        self.thread = Thread(target=self.receive, daemon=True)
        self.thread.start()

    def receive(self):
        try:
            with os.fdopen(self.reader, "rb", buffering=0) as stream:
                buffer = b""
                while chunk := stream.read(65536):
                    *frames, buffer = (buffer + chunk).split(b"\0")
                    for frame in frames:
                        if frame:
                            self.messages.put(json.loads(frame))
        except (OSError, ValueError):
            pass
        finally:
            self.messages.put(None)

    def call(self, method, params=None, session=None, timeout=5):
        self.next_id += 1
        message = {"id": self.next_id, "method": method}
        if params is not None:
            message["params"] = params
        if session is not None:
            message["sessionId"] = session
        payload = memoryview(json.dumps(message, ensure_ascii=True).encode("ascii") + b"\0")
        try:
            while payload:
                payload = payload[os.write(self.writer, payload):]
        except OSError as exc:
            raise ProbeError(f"调试管道写入失败（{method}）。") from exc

        deadline = monotonic() + timeout
        while (remaining := deadline - monotonic()) > 0:
            try:
                response = self.messages.get(timeout=remaining)
            except Empty:
                break
            if response is None:
                raise ProbeError(f"调试管道已关闭（{method}，测试进程状态 {self.process.poll()}）。")
            if response.get("id") != self.next_id:
                continue
            if "error" in response:
                code = response["error"].get("code")
                raise ProbeError(f"调试请求 {method} 被拒绝（{code}）。")
            return response.get("result", {})
        raise ProbeError(f"调试管道响应超时（{method}，测试进程状态 {self.process.poll()}）。")


@contextmanager
def launch_test_desktop(exe, directory, *, daily=False, prepare=None, reopen=None, proxy_port=None,
                        progress=None, profile=None):
    import _winapi
    import msvcrt

    if daily:
        env = {key: value for key, value in os.environ.items()
               if not key.upper().startswith(("CODEX_", "OPENAI_", "CHATGPT_"))}
    elif profile is not None:
        env = test_profile_process_env(profile)
        (directory / "temp").mkdir(exist_ok=True)
        env.update(TEMP=str(directory / "temp"), TMP=str(directory / "temp"))
    else:
        env = test_profile_env(directory)
    if prepare is not None:
        prepare()
    child_reader, launcher_writer = _winapi.CreatePipe(None, 0)
    launcher_reader, child_writer = _winapi.CreatePipe(None, 0)
    try:
        for handle in (child_reader, child_writer):
            os.set_handle_inheritable(handle, True)
        startup = subprocess.STARTUPINFO(lpAttributeList={"handle_list": [child_reader, child_writer]})
        command = [str(exe), "--remote-debugging-pipe",
                   f"--remote-debugging-io-pipes={child_reader},{child_writer}"]
        if proxy_port is not None:
            command.append(f"--proxy-server=http://127.0.0.1:{proxy_port}")
        if not daily:
            command.append(f"--user-data-dir={env['CODEX_ELECTRON_USER_DATA_PATH']}")
        if reopen is not None:
            command.append(f"codex://threads/{reopen}")
        process = subprocess.Popen(
            command, env=env, cwd=directory, startupinfo=startup,
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    except BaseException:
        for handle in (launcher_writer, launcher_reader):
            _winapi.CloseHandle(handle)
        raise
    finally:
        for handle in (child_reader, child_writer):
            _winapi.CloseHandle(handle)

    flags = os.O_BINARY
    writer = msvcrt.open_osfhandle(launcher_writer, os.O_WRONLY | flags)
    reader = msvcrt.open_osfhandle(launcher_reader, os.O_RDONLY | flags)
    pipe = DevToolsPipe(reader, writer, process)
    pipe.native_ready = False
    try:
        yield pipe
    except Exception as exc:
        if daily and progress is not None:
            report = {"phase": "native-fallback", "clientPid": process.pid,
                      "nativeReady": pipe.native_ready,
                      "reason": str(exc) if isinstance(exc, ProbeError) else "原生工具栏适配失败。"}
            write_progress(progress, report)
        raise
    finally:
        close_devtools_pipe(pipe, daily)


def close_devtools_pipe(pipe, daily):
    if daily:
        # Keep the pipe alive until the user's client exits normally.
        pipe.process.wait()
    os.close(pipe.writer)
    if not daily:
        try:
            pipe.process.wait(timeout=7)
        except subprocess.TimeoutExpired:
            pipe.process.terminate()  # This child owns a disposable test profile.
            pipe.process.wait(timeout=5)
    pipe.thread.join(timeout=1)


def probe_plain_window(exe, directory, *, wait, proxy_port=None):
    import ctypes
    from ctypes import wintypes

    env = test_profile_env(directory)
    command = [str(exe), f"--user-data-dir={env['CODEX_ELECTRON_USER_DATA_PATH']}"]
    if proxy_port is not None:
        command.append(f"--proxy-server=http://127.0.0.1:{proxy_port}")
    process = subprocess.Popen(command, cwd=directory, env=env, stdin=subprocess.DEVNULL,
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    user = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    user.EnumWindows.argtypes = (callback_type, wintypes.LPARAM)
    user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
    user.IsWindowVisible.argtypes = (wintypes.HWND,)
    user.PostMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    window = None

    @callback_type
    def find_window(hwnd, _):
        nonlocal window
        pid = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == process.pid and user.IsWindowVisible(hwnd):
            window = hwnd
            return False
        return True

    try:
        deadline = monotonic() + wait
        while process.poll() is None and monotonic() < deadline:
            user.EnumWindows(find_window, 0)
            if window:
                return {"state": "plain-window", "visibleWindow": True, "clientPid": process.pid,
                        "isolated": True, "proxyPort": proxy_port, "debugPipe": False}
            sleep(0.25)
        raise ProbeError("隔离资料下的普通 Codex 未出现可见窗口。")
    finally:
        if window and process.poll() is None:
            user.PostMessageW(window, 0x0010, 0, 0)  # WM_CLOSE
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            process.terminate()  # This child owns a disposable test profile.
            process.wait(timeout=5)


def main_window(pipe, timeout=38):
    deadline = monotonic() + timeout
    targets = []
    last_timeout = None
    while (remaining := deadline - monotonic()) > 0:
        try:
            targets = pipe.call("Target.getTargets", timeout=min(8, remaining))["targetInfos"]
        except ProbeError as exc:
            if not str(exc).startswith("调试管道响应超时"):
                raise
            last_timeout = exc
            continue
        windows = [target["targetId"] for target in targets
                   if target["type"] == "page" and target["url"].split("#", 1)[0] == MAIN_WINDOW]
        if len(windows) > 1:
            raise ProbeError("测试实例出现多个主窗口，无法唯一确定挂载目标。")
        if windows:
            return windows[0]
        sleep(0.25)
    if not targets and last_timeout is not None:
        raise ProbeError("真实客户端的调试管道已握手，但窗口枚举始终未响应。") from last_timeout
    schemes = sorted({target["url"].partition(":")[0] for target in targets if target["url"]})
    raise ProbeError(f"真实 Codex 主窗口未就绪（目标类型：{', '.join(schemes) or '无'}）。")


def isolated_context(pipe, session):
    deadline = monotonic() + 7
    while monotonic() < deadline:
        frame = pipe.call("Page.getFrameTree", session=session)["frameTree"]["frame"]
        if frame["url"].split("#", 1)[0] == MAIN_WINDOW:
            result = pipe.call("Page.createIsolatedWorld", {
                "frameId": frame["id"], "worldName": WORLD,
            }, session)
            return result["executionContextId"]
        sleep(0.2)
    location = urlsplit(frame["url"])
    shape = ("Codex 应用来源" if (location.scheme, location.netloc) == ("app", "-")
             else f"页面协议 {location.scheme or '无'}")
    raise ProbeError(f"主页面稳定条件未满足（{shape}，索引路径={location.path == '/index.html'}，"
                     f"带查询参数={bool(location.query)}）。")


def evaluate(pipe, session, context, expression, *, await_promise=False):
    value = pipe.call("Runtime.evaluate", {
        "contextId": context, "expression": expression, "returnByValue": True,
        "awaitPromise": await_promise,
    }, session)
    if "exceptionDetails" in value:
        raise ProbeError("工具栏脚本执行失败或页面上下文已变更。")
    return value["result"].get("value")



def capture_toolbar(pipe, session, context, destination):
    # Two temporary markers confined to our shadow DOM tie the saved image to
    # the actual painted toolbar, even if the native window's bitmap is offset.
    setup = """(async () => {
        const toolbar = document.querySelector("[data-personal-skills-native-toolbar]");
        const section = toolbar?.shadowRoot.querySelector("section");
        if (!section) return null;
        const locate = node => {
            const rect = node.getBoundingClientRect();
            return {x: rect.x, y: rect.y, width: rect.width, height: rect.height};
        };
        const buttons = [...section.querySelectorAll("nav button")];
        const buttonVisibility = buttons.map(button => {
            const {x, y, width, height} = locate(button);
            return document.elementFromPoint(x + width / 2, y + height / 2) === toolbar;
        });
        if (buttonVisibility.some(value => !value)) return {buttonVisibility};
        section.style.position = "relative";
        const markers = [
            {color: [255, 0, 171], align: {left: "1px", top: "1px"}},
            {color: [8, 239, 83], align: {right: "1px", bottom: "1px"}},
        ].map(({color, align}) => {
            const node = document.createElement("span");
            node.setAttribute("data-personal-skills-shot-marker", "");
            node.setAttribute("aria-hidden", "true");
            Object.assign(node.style, {position: "absolute", width: "5px", height: "5px",
                zIndex: "1", pointerEvents: "none", backgroundColor: "rgb(" + color.join(",") + ")"}, align);
            section.append(node);
            return {color, node};
        });
        await Promise.race([
            new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))),
            new Promise(resolve => setTimeout(resolve, 500)),
        ]);
        const bar = locate(section);
        const composer = locate(toolbar.nextElementSibling);
        return {
            buttonVisibility,
            markers: markers.map(({color, node}) => ({color, rect: locate(node)})),
            bounds: {left: bar.x, top: bar.y, right: bar.x + bar.width,
                     bottom: Math.min(composer.y + 26, composer.y + composer.height)},
        };
    })()"""
    clear = """(() => {
        const section = document.querySelector("[data-personal-skills-native-toolbar]")
            ?.shadowRoot.querySelector("section");
        if (!section) return;
        section.querySelectorAll("[data-personal-skills-shot-marker]").forEach(node => node.remove());
        section.style.removeProperty("position");
    })()"""
    try:
        proof = evaluate(pipe, session, context, setup, await_promise=True)
        if not proof:
            raise ProbeError("截图时没有找到已挂载的工具栏。")
        if "markers" not in proof:
            count = sum(proof["buttonVisibility"])
            raise ProbeError(f"截图时只有 {count}/6 个按钮中心可直接命中。")
        bitmap = pipe.call("Page.captureScreenshot", {"format": "png", "fromSurface": True}, session)
        args = json.dumps([proof["bounds"], proof["markers"], bitmap["data"]])
        encoded = evaluate(pipe, session, context, """(async ([box, markers, encoded]) => {
            const bytes = Uint8Array.fromBase64(encoded);
            const image = await createImageBitmap(new Blob([bytes], {type: "image/png"}));
            const source = new OffscreenCanvas(image.width, image.height);
            const ctx = source.getContext("2d", {willReadFrequently: true});
            ctx.drawImage(image, 0, 0);
            image.close();
            const bitmap = ctx.getImageData(0, 0, source.width, source.height);
            const samples = markers.map(() => ({left: source.width, top: source.height, right: -1, bottom: -1, hits: 0}));
            for (let i = 0; i < bitmap.data.length; i += 4) {
                const r = bitmap.data[i], g = bitmap.data[i + 1], b = bitmap.data[i + 2];
                for (const [index, {color}] of markers.entries()) {
                    if (r !== color[0] || g !== color[1] || b !== color[2]) continue;
                    const sample = samples[index], pixel = i / 4;
                    const x = pixel % source.width, y = Math.floor(pixel / source.width);
                    sample.left = Math.min(sample.left, x);
                    sample.top = Math.min(sample.top, y);
                    sample.right = Math.max(sample.right, x);
                    sample.bottom = Math.max(sample.bottom, y);
                    sample.hits += 1;
                }
            }
            if (samples.some(sample => sample.hits < 4 || sample.right - sample.left > 24
                    || sample.bottom - sample.top > 24)) return null;
            const [first, last] = markers.map(({rect}) => ({x: rect.x + rect.width / 2, y: rect.y + rect.height / 2}));
            const [a, b] = samples.map(sample => ({x: (sample.left + sample.right + 1) / 2,
                                                   y: (sample.top + sample.bottom + 1) / 2}));
            const scaleX = (b.x - a.x) / (last.x - first.x), scaleY = (b.y - a.y) / (last.y - first.y);
            if (!(scaleX > 0 && scaleY > 0) || Math.abs(scaleX / scaleY - 1) > 0.2) return null;
            const x = Math.max(0, Math.floor(a.x + (box.left + 8 - first.x) * scaleX));
            const y = Math.max(0, Math.floor(a.y + (box.top - first.y) * scaleY));
            const right = Math.min(source.width, Math.ceil(a.x + (box.right - 8 - first.x) * scaleX));
            const bottom = Math.min(source.height, Math.ceil(a.y + (box.bottom - first.y) * scaleY));
            if (right <= x || bottom <= y) return null;
            const crop = new OffscreenCanvas(right - x, bottom - y);
            crop.getContext("2d").drawImage(source, x, y, crop.width, crop.height, 0, 0, crop.width, crop.height);
            const blob = await crop.convertToBlob({type: "image/png"});
            return new Uint8Array(await blob.arrayBuffer()).toBase64();
        })(""" + args + ")", await_promise=True)
        if not encoded:
            raise ProbeError("实际画面未同时匹配工具栏两侧的定位标记。")
        with destination.open("xb") as image:
            image.write(b64decode(encoded, validate=True))
    finally:
        evaluate(pipe, session, context, clear)


def check_release_window():
    recovery = str(ROOT / "StartupRecovery.ps1").replace("'", "''")
    command = f"$ErrorActionPreference = 'Stop'; . '{recovery}'; if (Test-RunningCodex) {{ exit 3 }}"
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                            check=False, timeout=10, capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode == 3:
        raise ProbeError("请先退出正在运行的 Codex，再使用日常配置启动。")
    if result.returncode != 0:
        raise ProbeError("未能核对当前 Codex 进程状态。")


def toolbar_api(pipe, session, context, method, *args, await_promise=False):
    payload = ", ".join(json.dumps(arg, ensure_ascii=True) for arg in args)
    return evaluate(pipe, session, context, f"globalThis.__personalSkillsPrototype?.{method}({payload})",
                    await_promise=await_promise)


def toolbar_script(source, serialized_index, integrated, features):
    return (source.replace("__PERSONAL_SKILLS_INDEX__", serialized_index)
            .replace("__PERSONAL_SKILLS_BRIDGE__", json.dumps(integrated))
            .replace("__PERSONAL_SKILLS_FEATURES__", json.dumps(features)))


def toolbar_revision(path):
    info = path.stat()
    return info.st_mtime_ns, info.st_size


def replace_toolbar(pipe, session, context, install, candidate):
    # Chromium parses both scripts before the existing toolbar is touched.
    expression = """(() => {
        const active = globalThis.__personalSkillsPrototype;
        const saved = active?.reloadState();
        if (!saved || active.inspect().state !== "mounted") return "deferred";
        const previous = () => """ + install + """
        const next = () => """ + candidate + """
        function mount(load) {
            const layout = load();
            const replacement = globalThis.__personalSkillsPrototype;
            if (layout?.state !== "mounted" || layout.buttons !== 6 || !layout.aboveComposer ||
                !["getRequest", "setView", "setCompatibility", "appendDraft", "reloadState", "dispose"]
                    .every(name => typeof replacement?.[name] === "function") ||
                replacement.restoreReloadState?.(saved) !== true) {
                throw new Error("Toolbar replacement failed validation");
            }
        }
        if (!active.dispose()) return "deferred";
        try {
            mount(next);
            return "reloaded";
        } catch {
            globalThis.__personalSkillsPrototype?.dispose?.();
            mount(previous);
            return "restored";
        }
    })()"""
    return evaluate(pipe, session, context, expression)


def reload_toolbar(pipe, session, context, path, revision, install, features):
    try:
        modified = toolbar_revision(path)
        if modified == revision:
            return revision, install, None
        candidate = toolbar_script(path.read_text(encoding="utf-8"), "{}", True, features)
        if toolbar_revision(path) != modified:
            return revision, install, None
    except (OSError, UnicodeError):
        return revision, install, None
    installed = install.replace("\r\n", "\n")
    if candidate == installed:
        return modified, install, None
    core = toolbar_core(installed)
    if core is None or core != toolbar_core(candidate):
        return modified, install, "restart-required"
    try:
        outcome = replace_toolbar(pipe, session, context, install, candidate)
    except ProbeError:
        outcome = "rejected"
    if outcome == "deferred":
        return revision, install, None
    return modified, candidate if outcome == "reloaded" else install, outcome


def click_in_client(pipe, session, point):
    for event in ("mousePressed", "mouseReleased"):
        pipe.call("Input.dispatchMouseEvent", {"type": event, "button": "left", "clickCount": 1,
                                              "x": point["x"], "y": point["y"]}, session=session)


def request_client_exit(pipe, session, context, *, trace=None):
    """Use this client's File > Quit command. Never send desktop-wide keys or kill a process."""
    def failed(stage):
        if trace is not None:
            trace["exitFailure"] = stage
        return False

    if pipe.process.poll() is not None:
        return failed("already-exited")
    try:
        point = evaluate(pipe, session, context, """(async () => {
          for (let i = 0; i < 30; i++) {
            const el = document.querySelector('button#application-menu-trigger-file-menu[role=menuitem]');
            if (el && !el.disabled && el.getAttribute("aria-expanded") === "false") {
                const rect = el.getBoundingClientRect();
                const x = rect.x + rect.width / 2, y = rect.y + rect.height / 2;
                if (el.contains(document.elementFromPoint(x, y))) return {x, y};
            }
            await new Promise(resolve => setTimeout(resolve, 50));
          }
          return null;
        })()""", await_promise=True)
        if not point:
            return failed("file-menu-unavailable")
        click_in_client(pipe, session, point)
    except (ProbeError, OSError):
        return failed("file-menu-click")
    # "Sign out" is next to Quit. Require an exact application label AND accelerator
    # in the open File menu, then activate that same element in one renderer task.
    try:
        clicked = evaluate(pipe, session, context, """(async () => {
            const selector = '[role=menu][data-state=open][aria-labelledby=application-menu-trigger-file-menu]';
            for (let i = 0; i < 20; i++) {
                const menu = document.querySelector(selector);
                if (menu) {
                    const items = [...menu.querySelectorAll('[role=menuitem]')].filter(item => {
                        const spans = item.querySelectorAll(":scope > div > span");
                        return spans.length === 2 && item.getClientRects().length &&
                            !item.matches('[aria-disabled=true], [data-disabled]') &&
                            ["退出 ChatGPT", "退出 Codex", "Quit ChatGPT", "Quit Codex"].includes(spans[0].textContent.trim()) &&
                            spans[1].textContent.trim() === "Ctrl+Q";
                    });
                    if (items.length > 1) return "ambiguous-quit";
                    if (items.length === 1) {
                        items[0].click();
                        return true;
                    }
                }
                await new Promise(resolve => setTimeout(resolve, 50));
            }
            return document.querySelector(selector) ? "quit-unavailable" : "menu-not-open";
        })()""", await_promise=True)
        if clicked is not True:
            return failed(clicked or "quit-unavailable")
    except (ProbeError, OSError):
        # The process can close the renderer before the click response arrives.
        pass
    try:
        code = pipe.process.wait(timeout=15)
        return code == 0 or failed("exit-code-" + str(code))
    except (subprocess.TimeoutExpired, OSError):
        return failed("exit-timeout")


class CompatibilityCheck:
    """One request at a time. The ordinary launcher owns isolation and receipt publication."""

    def __init__(self, progress, build, features):
        self.reply = progress.with_suffix(".check")
        self.request = None
        self.active = {key: features[key] for key in CAPABILITIES}
        self.installed = (ROOT.parents[1] / "runtime" / "python.exe").is_file()
        self.settings_request = None
        self.view = {"build": build, "phase": "idle", "capabilities": self.active, "installed": self.installed}
        self.deadline = 0

    def update(self, action):
        if action == "settings" and self.installed:
            self.settings_request = token_hex(16)
        if self.request is not None:
            try:
                response = json.loads(self.reply.read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):
                response = None
            if isinstance(response, dict) and response.get("id") == self.request["id"]:
                self.request = None
                self.view = {**self.view, "phase": "finished", "result": response}
            elif monotonic() > self.deadline:
                self.request = None
                self.view = {**self.view, "phase": "timeout"}
            return
        if action in ("basic", "full"):
            self.request = {"id": token_hex(16), "mode": action}
            self.deadline = monotonic() + 345
            self.view = {"build": self.view["build"], "capabilities": self.active, "installed": self.installed,
                         "phase": "running", "mode": action}
        elif action == "restart-now" and self.view["phase"] == "finished":
            return self.view["result"].get("restartNeeded") is True
        return False


def run_linked(pipe, target, session, context, install, directory, *, cli_executable, hold, daily, result,
               features, events=None, audit_status=None, progress=None, reopen=None, source_path=None,
               source_revision=None):
    panel_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(panel_dir))
    from native_panel import NativePanel
    from runtime import Blocked

    profile_config = Path.home() / ".codex" if daily else directory / "codex-home"
    # Reuse only the environment used by the new desktop; never forward the calling chat's identity.
    child_env = None if daily else {**test_profile_process_env(directory), "CODEX_HOME": str(profile_config)}
    panel = NativePanel(state_root() if daily else directory / "preferences",
                        profile_config, cli_executable=cli_executable, process_env=child_env,
                        user_root=None if daily else directory, audit_enabled=events is not None,
                        audit_status=audit_status,
                        name_references=features.get("nameDraft", False),
                        picker_references=features.get("pickerDraft", False))
    deadline = float("inf") if daily else monotonic() + hold
    applied = None
    sessions_seen = set()
    projects_seen = set()
    recorded = set()
    reported = None
    invalid_layout_since = None
    next_source_check = monotonic() + 1
    check = CompatibilityCheck(progress, result["build"], features) if daily and progress else None
    sent_check = None

    def drain_runtime_events():
        if events is None:
            return
        while True:
            try:
                event = events.get_nowait()
            except Empty:
                return
            key = (event["conversation.id"], event["turn.id"], event["skill.name"],
                   event["skill.invocation_type"], event.get("skill.plugin_id"))
            if key[0] in panel.usage_chats and key not in recorded:
                panel.record_usage_event(event)
                recorded.add(key)
                if key[0] in panel.audit_ids:
                    panel.next_scan = 0

    try:
        while monotonic() < deadline and pipe.process.poll() is None:
            try:
                message = toolbar_api(pipe, session, context, "getRequest")
                if message is None:
                    evaluate(pipe, session, context, install)
                    message = toolbar_api(pipe, session, context, "getRequest")
            except ProbeError:
                if pipe.process.poll() is not None:
                    break
                next_target = main_window(pipe, timeout=8)
                if target != next_target:
                    target = next_target
                    session = pipe.call("Target.attachToTarget", {
                        "targetId": target, "flatten": True,
                    })["sessionId"]
                context = isolated_context(pipe, session)
                panel.observe(None)
                panel.track_usage_scope()
                applied = None
                continue
            if not isinstance(message, dict):
                raise ProbeError("原生工具栏的本地通道未就绪。")
            if message.get("dismissed") is True:
                result["removed"] = bool(toolbar_api(pipe, session, context, "dispose"))
                if progress is not None:
                    write_progress(progress, {"phase": "toolbar-stopped", "removed": result["removed"],
                                              "clientRunning": pipe.process.poll() is None})
                return
            if check:
                if check.update(message.get("compatibilityAction")):
                    if request_client_exit(pipe, session, context):
                        result["restartConfirmed"] = True
                        return
                    check.view = {**check.view, "restartError":
                                  "未能确认 Codex 已退出。请处理退出提示后重试，或从托盘退出并手动打开 Codex。"}
                    if pipe.process.poll() is not None:
                        return
                if sent_check is not check.view or not message.get("hasCompatibility"):
                    if toolbar_api(pipe, session, context, "setCompatibility", check.view):
                        sent_check = check.view
            layout = message.get("layout") or {}
            invalid = (layout.get("state") in {"ambiguous-composer", "unexpected-composer",
                                               "unexpected-layout", "foreign-toolbar"}
                       or layout.get("state") == "mounted" and not layout.get("aboveComposer"))
            if invalid:
                invalid_layout_since = invalid_layout_since or monotonic()
                if monotonic() - invalid_layout_since >= 1:
                    raise ProbeError("原生输入框布局已变化，工具栏已停用。")
            else:
                invalid_layout_since = None
            observation = message.get("context") if features["session"] and not invalid else None
            owner = message.get("owner", "project")
            pending = message.get("request")
            panel.observe(observation)
            panel.track_usage_scope()
            drain_runtime_events()
            note = None
            usage = None
            if pending is not None:
                try:
                    if pending.get("action") in {"invoke", "prepare"} and not features["draft"]:
                        raise Blocked("此构建的原生 Skill 草稿待验收。")
                    reply = panel.dispatch(observation, pending)
                    note = reply.get("message")
                    usage = reply.get("usageReport")
                    if "draft" in reply:
                        inserted = toolbar_api(pipe, session, context, "appendDraft",
                                               panel.context, reply["draft"], reply["mentions"], await_promise=True)
                        if inserted:
                            note = "已填入输入框，发送后才会调用。"
                            result["draftsVerified"] = result.get("draftsVerified", 0) + 1
                        else:
                            note = "未确认原生 Skill 标记，请检查草稿或使用 Codex 的技能选择器。"
                            result["draftsUnverified"] = result.get("draftsUnverified", 0) + 1
                except (Blocked, OSError, ProbeError) as exc:
                    note = str(exc)
            current = panel.snapshot(owner)
            if applied is not current or pending is not None:
                args = (current, note, usage) if pending and pending.get("action") == "usage-report" else (current, note)
                if toolbar_api(pipe, session, context, "setView", *args):
                    applied = current
            if panel.project is not None:
                projects_seen.add(panel.project)
                sessions_seen.add(panel.thread)
            if source_path is not None and layout.get("state") == "mounted" and monotonic() >= next_source_check:
                next_source_check = monotonic() + 1
                source_revision, install, outcome = reload_toolbar(
                    pipe, session, context, source_path, source_revision, install, features)
                if outcome:
                    result["toolbarReload"] = outcome
                    result["toolbarReloads"] = result.get("toolbarReloads", 0) + int(outcome == "reloaded")
                    if outcome in {"reloaded", "restored"}:
                        applied = None
            result.update(backend={"skills": len(current["skills"]), "projects": len(projects_seen),
                                   "sessions": len(sessions_seen), "status": current["status"],
                                   "observedCalls": len(recorded), "auditEnabled": current["auditEnabled"],
                                   "lastAudit": current["audit"],
                                   "hostContext": message.get("hostContext"),
                                   "draftsVerified": result.get("draftsVerified", 0),
                                   "draftsUnverified": result.get("draftsUnverified", 0)})
            if progress is not None:
                project_has_settings = False
                if panel.project is not None:
                    from catalog import path_key
                    project_has_settings = bool(panel.view.preferences.baseline.get("project_profiles", {})
                                                .get("local:" + path_key(panel.project)))
                summary = {"phase": "backend-ready", "build": result["build"], "daily": daily,
                           "clientPid": pipe.process.pid, "buttons": result.get("buttons"),
                           "aboveComposer": result.get("aboveComposer"), "hasScope": bool(current["scope"]),
                           "toolbarReload": result.get("toolbarReload"), "toolbarReloads": result.get("toolbarReloads", 0),
                           "expectedChatRestored": panel.thread == reopen if reopen is not None else None,
                           "savedProjectProfilePresent": project_has_settings, "mode": current["mode"],
                           "selected": len(current["selected"]), **result["backend"]}
                if check:
                    summary["activeCapabilities"] = check.active
                    summary["checkRequest"] = check.request
                    summary["settingsRequest"] = check.settings_request
                if summary != reported and write_progress(progress, summary):
                    reported = summary
            sleep(0.35)
    except KeyboardInterrupt:
        pass
    finally:
        panel.close()
        drain_runtime_events()
        if "backend" in result:
            result["backend"]["observedCalls"] = len(recorded)
        if "removed" not in result:
            if pipe.process.poll() is None:
                try:
                    result["removed"] = bool(toolbar_api(pipe, session, context, "dispose"))
                except ProbeError:
                    result["removed"] = False
            else:
                result["removed"] = True


def write_progress(progress, record):
    pending_report = progress.with_suffix(".tmp")
    pending_report.write_text(json.dumps({"loaderPid": os.getpid(), **record}, ensure_ascii=False),
                              encoding="utf-8")
    for _ in range(5):
        try:
            os.replace(pending_report, progress)
        except PermissionError:
            sleep(0.05)
        else:
            return True
    return False


def skill_audit_config(url):
    return (
        "[otel]\nlog_user_prompt = false\nlog_agent_responses = false\n"
        f'exporter = {{otlp-http={{endpoint="{url}",protocol="json"}}}}\n'
    )


def replace_audit_config(config, before, after):
    with NamedTemporaryFile(dir=config.parent, delete=False) as file:
        temp = Path(file.name)
        file.write(after)
    try:
        if config.read_bytes() != before:
            raise ProbeError("Codex 配置同时发生变化，请重试 Skill 事件采集。")
        os.replace(temp, config)
    finally:
        temp.unlink(missing_ok=True)


def skill_audit_block(url, contents):
    block = ("\n\n# Personal Skills local Skill audit\n" + skill_audit_config(url)
             + "# End Personal Skills local Skill audit\n").encode("utf-8")
    return block.replace(b"\n", b"\r\n") if b"\r\n" in contents else block


def without_inactive_skill_audit(contents, settings):
    otel = settings["otel"]
    exporter = otel.get("exporter") if isinstance(otel, dict) else None
    http = exporter.get("otlp-http") if isinstance(exporter, dict) else None
    url = http.get("endpoint") if isinstance(http, dict) else None
    if not isinstance(url, str) or not re.fullmatch(
            r"http://127\.0\.0\.1:[0-9]{1,5}/personal-skills-[0-9a-f]{32}/v1/logs", url):
        return contents
    block = skill_audit_block(url, contents)
    if contents.count(block) != 1 or otel != tomllib.loads(skill_audit_config(url))["otel"]:
        return contents
    try:
        port = urlsplit(url).port
        if port:
            # Windows can take about two seconds to refuse an unused loopback port.
            with create_connection(("127.0.0.1", port), timeout=4):
                pass
    except ConnectionRefusedError:
        # An interrupted loader can leave its own block behind after the collector stops.
        return contents.replace(block, b"", 1)
    except (OSError, ValueError):
        pass
    return contents


@contextmanager
def temporary_skill_audit(config, url, *, recover_inactive=False):
    original = config.read_bytes()
    try:
        settings = tomllib.loads(original.decode("utf-8-sig"))
    except (ValueError, UnicodeError) as exc:
        raise ProbeError("无法读取 Codex 配置以启用本地 Skill 审计。") from exc
    baseline = original
    if "otel" in settings:
        if recover_inactive:
            baseline = without_inactive_skill_audit(original, settings)
        if baseline == original:
            raise ProbeError("Codex 已有遥测配置，本次跳过工具栏采集。")
    block = skill_audit_block(url, original)
    replace_audit_config(config, original, baseline + block)
    try:
        yield
    finally:
        current = config.read_bytes()
        if block in current:
            replace_audit_config(config, current, current.replace(block, b"", 1))
        elif url.encode("ascii") in current:
            raise ProbeError("临时 Skill 审计配置已被改写。请从 Codex 配置中移除该本地 OTLP 地址。")


def start_daily_audit(stack, config, open_collector):
    with ExitStack() as audit:
        try:
            url, events = audit.enter_context(open_collector)
            audit.enter_context(temporary_skill_audit(config, url, recover_inactive=True))
        except ProbeError as exc:
            return None, str(exc)
        except OSError:
            return None, "本次无法开启本地 Skill 调用事件采集。"
        stack.enter_context(audit.pop_all())
        return events, None


def check_mount_interaction(pipe, session, context, install, mounted):
    skills = [{"id": name, "name": "mount-check-" + name, "category": name, "available": True}
              for name in mount_state.CATEGORIES]
    if not toolbar_api(pipe, session, context, "setView", {"skills": skills, "selected": [],
                                                            "owner": "project"}, None):
        raise ProbeError("隔离工具栏目录未就绪。")
    if evaluate(pipe, session, context, install) != mounted:
        raise ProbeError("重复加载时工具栏状态变化。")
    hit_check = """(() => {
        const host = document.querySelector("[data-personal-skills-native-toolbar]");
        const buttons = [...(host?.shadowRoot.querySelectorAll("nav button[data-category]") ?? [])];
        return buttons.length === 6 && buttons.every(button => {
            const r = button.getBoundingClientRect();
            return r.width > 0 && r.height > 0 &&
                document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2) === host;
        });
    })()"""
    # Codex can render the composer under its startup overlay before it accepts input.
    deadline = monotonic() + 8
    hit_targets = evaluate(pipe, session, context, hit_check)
    while not hit_targets and monotonic() < deadline:
        sleep(0.2)
        hit_targets = evaluate(pipe, session, context, hit_check)
    checks = evaluate(pipe, session, context, """(() => {
        const marker = "[data-personal-skills-native-toolbar]";
        const node = document.querySelector(marker);
        const shadow = node.shadowRoot;
        const buttons = [...shadow.querySelectorAll("nav button[data-category]")];
        const list = shadow.querySelector("ul");
        const labels = () => [...list.querySelectorAll(".skill .skill-title")].map(label => label.textContent);
        const categories = [];
        let collapsedLists = true;
        for (const button of buttons) {
            const category = button.dataset.category;
            button.click();
            const values = labels();
            if (!list.hidden && button.getAttribute("aria-pressed") === "true" &&
                    values.length === 1 && values[0] === "mount-check-" + category) categories.push(category);
            button.click();
            collapsedLists &&= list.hidden && button.getAttribute("aria-pressed") === "false";
        }
        const input = shadow.querySelector('input[type="search"]');
        const selected = "mount-check-Learning";
        input.value = selected;
        input.dispatchEvent(new Event("input", {bubbles: true}));
        const results = labels();
        const search = !list.hidden && results.length === 1 && results[0] === selected;
        input.value = "";
        input.dispatchEvent(new Event("input", {bubbles: true}));
        return {categories, search, collapsedLists,
                singleMount: document.querySelectorAll(marker).length === 1};
    })()""")
    return {"hitTargets": hit_targets, **checks}


def check_catalog_filters(pipe, session, context):
    """Exercise the actual search controls in the disposable update simulation."""
    shared = {"name": "pdf", "category": "Office", "available": True, "discovery": True}
    rows = [{**shared, "id": "a", "nativeName": "pdf", "equivalence": ["copy"]},
            {**shared, "id": "b", "nativeName": "pdf", "equivalence": ["copy"]},
            {**shared, "id": "c", "nativeName": "pdf:pdf", "plugin": "pdf@example"},
            {**shared, "id": "d", "name": "settings", "manualUsage": "only",
             "discovery": None, "disabledReason": "设置工具未开放（config_tools）"},
            {**shared, "id": "e", "name": "another", "discovery": False, "disabledReason": "Codex 已禁用"}]
    toolbar_api(pipe, session, context, "setView", {"skills": rows, "selected": [], "favorites": ["d"],
                                                    "scope": "isolated", "owner": "project"}, None)
    return evaluate(pipe, session, context, """(() => {
        const root = document.querySelector("[data-personal-skills-native-toolbar]").shadowRoot;
        const input = root.querySelector("input[type=search]");
        const search = text => { input.value = text; input.dispatchEvent(new Event("input", {bubbles: true})); };
        const list = root.querySelector("ul");
        const names = () => [...list.querySelectorAll(".skill-title")].map(el => el.textContent).join(",");
        const enabled = root.querySelector(".availability [data-mode=enabled]");
        const disabled = root.querySelector(".availability [data-mode=disabled]");
        if (enabled?.getAttribute("aria-pressed") !== "true" || !disabled?.getClientRects().length) return false;
        root.querySelector("nav [data-category=Office]").click();
        if (names() !== "pdf,pdf" || list.querySelectorAll(".entry-details").length !== 1 ||
            list.querySelector(".disabled-reason") || list.textContent.includes("发现检查")) return false;
        search("pdf:pdf");
        if (names() !== "pdf" || !list.textContent.includes("pdf@example")) return false;
        search("");
        disabled.click();
        if (names() !== "settings,another" || !list.textContent.includes("config_tools")) return false;
        const manual = root.querySelector(".manual-filter");
        manual.click();
        if (names() !== "settings") return false;
        root.querySelector('.browse-controls [aria-label="收藏"]').click();
        search("settings");
        if (names() !== "settings" || !list.querySelector("input[type=checkbox]")?.disabled) return false;
        enabled.click();
        if (names()) return false;
        manual.click();
        manual.click();
        search("");
        root.querySelector('.browse-controls [aria-label="收藏"]').click();
        return true;
    })()""")


def check_diagnostic_entry(pipe, session, context, build):
    check = CompatibilityCheck(Path("simulation.progress"), build, mount_state.MOUNT_ONLY)
    pipe.call("Page.bringToFront", session=session)
    toolbar_api(pipe, session, context, "setCompatibility", check.view)
    opened = evaluate(pipe, session, context, """(async () => {
        const wait = () => new Promise(resolve => setTimeout(resolve, 60));
        const root = document.querySelector("[data-personal-skills-native-toolbar]").shadowRoot;
        const dialog = root.querySelector("dialog.compatibility");
        const more = root.querySelector(".more");
        const menu = root.querySelector(".more-menu");
        for (let i = 0; i < 40; i++) {
            const r = more.getBoundingClientRect();
            if (document.hasFocus() && root.elementFromPoint(r.x + r.width/2, r.y + r.height/2)?.closest(".more") === more)
                break;
            await wait();
        }
        if (!menu.matches(":popover-open")) more.click();
        const button = [...root.querySelectorAll(".more-menu button")].find(b => b.textContent === "兼容性诊断");
        if (!button) return "missing-button";
        for (let i = 0; i < 20 && !button.getClientRects().length; i++) await wait();
        if (button.disabled || !button.getClientRects().length) return "hidden-button";
        button.click();
        if (!dialog.open || dialog.querySelector("input").checked) return "dialog-not-ready";
        const start = dialog.querySelector("footer .primary");
        if (!start || !start.getClientRects().length) return "missing-start";
        start.click();
        return true;
    })()""", await_promise=True)
    message = toolbar_api(pipe, session, context, "getRequest")
    if opened is not True or message.get("compatibilityAction") != "basic" or message.get("request"):
        raise ProbeError(f"基础模式诊断入口未通过（{opened}，请求={message.get('compatibilityAction')}）。")
    check.update("basic")
    toolbar_api(pipe, session, context, "setCompatibility", check.view)
    waiting = evaluate(pipe, session, context, """(() => {
        const root = document.querySelector("[data-personal-skills-native-toolbar]").shadowRoot;
        const dialog = root.querySelector("dialog.compatibility");
        return dialog.querySelector("footer .primary").disabled && dialog.querySelector("input").disabled;
    })()""")
    preview = {**check.view, "phase": "finished", "result": {"restartNeeded": True,
               "capabilities": {**check.active, "session": True, "draft": True}}}
    toolbar_api(pipe, session, context, "setCompatibility", preview)
    point = evaluate(pipe, session, context, """(() => {
        const root = document.querySelector("[data-personal-skills-native-toolbar]").shadowRoot;
        const restart = root.querySelector("dialog.compatibility:not(.restart-confirm) footer .primary");
        const confirm = root.querySelector(".restart-confirm");
        if (!restart || !restart.getClientRects().length) return null;
        restart.click();
        if (!confirm.open || !confirm.textContent.includes("保存工作")) return null;
        confirm.querySelector("button").click();
        if (confirm.open || restart.disabled) return null;
        restart.click();
        const ok = confirm.querySelector(".primary");
        ok.click();
        if (!confirm.open) return null;  // Synthetic clicks must not confirm a restart.
        const r = ok.getBoundingClientRect();
        return {x: r.x + r.width / 2, y: r.y + r.height / 2};
    })()""")
    if not waiting or not point or toolbar_api(pipe, session, context, "getRequest").get("compatibilityAction"):
        return False
    # Wait for the isolated modal to be painted before dispatching real pointer input.
    sleep(0.25)
    click_in_client(pipe, session, point)
    message = toolbar_api(pipe, session, context, "getRequest")
    return message.get("compatibilityAction") == "restart-now"


def simulate_update(package, directory, wait):
    # Both launches use the isolated client. Only the temporary receipt is consulted.
    receipts = directory / "simulation" / "receipts"
    toolbar = (ROOT / "toolbar.js").read_bytes()
    initial = mount_status(package, toolbar, simulation_root=receipts)
    if not initial.get("basicEligible"):
        raise ProbeError("模拟更新未进入基础模式。")
    profile = mount_state.local_root()
    with mount_state.isolated_profile(profile):
        basic = run(directory, package=package, features=initial["capabilities"], integrated=True,
                    wait=wait, hold=0, mount_check=True, profile=profile,
                    toolbar_source=toolbar, simulate_update=True, interactive=True)
    if not (mount_state.mount_passed(basic) and basic.get("catalogFilters") and basic.get("diagnosticEntry")
            and basic.get("clientExited")):
        return {"state": "simulation-failed", "stage": "basic", "evidence": basic}
    workspace = directory / "diagnosis"
    workspace.mkdir()
    checked = auto_mount_check(package, workspace, wait=wait, proxy_port=None, prepare=True, check_mode="basic")
    report = directory / "simulation.json"
    report.write_text(json.dumps(checked), encoding="utf-8")
    finish_mount_check(package, report, simulation_root=receipts)
    restored = mount_status(package, toolbar, simulation_root=receipts)
    passed = restored["nativeEligible"] and restored["capabilities"]["draft"]
    return {"state": "simulation-passed" if passed else "simulation-failed",
            "build": package["build"], "diagnosticEntry": True, "clientExited": True,
            "catalogFilters": True, "initial": initial["capabilities"],
            "diagnosis": checked["evidence"].get("acceptance"), "afterRestart": restored["capabilities"]}


def run(directory, *, package, features, probe=False, candidate=False, screenshot=None, hold=8,
        wait=15, integrated=False, daily=False, progress=None, reopen=None, proxy_port=None,
        observe_skills=False, mount_check=False, profile=None, interactive=False,
        toolbar_source=None, hot_reload=True, verify_acceptance=False, claim_test_message=None,
        check_mode=None, simulate_update=False):
    exe = Path(package["path"])
    build = package["build"]
    with ExitStack() as stack:
        audit_events = None
        audit_status = None
        prepare = None
        acceptance = None
        fixtures_ready = False
        if verify_acceptance:
            if daily or not mount_check or profile != mount_state.local_root():
                raise ProbeError("功能验收仅允许在已登记的隔离资料中运行。")
            sys.path.insert(0, str(ROOT.parent))
            from acceptance import Acceptance
            from runtime import Blocked, collector

            (directory / "temp").mkdir()
            env = test_profile_process_env(profile)
            env.update(TEMP=str(directory / "temp"), TMP=str(directory / "temp"))
            acceptance = Acceptance(directory, profile, exe.parent / "resources" / "codex.exe", env)
            stack.callback(acceptance.archive)
            try:
                fixtures_ready = acceptance.prepare()
            except (Blocked, OSError, ValueError, KeyError, TypeError):
                acceptance.checks["session"] = "fixture-setup-failed"
            can_send = check_mode == "full" or (check_mode is None and mount_state.test_message_allowed(profile))
            if fixtures_ready:
                reopen = acceptance.threads[0]
                features = {"mount": True, "session": True, "draft": True, "audit": False, "nameDraft": True}
                if can_send:
                    endpoint = f"/personal-skills-{token_hex(16)}/v1/logs"
                    try:
                        url, events = stack.enter_context(collector(endpoint_path=endpoint))
                        stack.enter_context(temporary_skill_audit(profile / "codex-home" / "config.toml", url))
                        audit_events = events
                    except (ProbeError, OSError):
                        pass
        if integrated and features["audit"] and (not daily or observe_skills):
            sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
            from runtime import collector
            endpoint_path = f"/personal-skills-{token_hex(16)}/v1/logs"
            if daily:
                audit_events, audit_status = start_daily_audit(
                    stack, Path.home() / ".codex" / "config.toml", collector(endpoint_path=endpoint_path))
            else:
                url, audit_events = stack.enter_context(collector(endpoint_path=endpoint_path))

                def prepare():
                    config = directory / "codex-home" / "config.toml"
                    config.write_text(skill_audit_config(url), encoding="utf-8")

        pipe = stack.enter_context(launch_test_desktop(exe, directory, daily=daily, prepare=prepare,
                                                       reopen=reopen, proxy_port=proxy_port, progress=progress,
                                                       profile=profile))
        if progress is not None:
            write_progress(progress, {"phase": "client-started", "clientPid": pipe.process.pid,
                                      "daily": daily, "build": build})
        version = pipe.call("Browser.getVersion", timeout=15)
        target = main_window(pipe)
        session = pipe.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        context = isolated_context(pipe, session)
        if not probe and (not mount_check or interactive):
            try:
                pipe.call("Page.bringToFront", session=session)
            except ProbeError:
                pass
        result = {"build": build, "browser": version["product"], "mainWindow": True,
                  "candidate": candidate, "mode": "read-only-probe" if probe else "native"}
        if acceptance is not None:
            result["acceptance"] = acceptance.checks
        if not probe:
            source_path = ROOT / "toolbar.js"
            source_revision = toolbar_revision(source_path) if daily and hot_reload else None
            source = (source_path.read_text(encoding="utf-8") if toolbar_source is None
                      else toolbar_source.decode("utf-8"))
            index = {}
            if not integrated:
                for skill in json.loads((ROOT.parents[1] / "skills-index.json").read_text(encoding="utf-8"))["skills"]:
                    index.setdefault(skill["category"], set()).add(skill["name"])
            serialized = json.dumps({category: sorted(names, key=str.casefold) for category, names in index.items()})
            install = toolbar_script(source, serialized, integrated, features)
            result["testCapabilities" if candidate or mount_check else "capabilities"] = features
            if observe_skills and audit_events is None:
                audit_status = audit_status or "此构建的调用事件采集待验收。"
            if audit_status:
                result["auditStatus"] = audit_status
        page_status = """(() => ({
                body: !!document.body,
                visibility: document.visibilityState,
                viewport: [innerWidth, innerHeight],
                rendered: !!document.body?.innerText.trim(),
                signInVisible: Array.from(document.querySelectorAll("button, a, [role=button], h1, h2"))
                    .filter(element => element.getClientRects().length)
                    .some(element => /sign[ -]?in|log[ -]?in|continue with chatgpt|登录|登入|使用 chatgpt 继续/i
                        .test(element.innerText + (element.getAttribute("aria-label") ?? ""))),
                composerRoots: document.querySelectorAll("[data-codex-composer-root]").length,
                visibleRoots: Array.from(document.querySelectorAll("[data-codex-composer-root]"))
                    .filter(element => element.getClientRects().length).length
            }))()"""
        page = None
        deadline = monotonic() + wait
        while monotonic() < deadline:
            try:
                page = evaluate(pipe, session, context, page_status)
            except ProbeError:
                # Signing in can reload the renderer and invalidate its isolated world.
                refreshed_target = main_window(pipe, timeout=8)
                if refreshed_target != target:
                    target = refreshed_target
                    session = pipe.call("Target.attachToTarget", {
                        "targetId": target, "flatten": True,
                    })["sessionId"]
                context = isolated_context(pipe, session)
                continue
            if page["body"] and (page["visibleRoots"] or probe and page["rendered"]):
                break
            sleep(0.25)
        if page is None:
            raise ProbeError("等待登录后页面就绪超时。")
        result["visibleComposerRoots"] = page["visibleRoots"]
        result["signInVisible"] = page["signInVisible"]
        result["window"] = {key: page[key] for key in ("visibility", "viewport", "rendered", "composerRoots")}
        if probe:
            return result
        if mount_check:
            result["isolatedProcess"] = profile is not None and not daily and pipe.process.poll() is None
        if not page["visibleRoots"] or mount_check and page["signInVisible"]:
            result["state"] = "sign-in-required" if page["signInVisible"] else "waiting-for-composer"
            if daily:
                raise ProbeError("未找到就绪的原生输入框。")
            return result

        try:
            mounted = evaluate(pipe, session, context, install)
            result.update(mounted)
            if mounted != {"state": "mounted", "buttons": 6, "aboveComposer": True}:
                if daily:
                    raise ProbeError("原生工具栏未通过挂载和位置检查。")
                return result
            pipe.native_ready = True

            if mount_check:
                result["mountChecks"] = check_mount_interaction(pipe, session, context, install, mounted)
                if simulate_update:
                    result["catalogFilters"] = check_catalog_filters(pipe, session, context)
                    result["diagnosticEntry"] = check_diagnostic_entry(pipe, session, context, build)
                if fixtures_ready:
                    try:
                        acceptance.verify(
                            lambda expression: evaluate(pipe, session, context, expression),
                            lambda method, *args, **kwargs: toolbar_api(
                                pipe, session, context, method, *args, **kwargs),
                            audit_events, lambda: can_send, claim_test_message,
                        )
                    except (Blocked, ProbeError, OSError, ValueError, KeyError, TypeError):
                        for check in ("session", "draft", "audit"):
                            if acceptance.checks[check] == "pending":
                                acceptance.checks[check] = "client-protocol-unverified"
                                break
                return result

            if integrated:
                cli_executable = exe.parent / "resources" / "codex.exe"
                run_linked(pipe, target, session, context, install, directory,
                           cli_executable=cli_executable, hold=hold, daily=daily,
                           result=result, features=features, events=audit_events, audit_status=audit_status,
                           progress=progress, reopen=reopen,
                           source_path=source_path if daily and hot_reload else None, source_revision=source_revision)
                if daily and not result.get("removed") and pipe.process.poll() is None:
                    raise ProbeError("原生工具栏未完成清理。")
                return result

            # Verify safe idempotence and actual category behavior in the real page.
            repeated = evaluate(pipe, session, context, install)
            if repeated != mounted:
                raise ProbeError("重复加载后真实工具栏状态发生变化。")
            interaction = evaluate(pipe, session, context, """(() => {
                const marker = "[data-personal-skills-native-toolbar]";
                const shadow = document.querySelector(marker).shadowRoot;
                const list = shadow.querySelector("ul");
                const rows = {};
                let collapsed = true;
                for (const button of shadow.querySelectorAll("nav button")) {
                    button.click();
                    rows[button.dataset.category] = list.hidden ? 0 : list.children.length;
                    button.click();
                    collapsed = collapsed && list.hidden;
                }
                return { rows, menuClosed: collapsed, toolbarCount: document.querySelectorAll(marker).length };
            })()""")
            expected = {category: len(names) for category, names in index.items()}
            if (interaction["rows"] != expected or not interaction["menuClosed"]
                    or interaction["toolbarCount"] != 1):
                raise ProbeError("真实工具栏分类交互或去重检查未通过。")
            result["categoryInteraction"] = interaction

            if screenshot:
                try:
                    try:
                        pipe.call("Page.bringToFront", session=session)
                    except ProbeError:
                        pass
                    screenshot_deadline = monotonic() + 40
                    while True:
                        try:
                            capture_toolbar(pipe, session, context, screenshot)
                            break
                        except ProbeError:
                            if monotonic() >= screenshot_deadline:
                                raise
                            sleep(0.5)
                except (ProbeError, OSError) as exc:
                    result["screenshotError"] = str(exc)
                else:
                    result["screenshot"] = str(screenshot)

            sleep(hold)
            return result
        finally:
            if mount_check and pipe.process.poll() is None:
                result["removed"] = evaluate(pipe, session, context, """(() => {
                    const disposed = globalThis.__personalSkillsPrototype?.dispose();
                    return disposed === true && !document.querySelector("[data-personal-skills-native-toolbar]") &&
                        !globalThis.__personalSkillsPrototype;
                })()""")
                if simulate_update and not daily and result.get("diagnosticEntry"):
                    # Let the dismissed dialog leave the top layer before opening the File menu.
                    pipe.call("Page.bringToFront", session=session)
                    sleep(0.35)
                    result["clientExited"] = request_client_exit(pipe, session, context, trace=result)
            elif mount_check:
                result["removed"] = False
            elif "removed" not in result:
                result["removed"] = pipe.process.poll() is not None or evaluate(pipe, session, context,
                    'globalThis.__personalSkillsPrototype?.dispose() ?? true')
                if not result["removed"]:
                    raise ProbeError("工具栏节点未卸载。")


def auto_mount_check(package, directory, *, wait, proxy_port, prepare, allow_send=False, check_mode=None):
    root = mount_state.local_root()
    source_path = ROOT / "toolbar.js"
    toolbar = source_path.read_bytes()
    binding = mount_binding(package, toolbar)
    with mount_state.isolated_profile(root):
        if allow_send:
            mount_state.allow_test_message(root)
        if not prepare and not mount_status(package, toolbar)["shouldProbe"]:
            return {"build": package["build"], "state": "mount-check-skipped"}
        try:
            result = run(directory, package=package, features=mount_state.MOUNT_ONLY, integrated=True,
                         wait=wait, hold=0, proxy_port=proxy_port, mount_check=True, profile=root,
                         interactive=prepare, toolbar_source=toolbar, verify_acceptance=True,
                         check_mode=check_mode,
                         claim_test_message=lambda: check_mode == "full" or mount_state.claim_test_message(
                             root, binding, explicit_retry=allow_send))
            desktop_package(package["fullName"])
            if mount_binding(package, source_path.read_bytes()) != binding:
                raise ProbeError("验收期间加载器或工具栏发生变化。")
            if result.get("state") == "mounted" and not mount_state.mount_passed(result):
                result["state"] = "mount-check-failed"
        except (ProbeError, OSError, ValueError, KeyError, TypeError) as exc:
            result = {"state": "mount-check-failed", "reason": str(exc)}
    return {"build": package["build"], "state": "mount-verified" if mount_state.mount_passed(result)
            else result["state"], "identity": binding, "evidence": result, "checkMode": check_mode}


def finish_mount_check(package, report, *, simulation_root=None):
    toolbar = (ROOT / "toolbar.js").read_bytes()
    binding = mount_binding(package, toolbar)
    result = json.loads(report.read_text(encoding="utf-8"))
    if not isinstance(result, dict) or result.get("identity") != binding:
        raise ProbeError("当前安装包或工具栏与隔离验收结果不一致。")
    evidence = result.get("evidence")
    if not isinstance(evidence, dict):
        raise ProbeError("隔离验收结果无效。")
    root = simulation_root or mount_receipt_root()
    mount_state.ensure_local_root(root)
    passed = mount_state.mount_passed(evidence)
    ui = ui_binding(binding, toolbar)
    previous = mount_state.local_attempt(root, binding, ui_binding=ui)
    previous_passed = (previous and previous.get("registered") and
                       mount_state.mount_passed(previous.get("evidence")))
    manual = simulation_root is None and package["build"] in manifest_builds()
    capabilities = mount_state.acceptance_capabilities(evidence) if passed else None
    # A basic recheck skips sending. Keep a valid audit receipt for the same build and sources.
    keep = previous_passed and (not passed or (result.get("checkMode") == "basic" and
                            mount_state.acceptance_capabilities(previous["evidence"])["audit"]
                            and capabilities["draft"]))
    if not keep:
        mount_state.save_attempt(root, binding, evidence, register=not manual, ui_binding=ui)
    state = "mount-verified" if passed else evidence.get("state", "mount-check-failed")
    return {**result, "state": state, "registered": passed and not manual,
            "capabilities": capabilities, "keptPrevious": bool(keep)}


def main():
    if sys.platform != "win32":
        raise SystemExit("此原型仅适用于 Windows。")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--integrated", action="store_true", help="exercise the shared backend in the test window")
    parser.add_argument("--daily", action="store_true", help="use the usual profile after closing the usual window")
    audit_options = parser.add_mutually_exclusive_group()
    audit_options.add_argument("--observe-skills", action="store_true", dest="observe_skills",
                               help="collect local Skill events in daily mode (default)")
    audit_options.add_argument("--no-skill-audit", action="store_false", dest="observe_skills",
                               help="skip local Skill event collection in daily mode")
    parser.set_defaults(observe_skills=None)
    parser.add_argument("--probe", action="store_true", help="inspect the isolated Codex main window without mounting")
    parser.add_argument("--plain-probe", action="store_true", help="test an isolated ordinary Codex window")
    parser.add_argument("--candidate", action="store_true", help="test native mounting in disposable client data")
    parser.add_argument("--name-draft-candidate", action="store_true",
                        help="test an exact Skill name in the isolated integrated candidate")
    parser.add_argument("--diagnostics", action="store_true", help="inspect the signed package and bundled CLI")
    parser.add_argument("--simulate-update", action="store_true", help="test a new build in isolated data")
    parser.add_argument("--check-mode", choices=("basic", "full"))
    parser.add_argument("--mount-status", action="store_true", help="read native mount approval")
    parser.add_argument("--finish-mount", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--auto-mount", action="store_true", help="verify native mounting with enrolled isolated data")
    parser.add_argument("--prepare-auto-mount", action="store_true", help="open isolated data for manual sign-in")
    parser.add_argument("--allow-test-message", action="store_true",
                        help="allow a fixed isolated test message on future compatibility checks")
    parser.add_argument("--schema-baseline", type=Path, help="compare the CLI schema with a prior export")
    parser.add_argument("--expected-package", help=argparse.SUPPRESS)
    parser.add_argument("--screenshot", type=Path, help="save only the toolbar and top edge of composer, without overwrite")
    parser.add_argument("--proxy-port", type=int, metavar="1-65535", help="use a local HTTP proxy for the desktop client")
    parser.add_argument("--reopen-thread", help=argparse.SUPPRESS)
    parser.add_argument("--progress", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--report", type=Path, help="save the result as JSON without overwrite")
    parser.add_argument("--hold", type=int, choices=range(0, 601), metavar="0-600", default=8)
    parser.add_argument("--wait", type=int, choices=range(1, 601), metavar="1-600", default=20)
    args = parser.parse_args()
    if args.allow_test_message and not args.prepare_auto_mount:
        parser.error("--allow-test-message requires --prepare-auto-mount")
    if args.check_mode and (not args.prepare_auto_mount or args.allow_test_message):
        parser.error("--check-mode requires an isolated manual check")
    automatic_modes = (args.mount_status, args.auto_mount, args.prepare_auto_mount,
                       args.finish_mount is not None, args.simulate_update)
    if any(automatic_modes) and (sum(automatic_modes) != 1
                      or args.probe or args.plain_probe or args.diagnostics or args.candidate
                      or args.integrated or args.daily or args.screenshot):
        parser.error("automatic mount modes use isolated data and are mutually exclusive")
    if args.name_draft_candidate and not (args.candidate and args.integrated):
        parser.error("--name-draft-candidate requires --candidate --integrated")
    if args.observe_skills is not None and not args.daily:
        parser.error("Skill audit options require --daily")
    if args.proxy_port is not None and not 1 <= args.proxy_port <= 65535:
        parser.error("--proxy-port must be between 1 and 65535")
    if args.reopen_thread and (not args.daily or not THREAD.fullmatch(args.reopen_thread)):
        parser.error("--reopen-thread requires --daily and a saved local chat UUID")
    if args.schema_baseline is not None and not args.diagnostics:
        parser.error("--schema-baseline requires --diagnostics")
    if (args.diagnostics and (args.probe or args.plain_probe or args.daily or args.candidate or args.integrated)
            or args.probe and args.plain_probe or args.daily and args.candidate
            or (args.probe or args.plain_probe) and (args.integrated or args.daily or args.candidate or args.screenshot)):
        parser.error("choose an isolated probe, an isolated candidate, or the daily launcher")
    build = None
    with TemporaryDirectory(prefix="personal-skills-native-", ignore_cleanup_errors=True) as temp:
        try:
            if args.daily and args.progress is not None:
                write_progress(args.progress, {"phase": "worker-started"})
            package = desktop_package(args.expected_package)
            build = package["build"]
            if args.daily:
                check_release_window()
            if args.simulate_update:
                result = simulate_update(package, Path(temp), args.wait)
            elif args.mount_status:
                result = mount_status(package, (ROOT / "toolbar.js").read_bytes())
            elif args.finish_mount is not None:
                result = finish_mount_check(package, args.finish_mount)
            elif args.auto_mount or args.prepare_auto_mount:
                result = auto_mount_check(package, Path(temp), wait=args.wait, proxy_port=args.proxy_port,
                                          prepare=args.prepare_auto_mount, allow_send=args.allow_test_message,
                                          check_mode=args.check_mode)
            elif args.diagnostics:
                result = compatibility_diagnostics(package, Path(temp), args.schema_baseline)
            elif args.plain_probe:
                result = probe_plain_window(Path(package["path"]), Path(temp), wait=args.wait, proxy_port=args.proxy_port)
                result["build"] = build
            else:
                toolbar = None
                hot_reload = True
                if args.candidate:
                    features = {name: True for name in CAPABILITIES}
                elif args.probe:
                    features = {}
                elif args.daily and build not in manifest_builds():
                    toolbar = (ROOT / "toolbar.js").read_bytes()
                    status = mount_status(package, toolbar)
                    if not (status["nativeEligible"] or status.get("basicEligible")):
                        raise ProbeError(status["reason"])
                    features = status["capabilities"]
                    hot_reload = status["nativeEligible"]
                else:
                    features = verified_capabilities(build)
                if args.name_draft_candidate:
                    features["nameDraft"] = True
                result = run(Path(temp), package=package, features=features, probe=args.probe,
                             candidate=args.candidate, screenshot=args.screenshot, hold=args.hold, wait=args.wait,
                             integrated=args.integrated or args.daily, daily=args.daily, progress=args.progress,
                             reopen=args.reopen_thread, proxy_port=args.proxy_port,
                             observe_skills=args.daily and args.observe_skills is not False,
                             toolbar_source=toolbar, hot_reload=hot_reload)
        except (ProbeError, OSError, ValueError, KeyError, TypeError) as exc:
            result = {"build": build, "state": "blocked", "reason": str(exc)}
            code = 2
        else:
            success = (args.probe or args.plain_probe or args.mount_status
                       or args.diagnostics and "schemaError" not in result
                       or result.get("state") in {"mount-verified", "mount-check-skipped", "simulation-passed"}
                       or result.get("state") == "mounted" and result.get("aboveComposer"))
            code = 0 if success else 2
        output = json.dumps(result, ensure_ascii=False, indent=2)
        if args.report:
            with args.report.open("x", encoding="utf-8") as file:
                file.write(output + "\n")
        print(output, flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
