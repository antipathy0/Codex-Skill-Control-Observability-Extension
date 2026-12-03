"""Build and manage the standalone Personal Skills test host."""

import argparse
from base64 import b64encode
from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import stat
import sys
from tempfile import NamedTemporaryFile
import webbrowser


ROOT = Path(__file__).resolve().parent
HOST, BUILD, PROTOCOL = "personal-skills-fixture", "fixture-1", 1
ASSETS = ("host.html", "renderer.js", "host.js")
MANIFEST_DIGEST = "f66a6f90616286ccb6de6fb4f407e40034d707a2ea69949f2ee12a49cfdbe63f"
INSTALL_NAME = "personal-skills-fixture.html"


class Rejected(Exception):
    """The requested action could not prove compatibility or ownership."""


def digest(data):
    return sha256(data).hexdigest()


def compatible(host, build, protocol):
    return (host, build, protocol) == (HOST, BUILD, PROTOCOL)


def assets():
    folder = ROOT / "bundle"
    manifest_data = (folder / "manifest.json").read_bytes()
    if digest(manifest_data) != MANIFEST_DIGEST:
        raise Rejected("清单哈希不匹配。")
    manifest = json.loads(manifest_data)
    if not compatible(manifest["host"], manifest["build"], manifest["protocol"]):
        raise Rejected("清单的宿主、构建或协议未知。")
    if set(manifest["assets"]) != set(ASSETS):
        raise Rejected("清单的文件集合不匹配。")
    contents = {}
    for name in ASSETS:
        data = (folder / name).read_bytes()
        if digest(data) != manifest["assets"][name]:
            raise Rejected(f"构建产物哈希不匹配：{name}")
        contents[name] = data.decode("utf-8")
    return contents


def render(enabled, contents):
    html = contents["host.html"]
    substitutions = {
        "@@INSTALL@@": "enabled" if enabled else "disabled",
        "@@DIGEST@@": MANIFEST_DIGEST,
        "@@CSP@@": " ".join(
            "'sha256-" + b64encode(sha256(contents[name].encode("utf-8")).digest()).decode("ascii") + "'"
            for name in ("renderer.js", "host.js")
        ),
        "@@RENDERER@@": contents["renderer.js"],
        "@@HOST@@": contents["host.js"],
    }
    for marker, content in substitutions.items():
        if html.count(marker) != 1:
            raise Rejected(f"构建标记缺失或重复：{marker}")
        html = html.replace(marker, content)
    return html.encode("utf-8")


def path_info(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if path.is_symlink() or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise Rejected(f"安装路径包含链接或重解析点：{path}")
    return info


def checked_dir(directory):
    for path in [*reversed(directory.parents), directory]:
        info = path_info(path)
        if info is not None and not stat.S_ISDIR(info.st_mode):
            raise Rejected(f"安装路径并非文件夹：{path}")


@dataclass
class Installation:
    directory: Path
    content_by_state: dict

    @property
    def file(self):
        return self.directory / INSTALL_NAME

    def state(self):
        checked_dir(self.directory)
        info = path_info(self.file)
        if info is None:
            return "absent"
        if not stat.S_ISREG(info.st_mode) or info.st_size > max(map(len, self.content_by_state.values())):
            raise Rejected("安装位置已有未知文件。")
        current = self.file.read_bytes()
        for state, data in self.content_by_state.items():
            if current == data:
                return state
        raise Rejected("安装文件有外部变化，已保留原文件。")

    def change(self, before, after):
        if before == after:
            return
        if after == "absent":
            if self.state() != before:
                raise Rejected("安装状态已变化，请重新检查。")
            self.file.unlink()
            return
        checked_dir(self.directory)
        self.directory.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.directory, prefix=".personal-skills-", delete=False) as handle:
            candidate = Path(handle.name)
            try:
                handle.write(self.content_by_state[after])
                handle.flush()
                os.fsync(handle.fileno())
            except BaseException:
                handle.close()
                candidate.unlink(missing_ok=True)
                raise
        try:
            if self.state() != before:
                raise Rejected("安装状态已变化，请重新检查。")
            if before == "absent":
                # The destination must still be unoccupied when it is created.
                os.link(candidate, self.file)
            else:
                os.replace(candidate, self.file)
        finally:
            candidate.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description="Personal Skills Injector · 自有测试宿主")
    parser.add_argument("--state-dir", type=Path, default=ROOT / "local-install")
    subcommands = parser.add_subparsers(dest="command", required=True)
    check = subcommands.add_parser("check")
    check.add_argument("--host", required=True)
    check.add_argument("--build", required=True)
    check.add_argument("--protocol", required=True, type=int)
    for command in ("status", "install", "enable", "disable", "uninstall", "open", "demo"):
        subcommands.add_parser(command)
    args = parser.parse_args()
    try:
        if args.command == "check":
            if not compatible(args.host, args.build, args.protocol):
                raise Rejected("当前 Loader 只接受自有测试宿主的已验证构建和协议。")
            assets()
            print(f"允许 {HOST} / {BUILD} / 协议 {PROTOCOL}，清单和资源哈希通过。")
            return 0

        contents = assets()
        directory = Path(os.path.abspath(args.state_dir.expanduser()))
        installation = Installation(directory, {
            state: render(state == "enabled", contents) for state in ("enabled", "disabled")
        })
        old = current = installation.state()
        match args.command:
            case "install":
                if old == "absent":
                    current = "disabled"
            case "enable" | "disable" | "open":
                if old == "absent":
                    raise Rejected("请先运行 install，或用 demo 启动。")
                if args.command != "open":
                    current = args.command + "d"
            case "uninstall":
                current = "absent"
            case "demo":
                # Preserve a previously disabled installation until explicitly enabled.
                if old == "absent":
                    current = "enabled"
        installation.change(old, current)
        print(f"测试宿主 {BUILD} · 安装状态 {current} · {installation.file}")
        if args.command in {"open", "demo"}:
            if not webbrowser.open(installation.file.as_uri()):
                raise Rejected("无法打开默认浏览器。可直接打开上方路径。")
        return 0
    except (Rejected, OSError, ValueError, KeyError) as error:
        print(f"拒绝操作：{error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
