"""Launch a disposable Codex desktop instance over a private Windows DevTools pipe."""

from contextlib import ExitStack, contextmanager
import argparse
from base64 import b64decode
import json
import os
from pathlib import Path
from queue import Empty, Queue
import re
from secrets import token_hex
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from threading import Thread
from time import monotonic, sleep
import tomllib
from urllib.parse import urlsplit


SUPPORTED_BUILD = "26.1120.6357.0"
MAIN_WINDOW = "app://-/index.html"
WORLD = "personal-skills-native-prototype"
THREAD = re.compile(r"[0-9a-fA-F]{8}(?:-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")


class ProbeError(RuntimeError):
    pass


def desktop_executable():
    # Read only the registered package and accept precisely the inspected build.
    script = r"""
    $ErrorActionPreference = 'Stop'
    Import-Module (Join-Path $PSHOME 'Modules\Microsoft.PowerShell.Security\Microsoft.PowerShell.Security.psd1')
    $package = @(Get-AppxPackage -Name OpenAI.Codex)
    if ($package.Length -ne 1) { throw 'Expected one registered Codex package' }
    $exe = Join-Path $package[0].InstallLocation 'app\ChatGPT.exe'
    $signature = Get-AuthenticodeSignature -LiteralPath $exe
    $trusted = $signature.Status -eq 'Valid' -and
        $signature.SignerCertificate.GetNameInfo(
            [Security.Cryptography.X509Certificates.X509NameType]::SimpleName, $false
        ) -eq 'OpenAI OpCo, LLC'
    @{build = $package[0].Version.ToString(); path = $exe; trusted = $trusted} |
        ConvertTo-Json -Compress
    """
    try:
        result = subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script],
            check=True, capture_output=True, encoding="ascii", errors="replace", timeout=25,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        package = json.loads(result.stdout)
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        raise ProbeError("无法读取 Windows 注册的 Codex 安装。") from exc
    if package["build"] != SUPPORTED_BUILD or not package["trusted"]:
        raise ProbeError("Codex 构建或发布者与原型的验证范围不符。")
    exe = Path(package["path"])
    if not exe.is_file() or not exe.is_absolute():
        raise ProbeError("找不到注册的 Codex 可执行文件。")
    return exe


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
def launch_test_desktop(exe, directory, *, daily=False, prepare=None, reopen=None, proxy_port=None):
    import _winapi
    import msvcrt

    if daily:
        env = {key: value for key, value in os.environ.items()
               if not key.upper().startswith(("CODEX_", "OPENAI_", "CHATGPT_"))}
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
    try:
        yield pipe
    finally:
        os.close(writer)
        try:
            process.wait(timeout=7)
        except subprocess.TimeoutExpired:
            # This handle belongs to the disposable child launched by this loader.
            process.terminate()
            process.wait(timeout=5)
        pipe.thread.join(timeout=1)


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
    command = "if (Get-Process -Name ChatGPT -ErrorAction SilentlyContinue) { exit 3 }"
    result = subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", command],
                            check=False, timeout=10, capture_output=True,
                            creationflags=subprocess.CREATE_NO_WINDOW)
    if result.returncode != 0:
        raise ProbeError("请先退出正在运行的 Codex，再使用日常配置启动。")


def toolbar_api(pipe, session, context, method, *args, await_promise=False):
    payload = ", ".join(json.dumps(arg, ensure_ascii=True) for arg in args)
    return evaluate(pipe, session, context, f"globalThis.__personalSkillsPrototype?.{method}({payload})",
                    await_promise=await_promise)


