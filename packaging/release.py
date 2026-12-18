"""Preview a Windows release locally. Only the tag job passes --publish."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
VERSION = re.compile(r"(?:0|[1-9][0-9]{0,4})(?:\.(?:0|[1-9][0-9]{0,4})){2}")


def prepare(directory, version, changelog, signed):
    if not VERSION.fullmatch(version):
        raise ValueError("Invalid VERSION")
    setup = directory / f"CodexSkillBar-{version}-windows-x64-setup.exe"
    checksum = setup.with_suffix(".exe.sha256")
    if not 0 < setup.stat().st_size <= 64 * 1024 * 1024:
        raise ValueError("Installer outside updater size limit")
    digest = hashlib.sha256(setup.read_bytes()).hexdigest()
    if checksum.read_text(encoding="ascii").strip() != f"{digest}  {setup.name}":
        raise ValueError("Installer checksum or filename mismatch")

    sections = re.split(r"^## ", changelog, flags=re.MULTILINE)[1:]
    entries = [section.partition("\n")[2].strip() for section in sections
               if section.partition("\n")[0] == version]
    if len(entries) != 1 or not entries[0]:
        raise ValueError(f"Expected one nonempty '## {version}' in CHANGELOG.md")
    status = "已签名" if signed else "未签名，请手动安装或升级"
    notes = (f"{entries[0]}\n\n### Windows x64\n\n"
             f"- 安装包（{status}）`{setup.name}`\n"
             f"- SHA-256 `{digest}`\n")
    return setup, checksum, notes


def check_new_version(version, tags):
    current = tuple(map(int, version.split(".")))
    for tag in tags:
        previous = tag.removeprefix("'CodexSkillBar'").removeprefix("CodexSkillBar-").removeprefix("v")
        if VERSION.fullmatch(previous) and tuple(map(int, previous.split("."))) >= current:
            raise ValueError(f"Release {tag} already exists or supersedes v{version}")


def publish(version, setup, checksum, notes):
    tag = f"v{version}"
    if os.environ["GITHUB_EVENT_NAME"] != "push" or os.environ["GITHUB_REF"] != f"refs/tags/{tag}":
        raise ValueError("Expected a matching version tag push")
    repo = os.environ["GITHUB_REPOSITORY"]
    api = ["gh", "api", f"repos/{repo}/releases", "--paginate",
           "--jq", ".[] | select(.prerelease == false) | .tag_name"]
    check_new_version(version, subprocess.check_output(api, text=True).splitlines())
    sha = subprocess.check_output(["gh", "api", f"repos/{repo}/commits/{tag}", "--jq", ".sha"],
                                  text=True).strip()
    if sha != os.environ["GITHUB_SHA"]:
        raise ValueError("Tag changed during build")
    run = f"https://github.com/{repo}/actions/runs/{os.environ['GITHUB_RUN_ID']}"
    subprocess.run(["gh", "release", "create", tag, str(setup), str(checksum),
                    "--repo", repo, "--verify-tag", "--latest", "--title", f"Codex Skill Bar {tag}",
                    "--notes-file", "-"], input=f"{notes}\n[构建记录]({run})\n",
                   encoding="utf-8", check=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--signed", action="store_true")
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    version = (ROOT / "VERSION").read_text(encoding="ascii").strip()
    files = prepare(args.directory, version, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), args.signed)
    if args.publish:
        publish(version, *files)
    else:
        print(files[2])
