"""Build the per-user Windows x64 installer from an explicit source allowlist."""
import argparse
import os
from hashlib import sha256
from pathlib import Path
import shutil
import subprocess
from tempfile import TemporaryDirectory
from urllib.request import urlopen
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
DIST = ROOT / "dist"
PANEL = Path("control-panel")
NATIVE = PANEL / "native-prototype"
VERSION = (ROOT / "VERSION").read_text(encoding="ascii").strip()
PYTHON = ("python.zip", "https://www.python.org/ftp/python/3.14.7/python-3.14.7-embed-amd64.zip",
          "d297e5ff019966817ad8502465176139f2d3d840fa4ed84b13bed399a6ab1f15")
YAML = ("pyyaml.whl", "https://files.pythonhosted.org/packages/23/20/bb6982b26a40bb43951265ba29d4c246ef0ff59c9fdcdf0ed04e0687de4d/pyyaml-6.0.3-cp314-cp314-win_amd64.whl",
        "4a2e8cebe2ff6ab7d1050ecd59c25d4c8bd7e6f400f5f82b96557ac0abafd0ac")
BACKEND = "catalog.py client_view.py controller.py native.py native_panel.py runtime.py usage_report.py"
HOST = ("Launch.ps1 Get-HostPackage.ps1 StartupRecovery.ps1 Watch-CodexStartup.ps1 Settings.ps1 Updates.ps1 "
        "acceptance.py compatibility.json loader.py mount_state.py toolbar.js")
LAUNCHER = Path("dist/CodexSkillBar.exe")
POWERSHELL = ["powershell.exe", "-NoProfile", "-NonInteractive"]


def dependency(spec):
    name, url, expected = spec
    path = BUILD / name
    if not path.exists():
        with urlopen(url, timeout=120) as response:
            data = response.read()
        if sha256(data).hexdigest() != expected:
            raise RuntimeError(f"Unexpected download for {name}")
        path.write_bytes(data)
    if sha256(path.read_bytes()).hexdigest() != expected:
        raise RuntimeError(f"Invalid cache entry: {path}")
    return path


def prepare(payload, launcher):
    files = [Path("VERSION"), Path("docs/toolbar.png"), Path("LICENSE"), Path("README.md"), Path("COMPATIBILITY.md"), Path("CHANGELOG.md"), NATIVE / "README.md"]
    files += [PANEL / name for name in BACKEND.split()] + [NATIVE / name for name in HOST.split()]
    for relative in files + [LAUNCHER]:
        target = payload / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(launcher if relative == LAUNCHER else ROOT / relative, target)
    readme = payload / "README.md"
    readme.write_text(readme.read_text(encoding="utf-8").replace(
        "(packaging/README.md)", "(https://github.com/antipathy0/Codex-Skill-Control-Observability-Extension/tree/main/packaging)"),
        encoding="utf-8", newline="\n")
    runtime = payload / "runtime"
    for spec in (PYTHON, YAML):
        with ZipFile(dependency(spec)) as archive:
            archive.extractall(runtime)
    # Isolated mode ignores user site-packages, PYTHONPATH and the working directory.
    (runtime / "python314._pth").write_text(
        "python314.zip\n.\n../control-panel/native-prototype\n../control-panel\n", encoding="ascii")
    subprocess.run([runtime / "python.exe", "-B", "-X", "utf8", "-c",
                    "import yaml,loader,native_panel,acceptance,runtime,ctypes,sqlite3,sys;"
                    "assert sys.flags.isolated and yaml.__version__=='6.0.3';"
                    "assert loader.state_root().name=='SkillBar';"
                    "loader.mount_binding({'build':'0','fullName':'test'}, b'test')"],
                   cwd=payload, check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--iscc", type=Path, default=BUILD / "iscc" / "ISCC.exe")
    parser.add_argument("--signed-launcher", type=Path, help="Repack an already signed CodexSkillBar.exe")
    args = parser.parse_args()
    BUILD.mkdir(exist_ok=True)
    DIST.mkdir(exist_ok=True)
    launcher = ROOT / LAUNCHER
    if args.signed_launcher:
        launcher = args.signed_launcher.resolve(strict=True)
        if launcher.name != LAUNCHER.name:
            parser.error("Expected CodexSkillBar.exe")
    else:
        subprocess.run([*POWERSHELL, "-File", ROOT / NATIVE / "Build-Launcher.ps1"], check=True)
    verify = ("$file=Get-Item -LiteralPath $env:SKILLBAR_BINARY -ErrorAction Stop; "
              "if ($file.VersionInfo.ProductName -ne 'Codex Skill Bar' -or "
              f"$file.VersionInfo.FileVersion -ne '{VERSION}.0') {{ throw 'Wrong launcher version' }}")
    if args.signed_launcher:
        verify += "; if ((Get-AuthenticodeSignature -LiteralPath $file.FullName).Status -ne 'Valid') { throw 'Invalid signature' }"
    subprocess.run([*POWERSHELL, "-Command", verify], check=True,
                   env={**os.environ, "SKILLBAR_BINARY": str(launcher)})
    with TemporaryDirectory(dir=BUILD) as tmp:
        payload = Path(tmp) / "app"
        prepare(payload, launcher)
        subprocess.run([args.iscc.resolve(strict=True), "/Qp", f"/DProductVersion={VERSION}",
                        f"/DPayload={payload}", f"/O{DIST}", ROOT / "packaging" / "SkillBar.iss"], check=True)
    setup = DIST / f"CodexSkillBar-{VERSION}-windows-x64-setup.exe"
    checksum = f"{sha256(setup.read_bytes()).hexdigest()}  {setup.name}\n"
    setup.with_suffix(".exe.sha256").write_text(checksum, encoding="ascii", newline="\n")
    print(checksum)


if __name__ == "__main__":
    main()