def run_linked(pipe, target, session, context, install, directory, *, cli_executable, hold, daily, result,
               events=None, progress=None, reopen=None):
    panel_dir = Path(__file__).resolve().parents[1]
    sys.path.insert(0, str(panel_dir))
    from native_panel import NativePanel
    from runtime import Blocked

    profile_config = Path.home() / ".codex" if daily else directory / "codex-home"
    # Reuse only the environment used by the new desktop; never forward the calling chat's identity.
    child_env = None if daily else {**test_profile_process_env(directory), "CODEX_HOME": str(profile_config)}
    panel = NativePanel(panel_dir / "data" if daily else directory / "preferences",
                        profile_config, cli_executable=cli_executable, process_env=child_env,
                        user_root=None if daily else directory, audit_enabled=events is not None)
    deadline = float("inf") if daily else monotonic() + hold
    applied = None
    sessions_seen = set()
    projects_seen = set()
    known_runtime_ids = set()
    recorded = set()
    reported = None

    def drain_runtime_events():
        if events is None:
            return
        while True:
            try:
                event = events.get_nowait()
            except Empty:
                return
            key = tuple(event[name] for name in
                        ("conversation.id", "turn.id", "skill.name", "skill.invocation_type"))
            if key[0] in known_runtime_ids and key not in recorded:
                panel.view.preferences.record(event)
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
                applied = None
                continue
            if not isinstance(message, dict):
                raise ProbeError("原生工具栏的本地通道未就绪。")
            if message.get("dismissed") is True:
                result["removed"] = bool(toolbar_api(pipe, session, context, "dispose"))
                if progress is not None:
                    write_progress(progress, {"phase": "toolbar-stopped", "removed": result["removed"],
                                              "clientRunning": pipe.process.poll() is None})
                if daily:
                    while pipe.process.poll() is None:
                        sleep(0.5)
                return
            observation = message.get("context")
            owner = message.get("owner", "project")
            pending = message.get("request")
            panel.observe(observation)
            known_runtime_ids.update(panel.audit_ids)
            drain_runtime_events()
            note = None
            if pending is not None:
                try:
                    reply = panel.dispatch(observation, pending)
                    note = reply.get("message")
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
                if toolbar_api(pipe, session, context, "setView", current, note):
                    applied = current
            if panel.project is not None:
                projects_seen.add(panel.project)
                sessions_seen.add(panel.thread)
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
                summary = {"phase": "backend-ready", "build": SUPPORTED_BUILD, "daily": daily,
                           "clientPid": pipe.process.pid, "buttons": result.get("buttons"),
                           "aboveComposer": result.get("aboveComposer"), "hasScope": bool(current["scope"]),
                           "expectedChatRestored": panel.thread == reopen if reopen is not None else None,
                           "savedProjectProfilePresent": project_has_settings, "mode": current["mode"],
                           "selected": len(current["selected"]), **result["backend"]}
                if summary != reported and write_progress(progress, summary):
                    reported = summary
            sleep(0.35)
    except KeyboardInterrupt:
        pass
    finally:
        drain_runtime_events()
        if "backend" in result:
            result["backend"]["observedCalls"] = len(recorded)
        if "removed" not in result:
            if pipe.process.poll() is None:
                result["removed"] = bool(toolbar_api(pipe, session, context, "dispose"))
            else:
                result["removed"] = True


def write_progress(progress, record):
    pending_report = progress.with_suffix(".tmp")
    pending_report.write_text(json.dumps(record, ensure_ascii=False), encoding="utf-8")
    try:
        os.replace(pending_report, progress)
    except PermissionError:
        return False
    return True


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


@contextmanager
def temporary_skill_audit(config, url):
    original = config.read_bytes()
    try:
        settings = tomllib.loads(original.decode("utf-8-sig"))
    except (ValueError, UnicodeError) as exc:
        raise ProbeError("无法读取 Codex 配置以启用本地 Skill 审计。") from exc
    if "otel" in settings:
        raise ProbeError("Codex 已有遥测配置，请先核对其设置再启用本地 Skill 审计。")
    block = ("\n\n# Personal Skills local Skill audit\n" + skill_audit_config(url)
             + "# End Personal Skills local Skill audit\n").encode("utf-8")
    if b"\r\n" in original:
        block = block.replace(b"\n", b"\r\n")
    replace_audit_config(config, original, original + block)
    try:
        yield
    finally:
        current = config.read_bytes()
        if block in current:
            replace_audit_config(config, current, current.replace(block, b"", 1))
        elif url.encode("ascii") in current:
            raise ProbeError("临时 Skill 审计配置已被改写。请从 Codex 配置中移除该本地 OTLP 地址。")


