"""Local receipts for isolated mount checks. The project manifest takes precedence."""

from contextlib import contextmanager
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import stat
from tempfile import NamedTemporaryFile


SCHEMA = 1
CATEGORIES = ("Learning", "Development", "Research", "Office", "Design", "Management")
MOUNT_ONLY = {"mount": True, "session": False, "draft": False, "audit": False}
SEND_CONSENT = b"Personal Skills isolated Skill compatibility message v1\n"


def local_root():
    return Path.home() / ".personal-skills" / "NativeMount"


def identity(package, loader, toolbar):
    return {"schema": SCHEMA, "build": package["build"], "package": package["fullName"],
            "loaderSha256": sha256(loader).hexdigest(), "toolbarSha256": sha256(toolbar).hexdigest()}


def receipt_path(root, binding):
    if not re.fullmatch(r"\d+(?:\.\d+){3}", binding["build"]):
        raise ValueError("Windows 包构建号无效。")
    return root / (binding["build"] + ".json")


def directory_is_local(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return False
    if not stat.S_ISDIR(info.st_mode) or (
            getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError("自动验收目录须使用本机普通目录。")
    return True


def local_attempt(root, binding, *, ui_binding=None):
    if not directory_is_local(root.parent) or not directory_is_local(root):
        return None
    path = receipt_path(root, binding)
    try:
        note = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return None
    if not isinstance(note, dict):
        return None
    if note.get("identity") == binding:
        return note
    # A UI edit can reuse only the capabilities proved by this exact package.
    original = note.get("identity")
    if (ui_binding and note.get("uiBinding") == ui_binding and isinstance(original, dict)
            and all(original.get(key) == binding[key] for key in ("schema", "build", "package"))
            and note.get("registered") is True and mount_passed(note.get("evidence"))):
        return note
    return None


def mount_passed(evidence):
    return (
        isinstance(evidence, dict)
        and evidence.get("state") == "mounted"
        and evidence.get("mainWindow") is True
        and evidence.get("isolatedProcess") is True
        and evidence.get("visibleComposerRoots") == 1
        and evidence.get("aboveComposer") is True
        and evidence.get("removed") is True
        and evidence.get("mountChecks") == {
            "categories": list(CATEGORIES), "hitTargets": True,
            "search": True, "collapsedLists": True, "singleMount": True,
        }
    )


def acceptance_capabilities(evidence):
    features = MOUNT_ONLY.copy()
    checks = evidence.get("acceptance")
    if not isinstance(checks, dict):
        return features
    features["session"] = (checks.get("session") == "verified" and checks.get("projects") == 2
                           and checks.get("sessionTransitions") == 3)
    features["draft"] = (features["session"] and checks.get("draft") == "verified"
                         and checks.get("draftMode") == "name" and checks.get("draftSkillConfirmed") is True)
    features["audit"] = (features["draft"] and checks.get("audit") == "verified"
                         and checks.get("messageSubmitted") is True and checks.get("skillBodyConfirmed") is True
                         and checks.get("explicitSameTurn") is True)
    if features["draft"]:
        features["nameDraft"] = True
    return features


def test_message_allowed(root):
    try:
        return (root / "allow-compatibility-test-message").read_bytes() == SEND_CONSENT
    except OSError:
        return False


def allow_test_message(root):
    path = root / "allow-compatibility-test-message"
    try:
        with path.open("xb") as stream:
            stream.write(SEND_CONSENT)
    except FileExistsError:
        if not test_message_allowed(root):
            raise ValueError("隔离测试消息授权文件无效。")


def claim_test_message(root, binding, *, explicit_retry=False):
    if not test_message_allowed(root):
        return False
    package = sha256(binding["package"].encode("utf-8")).hexdigest()
    try:
        with (root / f"test-message-{package}.attempt").open("x", encoding="utf-8") as stream:
            stream.write(binding["build"] + "\n")
    except FileExistsError:
        return explicit_retry
    return True


def ready(root):
    return directory_is_local(root.parent) and directory_is_local(root) and (root / "ready").is_file()


def save_attempt(root, binding, evidence, *, register, ui_binding=None):
    passed = mount_passed(evidence)
    record = {"identity": binding, "at": datetime.now(timezone.utc).isoformat(),
              "registered": bool(register and passed), "evidence": evidence}
    if record["registered"] and ui_binding:
        record["uiBinding"] = ui_binding
    path = receipt_path(root, binding)
    with NamedTemporaryFile(dir=root, prefix=".receipt-", suffix=".tmp", delete=False) as stream:
        temp = Path(stream.name)
        stream.write(json.dumps(record, ensure_ascii=False, indent=2).encode("utf-8"))
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)
    if passed:
        (root / "ready").touch(exist_ok=True)
    return record


def ensure_local_root(root):
    for directory in (root.parent, root):
        if not directory_is_local(directory):
            directory.mkdir(exist_ok=True)
        directory_is_local(directory)


@contextmanager
def isolated_profile(root):
    import msvcrt

    ensure_local_root(root)
    with (root / "profile.lock").open("a+b") as lock:
        lock.seek(0)
        try:
            msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
        except OSError as exc:
            raise ValueError("隔离验收已在运行。") from exc
        try:
            for name in ("profile", "codex-home"):
                path = root / name
                if not directory_is_local(path):
                    path.mkdir()
            yield root
        finally:
            lock.seek(0)
            msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
