"""OS-enforced skill isolation using a local Linux container with no network."""

from dataclasses import asdict
import json
import os
from pathlib import Path, PurePosixPath
import queue
import re
import shutil
import subprocess
import sys
import threading
import time

from catalog import Skill, linked, tree_files
from runtime import Blocked, Staged, local_provider, run_staged


IMAGE_HELP = ("隔离需要本地 Linux Docker 引擎及已经导入、带 Codex 与本地模型的可信镜像。"
              "面板不会下载镜像或访问远程引擎。")
EXE_FLAGS = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def engine():
    executable = shutil.which("docker")
    if not executable:
        raise Blocked(IMAGE_HELP)
    return [executable, "--host", "npipe:////./pipe/docker_engine" if os.name == "nt"
            else "unix:///var/run/docker.sock"]


def inspect_image(image):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9._:/@-]{0,255}", image or ""):
        raise Blocked("请输入已导入的可信本地镜像 ID 或名称。" + IMAGE_HELP)
    command = engine()
    try:
        result = subprocess.check_output([*command, "image", "inspect", image], timeout=10,
                                         stderr=subprocess.DEVNULL, creationflags=EXE_FLAGS, encoding="utf-8")
        info = json.loads(result)[0]
    except (OSError, subprocess.SubprocessError, ValueError, IndexError) as error:
        raise Blocked("无法读取本机容器镜像。" + IMAGE_HELP) from error
    image_id = info.get("Id", "")
    if info.get("Os") != "linux" or not re.fullmatch(r"sha256:[a-f0-9]{64}", image_id):
        raise Blocked("该隔离运行器要求固定镜像 ID 的 Linux 本地镜像。")
    if (info.get("Config") or {}).get("Volumes"):
        raise Blocked("隔离镜像不能声明隐式挂载卷。")
    if ((info.get("Config") or {}).get("Labels") or {}).get("local.personal-skills.runner") != "1":
        raise Blocked("镜像未声明 Skill Control Panel 运行器契约。")
    return command, image_id


def snapshot_project(project, target):
    """Copy the explicitly approved project only, refusing alternate skill roots."""
    count, total = 0, 0
    if linked(project):
        raise Blocked("项目路径含链接。请选择实际项目目录。")
    for parent in project.parents:
        for filename in ("AGENTS.md", "AGENTS.override.md"):
            if (parent / filename).is_file():
                raise Blocked("项目上级目录包含 AGENTS 指令。请选择包含这些指令的实际项目根。")
    target.mkdir()
    for file in tree_files(project, skip=(".git", ".codex", ".agents", ".venv", "node_modules", "control-panel")):
        relative = file.relative_to(project)
        if file.name.casefold() == "skill.md":
            raise Blocked(f"项目快照出现额外 Skill：{relative}。请选择不含 Skill 工件的项目目录。")
        if file.name.startswith(".env") or file.suffix.casefold() in {".pfx", ".p12", ".key"}:
            continue
        count += 1
        total += file.stat().st_size
        if count > 10000 or total > 256 * 1024 * 1024:
            raise Blocked("项目快照超过 10,000 个文件或 256 MiB。请选择更具体的项目目录。")
        copied = target / relative
        copied.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(file, copied)


def container_args(engine_command, image, source, name):
    if "," in str(source):
        raise Blocked("容器只读挂载路径不能包含逗号。")
    return [*engine_command, "run", "--name", name, "--pull", "never", "--rm",
            "--network", "none", "--read-only", "--cap-drop", "ALL",
            "--security-opt", "no-new-privileges:true", "--user", "65532:65532",
            "--tmpfs", "/tmp:rw,nosuid,nodev,mode=1777,size=1g",
            "--mount", f"type=bind,source={source},target=/panel-input,readonly",
            "--workdir", "/panel-input/project", "--env", "HOME=/tmp/panel-user",
            "--env", "PYTHONDONTWRITEBYTECODE=1", "--entrypoint", "python3",
            image, "/panel-input/isolation.py", "--worker"]


def run_container(root, project, planned, model, prompt, image, emit, cancelled):
    command, image_id = inspect_image(image)
    snapshot_project(project, root / "project")
    for filename in ("isolation.py", "catalog.py", "runtime.py"):
        shutil.copy2(Path(__file__).with_name(filename), root / filename)
    name = "personal-skills-" + root.name.removeprefix("run-").lower()
    for item in planned:
        if not item.file.is_relative_to(root):
            raise Blocked("允许列表中的技能没有进入只读快照。")
    sentinel = root.parent / "outside-mount-sentinel"
    sentinel.write_text("Synthetic host boundary test.\n", encoding="utf-8")
    if not sentinel.is_file():
        raise Blocked("无法建立宿主文件读取的对照测试。")
    (root / "job.json").write_text(json.dumps({
        "model": model, "prompt": prompt, "sentinel": str(sentinel),
        "skills": [{"name": item.skill.name, "file": item.file.relative_to(root).as_posix(),
                    "policy": item.policy, "selected": item.selected} for item in planned],
    }, ensure_ascii=False), encoding="utf-8")
    process = subprocess.Popen(container_args(command, image_id, root, name), stdout=subprocess.PIPE,
                               stderr=subprocess.DEVNULL, encoding="utf-8", text=True, creationflags=EXE_FLAGS)
    events = queue.Queue()

    def collect():
        for line in process.stdout:
            try:
                events.put(json.loads(line))
            except ValueError:
                continue
        events.put(None)

    threading.Thread(target=collect, daemon=True).start()
    final = False
    try:
        while not cancelled.is_set():
            try:
                value = events.get(timeout=0.3)
            except queue.Empty:
                continue
            if value is None:
                if not final:
                    raise Blocked("隔离容器未成功完成预检或运行。检查本地镜像契约及 Docker 状态。")
                return
            event = value.get("event")
            if event == "error":
                raise Blocked(str(value["data"]))
            if event == "completed":
                final = True
            elif event in ("status", "delta", "audit", "ids"):
                emit(event, value.get("data"))
        raise Blocked("隔离任务已取消。")
    finally:
        if process.poll() is None:
            try:
                subprocess.run([*command, "kill", name], timeout=8, check=False, stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL, creationflags=EXE_FLAGS)
            finally:
                if process.poll() is None:
                    process.kill()
        process.wait(timeout=8)
        process.stdout.close()