def run(directory, *, probe=False, screenshot=None, hold=8, wait=15, integrated=False, daily=False,
        progress=None, reopen=None, proxy_port=None, observe_skills=False):
    exe = desktop_executable()
    with ExitStack() as stack:
        audit_events = None
        prepare = None
        if integrated and (not daily or observe_skills):
            sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
            from runtime import collector
            endpoint_path = f"/personal-skills-{token_hex(16)}/v1/logs"
            url, audit_events = stack.enter_context(collector(endpoint_path=endpoint_path))
            if daily:
                stack.enter_context(temporary_skill_audit(Path.home() / ".codex" / "config.toml", url))
            else:
                def prepare():
                    config = directory / "codex-home" / "config.toml"
                    config.write_text(skill_audit_config(url), encoding="utf-8")

        pipe = stack.enter_context(launch_test_desktop(exe, directory, daily=daily, prepare=prepare,
                                                       reopen=reopen, proxy_port=proxy_port))
        if progress is not None:
            write_progress(progress, {"phase": "client-started", "clientPid": pipe.process.pid,
                                      "daily": daily, "build": SUPPORTED_BUILD})
        version = pipe.call("Browser.getVersion", timeout=15)
        target = main_window(pipe)
        session = pipe.call("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
        context = isolated_context(pipe, session)
        if not probe:
            try:
                pipe.call("Page.bringToFront", session=session)
            except ProbeError:
                pass
        result = {"build": SUPPORTED_BUILD, "browser": version["product"], "mainWindow": True}
        project = Path(__file__).resolve().parents[2]
        source = Path(__file__).with_name("toolbar.js").read_text(encoding="utf-8")
        index = {}
        for skill in json.loads((project / "skills-index.json").read_text(encoding="utf-8"))["skills"]:
            index.setdefault(skill["category"], set()).add(skill["name"])
        serialized = json.dumps({category: sorted(names, key=str.casefold)
                                 for category, names in index.items()})
        install = (source.replace("__PERSONAL_SKILLS_INDEX__", serialized)
                   .replace("__PERSONAL_SKILLS_BRIDGE__", "true" if integrated else "false"))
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
            if page["body"] and (page["visibleRoots"] or probe):
                break
            sleep(0.25)
        if page is None:
            raise ProbeError("等待登录后页面就绪超时。")
        result["visibleComposerRoots"] = page["visibleRoots"]
        result["signInVisible"] = page["signInVisible"]
        result["window"] = {key: page[key] for key in ("visibility", "viewport", "rendered", "composerRoots")}
        if probe:
            return result
        if not page["visibleRoots"]:
            result["state"] = "sign-in-required" if page["signInVisible"] else "waiting-for-composer"
            return result

        try:
            mounted = evaluate(pipe, session, context, install)
            result.update(mounted)
            if mounted != {"state": "mounted", "buttons": 6, "aboveComposer": True}:
                return result

            if integrated:
                cli_executable = exe.parent / "resources" / "codex.exe"
                run_linked(pipe, target, session, context, install, directory,
                           cli_executable=cli_executable, hold=hold, daily=daily,
                           result=result, events=audit_events, progress=progress, reopen=reopen)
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
            if "removed" not in result:
                result["removed"] = evaluate(pipe, session, context,
                    'globalThis.__personalSkillsPrototype?.dispose() ?? true')
                if not result["removed"]:
                    raise ProbeError("工具栏节点未卸载。")


def main():
    if sys.platform != "win32":
        raise SystemExit("此原型仅适用于 Windows。")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--integrated", action="store_true", help="exercise the shared backend in the test window")
    parser.add_argument("--daily", action="store_true", help="use the usual profile after closing the usual window")
    parser.add_argument("--observe-skills", action="store_true", help="temporarily collect local Skill events in daily mode")
    parser.add_argument("--probe", action="store_true", help="inspect the isolated Codex main window without mounting")
    parser.add_argument("--screenshot", type=Path, help="save only the toolbar and top edge of composer, without overwrite")
    parser.add_argument("--proxy-port", type=int, metavar="1-65535", help="use a local HTTP proxy for the desktop client")
    parser.add_argument("--reopen-thread", help=argparse.SUPPRESS)
    parser.add_argument("--progress", type=Path, help=argparse.SUPPRESS)
    parser.add_argument("--report", type=Path, help="save the result as JSON without overwrite")
    parser.add_argument("--hold", type=int, choices=range(0, 601), metavar="0-600", default=8)
    parser.add_argument("--wait", type=int, choices=range(1, 601), metavar="1-600", default=20)
    args = parser.parse_args()
    if args.observe_skills and not args.daily:
        parser.error("--observe-skills requires --daily")
    if args.proxy_port is not None and not 1 <= args.proxy_port <= 65535:
        parser.error("--proxy-port must be between 1 and 65535")
    if args.reopen_thread and (not args.daily or not THREAD.fullmatch(args.reopen_thread)):
        parser.error("--reopen-thread requires --daily and a saved local chat UUID")
    if args.probe and (args.integrated or args.daily):
        parser.error("--probe cannot be combined with --integrated or --daily")
    with TemporaryDirectory(prefix="personal-skills-native-", ignore_cleanup_errors=True) as temp:
        try:
            if args.daily:
                check_release_window()
            result = run(Path(temp), probe=args.probe, screenshot=args.screenshot, hold=args.hold, wait=args.wait,
                         integrated=args.integrated or args.daily, daily=args.daily, progress=args.progress,
                         reopen=args.reopen_thread, proxy_port=args.proxy_port, observe_skills=args.observe_skills)
        except (ProbeError, OSError) as exc:
            result = {"build": SUPPORTED_BUILD, "state": "blocked", "reason": str(exc)}
            code = 2
        else:
            code = 0 if args.probe or result.get("state") == "mounted" and result.get("aboveComposer") else 2
        output = json.dumps(result, ensure_ascii=False, indent=2)
        if args.report:
            with args.report.open("x", encoding="utf-8") as file:
                file.write(output + "\n")
        print(output, flush=True)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
