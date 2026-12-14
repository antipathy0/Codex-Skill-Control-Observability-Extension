"""Aggregate local Skill invocation evidence for the toolbar report."""

from collections import defaultdict
from datetime import date, datetime, timedelta
from hashlib import sha256

from catalog import path_key


PERIODS = (30, 0)  # 0 includes all retained events, even when their date is unknown.
RUNTIME_KINDS = ("explicit", "implicit")


def project_id(project):
    return sha256(path_key(project).encode("utf-8")).hexdigest()


def invocation_timestamp(row):
    try:
        nanos = int(row["time"])
        if nanos > 0:
            return datetime.fromtimestamp(nanos // 1_000_000_000)
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        pass
    return None


def summarize_usage(rows, *, days, project, chats, skill_lookup, today=None):
    today = today or date.today()
    start = today - timedelta(days=days - 1) if days else None
    calls = {}
    resolved = []
    observed_ids = defaultdict(set)
    for row in rows:
        kind, name = row.get("skill.invocation_type"), row.get("skill.name")
        conversation, turn = row.get("conversation.id"), row.get("turn.id")
        if kind not in RUNTIME_KINDS or not all(isinstance(v, str) and v for v in (name, conversation, turn)):
            continue
        known_thread, known_project = chats.get(conversation, (conversation, None))
        thread = row.get("thread.id") or known_thread
        project_key = row.get("project.id") or known_project
        if not isinstance(thread, str) or (project_key is not None and not isinstance(project_key, str)):
            continue
        if project and project_key != project:
            continue
        plugin = row.get("skill.plugin_id")
        plugin = plugin if isinstance(plugin, str) else ""
        identity = row.get("skill.id")
        if not isinstance(identity, str) or not identity:
            identity = skill_lookup(project_key, name, plugin)
        signature = (thread, turn, name.casefold(), plugin)
        if identity:
            observed_ids[signature].add(identity)
        resolved.append((row, signature, identity, kind, name, project_key))

    for row, signature, identity, kind, name, project_key in resolved:
        thread, turn, _, plugin = signature
        known = observed_ids.get(signature, ())
        if not identity:
            identity = next(iter(known)) if len(known) == 1 else (name.casefold(), plugin)
        stamp = invocation_timestamp(row)
        key = (thread, turn, identity)
        call = calls.setdefault(key, {"name": name, "plugin": plugin, "kind": kind,
                                      "time": stamp, "project": project_key})
        if kind == "explicit":
            call["kind"] = kind
        if stamp and (call["time"] is None or stamp < call["time"]):
            call["time"] = stamp
        call["plugin"] = call["plugin"] or plugin
        call["project"] = call["project"] or project_key

    ranking = {}
    undated = unattributed = 0
    for (_, _, identity), call in calls.items():
        stamp = call["time"]
        if stamp is None:
            undated += 1
            if start is not None:
                continue
        elif start is not None and not start <= stamp.date() <= today:
            continue
        skill = ranking.setdefault(identity, {"skill": call["name"], "plugin": call["plugin"],
                                              "manual": 0, "automatic": 0, "count": 0})
        skill["manual" if call["kind"] == "explicit" else "automatic"] += 1
        skill["count"] += 1
        unattributed += call["project"] is None

    skills = sorted(ranking.values(), key=lambda item: (-item["count"], item["skill"].casefold(), item["plugin"]))
    return {"days": days, "undated": undated, "unattributed": unattributed, "skills": skills}