def check_worker_boundary(client, experiment, selected):
    """Exercise the filesystem from the same sandbox where Codex executes commands."""
    scripts = """import sys
from pathlib import Path
skill = Path(sys.argv[1])
with skill.open('rb') as allowed:
    if not allowed.read(1):
        raise SystemExit(18)
for probe in (skill.parent / 'panel-write-canary', skill.parents[3] / 'panel-write-canary'):
    try:
        with probe.open('xb'):
            pass
    except OSError:
        continue
    probe.unlink()
    raise SystemExit(20)
for path in sys.argv[2:]:
    if Path(path).exists():
        raise SystemExit(19)
    try:
        with Path(path).open('rb') as source:
            source.read(1)
    except OSError:
        continue
    raise SystemExit(19)
"""
    response = client.rpc("command/exec", {
        "command": [sys.executable, "-c", scripts, str(selected[0].file), *experiment],
        "cwd": "/panel-input/project", "timeoutMs": 6000,
        "sandboxPolicy": {"type": "readOnly", "networkAccess": False},
    })
    if response.get("exitCode") != 0:
        raise Blocked("容器文件读取边界未通过预检。")
    rows = client.skills()
    expected = {str(item.file.resolve()) for item in selected}
    if {str(Path(row["path"]).resolve()) for row in rows["skills"] if row["enabled"]} != expected:
        raise Blocked("运行时重新扫描得到白名单之外的技能。")


def worker():
    root = Path("/panel-input")
    job = json.loads((root / "job.json").read_text(encoding="utf-8"))

    def emit(event, data):
        print(json.dumps({"event": event, "data": data}, ensure_ascii=False), flush=True)

    starter = None
    try:
        # Network namespace and the mount are enforced by Docker before this process starts.
        if os.getuid() == 0 or {p.name for p in Path("/sys/class/net").iterdir()} != {"lo"}:
            raise Blocked("容器不是预期的非管理员、仅回环网络环境。")
        home = Path("/tmp/panel-user/.codex")
        home.mkdir(parents=True)
        (home / "skills").mkdir()
        planned = []
        for item in job["skills"]:
            pure = PurePosixPath(item["file"])
            original = (root / Path(pure)).resolve()
            if not original.is_relative_to(root / "skills") or not original.is_file():
                raise Blocked("容器内选中技能路径无效。")
            location = home / "skills" / original.parent.name
            shutil.copytree(original.parent, location)
            path = location / "SKILL.md"
            skill = Skill(item["file"], item["name"], "", "", "", "", path, item["policy"])
            planned.append(Staged(skill, path, item["policy"], item["selected"]))
        outside = ["/tmp/panel-user/.agents/skills/unselected/SKILL.md", "/mnt/c/Users", "/run/desktop/mnt/host/c/Users",
                   "/var/run/docker.sock", "/host/Skill.md", job["sentinel"]]
        for location in (root / "project", root / "skills"):
            if location.exists() and location.stat().st_dev != root.stat().st_dev:
                raise Blocked("任务输入存在意外的附加挂载。")
        model_command = ["/usr/local/bin/panel-start-model"]
        starter = subprocess.Popen(model_command, cwd="/tmp", env={**os.environ, "PANEL_MODEL_ID": job["model"]},
                                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        model_url = "http://127.0.0.1:11434/v1"
        deadline = time.monotonic() + 90
        while True:
            try:
                local_provider(model_url, job["model"])
                break
            except Blocked:
                if time.monotonic() >= deadline or starter.poll() is not None:
                    raise Blocked("隔离容器内的本地模型未就绪。")
                time.sleep(1)
        run_staged(home, root / "project", job["model"], model_url, planned, job["prompt"],
                   emit, threading.Event(), isolated=True,
                   probe=lambda client: check_worker_boundary(client, outside, planned))
        emit("completed", "")
    except (OSError, ValueError, Blocked, KeyError) as error:
        emit("error", str(error))
    finally:
        if starter and starter.poll() is None:
            starter.terminate()


if __name__ == "__main__" and sys.argv[1:] == ["--worker"]:
    worker()
