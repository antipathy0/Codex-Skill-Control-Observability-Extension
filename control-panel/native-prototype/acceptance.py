"""Exercise the native toolbar against disposable local projects in the enrolled profile."""

from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from queue import Empty
from secrets import token_hex
from threading import Thread
from time import monotonic, sleep, time
from urllib.parse import urlsplit

from catalog import path_key
from native_panel import NativePanel, THREAD_ID
from runtime import AppServer, Blocked


SKILL = "personal-skills-compatibility-check"
PROMPT = "Return only the verification code from the selected test Skill. Do not use tools."
SEED = "Personal Skills local compatibility fixture."
SEED_MODEL = "gpt-5"


class SeedResponse(BaseHTTPRequestHandler):
    """Supply local history for two saved chats before any live message is sent."""

    def log_message(self, *_):
        pass

    def do_POST(self):
        if urlsplit(self.path).path not in ("/v1/responses", "/v1/codex/responses"):
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        if not 0 < length <= 2_000_000:
            self.send_error(413)
            return
        self.rfile.read(length)
        suffix = token_hex(8)
        item = {"id": f"msg_{suffix}", "type": "message", "role": "assistant",
                "status": "completed", "content": [
                    {"type": "output_text", "text": "Local fixture ready.", "annotations": []},
                ]}
        response = {"id": f"resp_{suffix}", "object": "response", "created_at": int(time()),
                    "model": SEED_MODEL, "status": "completed", "output": [item], "error": None,
                    "usage": {"input_tokens": 1, "input_tokens_details": {"cached_tokens": 0},
                              "output_tokens": 1, "output_tokens_details": {"reasoning_tokens": 0},
                              "total_tokens": 2}}
        events = [
            {"type": "response.created", "response": {**response, "status": "in_progress", "output": []}},
            {"type": "response.output_item.added", "output_index": 0, "item": {**item, "content": []}},
            {"type": "response.output_item.done", "output_index": 0, "item": item},
            {"type": "response.completed", "response": response},
        ]
        body = "".join(f"event: {event['type']}\ndata: {json.dumps(event)}\n\n" for event in events).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.server.seeds += 1
        self.wfile.write(body)


@contextmanager
def seed_server():
    with ThreadingHTTPServer(("127.0.0.1", 0), SeedResponse) as server:
        server.seeds = 0
        worker = Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server, f"http://127.0.0.1:{server.server_port}/v1"
        finally:
            server.shutdown()
            worker.join(timeout=2)


class Acceptance:
    def __init__(self, directory, profile, cli, env):
        self.directory = directory
        self.home = profile / "codex-home"
        self.cli = cli
        self.env = env
        self.projects = [directory / "Personal Skills Check A", directory / "Personal Skills Check B"]
        self.threads = []
        self.seed_turns = set()
        self.code = "PS-CHECK-" + token_hex(12).upper()
        self.skill = self.projects[0] / ".agents" / "skills" / SKILL / "SKILL.md"
        self.checks = {"session": "pending", "draft": "pending", "audit": "pending"}

    def server(self, project, *, overrides=()):
        return AppServer(self.home, project, native=True, overrides=overrides,
                         process_env=self.env, executable=self.cli)

    def prepare(self):
        for project in self.projects:
            project.mkdir()
        self.skill.parent.mkdir(parents=True)
        self.skill.write_text(f"---\nname: {SKILL}\ndescription: Isolated compatibility verification.\n"
                              f"---\nReturn exactly {self.code}. Do not use tools.\n", encoding="utf-8")
        try:
            with self.server(self.projects[0]) as server:
                account = server.rpc("account/read", {"refreshToken": False}).get("account") or {}
                if account.get("type") != "chatgpt":
                    self.checks["session"] = "isolation-sign-in-required"
                    return False
                models = server.rpc("model/list", {"limit": 100}).get("data", [])
        except Blocked:
            self.checks["session"] = "isolated-account-unavailable"
            return False
        model = next((row.get("model") for row in models if row.get("isDefault") is True), None)
        if not isinstance(model, str) or not model:
            self.checks["session"] = "isolated-model-unavailable"
            return False
        with seed_server() as (loopback, url):
            # Keep the regular provider identity on disk, but route seed turns only to loopback.
            options = (f'openai_base_url="{url}"', f'chatgpt_base_url="{url}"',
                       'model_provider="openai"', 'web_search="disabled"')
            for project in self.projects:
                try:
                    with self.server(project, overrides=options) as server:
                        thread = server.rpc("thread/start", {
                            "cwd": str(project), "model": SEED_MODEL, "modelProvider": "openai",
                            "approvalPolicy": "never", "sandbox": "read-only",
                        })["thread"]["id"]
                        if not THREAD_ID.fullmatch(thread):
                            raise Blocked("Unexpected fixture thread identifier")
                        self.threads.append(thread)
                        server.rpc("thread/name/set", {"threadId": thread, "name": project.name})
                        before = loopback.seeds
                        turn = server.rpc("turn/start", {"threadId": thread, "input": [
                            {"type": "text", "text": SEED},
                        ]})["turn"]["id"]
                        deadline = monotonic() + 30
                        while True:
                            message = server.receive(deadline)
                            finished = (message.get("params") or {}).get("turn", {})
                            if message.get("method") == "turn/completed" and finished.get("id") == turn:
                                if finished.get("status") != "completed" or loopback.seeds != before + 1:
                                    self.checks["seedResponseReceived"] = loopback.seeds > before
                                    self.checks["seedTurnCompleted"] = finished.get("status") == "completed"
                                    raise Blocked("Loopback fixture did not complete")
                                self.seed_turns.add(turn)
                                break
                except Blocked:
                    self.checks["session"] = "fixture-history-unavailable"
                    return False
        if not self.set_live_model(model):
            self.checks["session"] = "fixture-settings-unavailable"
            return False
        return True

    def set_live_model(self, model):
        # Seed history uses a synthetic loopback model. Persist the enrolled account's actual default
        # on the test chat before the signed desktop opens it.
        thread = self.threads[0]
        try:
            with self.server(self.projects[0]) as server:
                resumed = server.rpc("thread/resume", {
                    "threadId": thread, "model": model, "approvalPolicy": "never", "sandbox": "read-only",
                })
                if resumed.get("model") != model:
                    return False
                server.rpc("thread/settings/update", {"threadId": thread, "model": model, "approvalPolicy": "never"})
        except Blocked:
            return False
        return True

    def archive(self):
        if self.threads:
            try:
                with self.server(self.projects[0]) as server:
                    for thread in self.threads:
                        server.rpc("thread/archive", {"threadId": thread})
            except (Blocked, OSError):
                pass

    def verify(self, evaluate, toolbar, events, allow_send, claim_send):
        panel = NativePanel(self.directory / "preferences", self.home, cli_executable=self.cli,
                            process_env=self.env, user_root=self.directory, name_references=True,
                            audit_enabled=events is not None)
        try:
            self.verify_panel(evaluate, toolbar, events, allow_send, claim_send, panel)
        finally:
            panel.close()

    def verify_panel(self, evaluate, toolbar, events, allow_send, claim_send, panel):
        bound = []
        for index in (0, 1, 0):
            thread = self.threads[index]
            if not self.bind(evaluate, toolbar, panel, thread, self.projects[index]):
                self.checks["session"] = "saved-chat-switch-unverified"
                self.checks["sessionsBound"] = len(bound)
                return
            bound.append(panel.context)
        if len({item[0] for item in bound}) != 3:
            self.checks["session"] = "scope-epoch-unverified"
            return
        self.checks.update(session="verified", projects=2, sessionTransitions=3)
        try:
            self.verify_draft(evaluate, toolbar, panel)
        except Blocked:
            self.checks["draft"] = "draft-unverified"
            return
        if self.checks["draft"] != "verified":
            return
        if not allow_send():
            self.checks["audit"] = "send-not-authorized"
            return
        if events is None:
            self.checks["audit"] = "collector-unavailable"
            return
        self.verify_audit(evaluate, toolbar, panel, events, claim_send)

    def bind(self, evaluate, toolbar, panel, thread, project):
        deadline = monotonic() + 12
        selected = False
        while monotonic() < deadline:
            message = toolbar("getRequest")
            context = message["context"]
            if context.get("thread") == thread:
                panel.observe(context)
                if panel.thread == thread and path_key(panel.project) == path_key(project):
                    current = panel.snapshot(message["owner"])
                    return bool(current["scope"] and toolbar("setView", current, None))
            elif not selected:
                selected = evaluate(select_chat(thread))
            sleep(0.25)
        return False

    def verify_draft(self, evaluate, toolbar, panel):
        message = toolbar("getRequest")
        current = panel.snapshot(message["owner"])
        matches = [item for item in current["skills"] if item["name"] == SKILL and item["discovery"] is True]
        if len(matches) != 1 or panel.enabled_skill_paths.get(SKILL) != {path_key(self.skill)}:
            self.checks["draft"] = "test-skill-not-discovered"
            return
        if not evaluate(editor_action("empty")) or not evaluate(select_skill()):
            self.checks["draft"] = "draft-control-unavailable"
            return
        message = toolbar("getRequest")
        expected = matches[0]["id"]
        request = message["request"] or {}
        if request.get("action") != "invoke" or request.get("id") != expected:
            self.checks["draft"] = "draft-request-unverified"
            return
        reply = panel.dispatch(message["context"], request)
        if reply.get("mentions") != [{"name": SKILL, "path": str(self.skill)}]:
            self.checks["draft"] = "draft-reference-unverified"
            return
        self.draft = reply["draft"].strip()
        inserted = toolbar("appendDraft", panel.context, reply["draft"], reply["mentions"], await_promise=True)
        self.checks["draftInsertionAccepted"] = inserted is True
        if not inserted or not evaluate(editor_action("matches", self.draft)):
            self.checks["draft"] = "draft-insertion-unverified"
            return
        self.checks.update(draft="verified", draftMode="name", draftSkillConfirmed=True)

    def verify_audit(self, evaluate, toolbar, panel, events, claim_send):
        context = toolbar("getRequest")["context"]
        if (panel.identify(context) != panel.context or panel.thread != self.threads[0]
                or not evaluate(editor_action("ready-to-send", self.draft))):
            self.checks["audit"] = "test-send-unavailable"
            return
        if not claim_send or not claim_send():
            self.checks["audit"] = "test-send-already-attempted"
            return
        if not evaluate(editor_action("send", self.draft)):
            self.checks["audit"] = "test-send-unavailable"
            return
        self.checks["messageSubmitted"] = True
        deadline = monotonic() + 55
        matched = set()
        body_turn = None
        tested_turn_failed = False
        try:
            with self.server(self.projects[0]) as server:
                while monotonic() < deadline:
                    try:
                        while True:
                            event = events.get_nowait()
                            if (event["conversation.id"] in panel.audit_ids and event["skill.name"] == SKILL
                                    and event["skill.invocation_type"] == "explicit"):
                                matched.add(event["turn.id"])
                    except Empty:
                        pass
                    if body_turn is None:
                        turns = server.rpc("thread/turns/list", {
                            "threadId": panel.thread, "itemsView": "full", "limit": 2, "sortDirection": "desc",
                        }).get("data", [])
                        for turn in turns:
                            if turn.get("id") in self.seed_turns:
                                continue
                            # The read-only App Server can see a partial rollout while the desktop
                            # still owns the turn. Wait for its completed reply before classifying it.
                            tested_turn_failed = (turn.get("status") in {"failed", "interrupted"}
                                                  and bool(turn.get("error")))
                            if turn.get("status") == "completed" and any(
                                item.get("type") == "agentMessage" and item.get("text", "").strip() == self.code
                                for item in turn.get("items", [])
                            ):
                                body_turn = turn["id"]
                                self.checks["skillBodyConfirmed"] = True
                    if body_turn in matched:
                        self.checks.update(audit="verified", skillBodyConfirmed=True, explicitSameTurn=True)
                        return
                    sleep(0.7)
        except Blocked:
            self.checks["audit"] = "test-turn-unreadable"
            return
        if body_turn:
            self.checks["audit"] = "explicit-event-unobserved"
        else:
            self.checks["audit"] = "test-turn-failed" if tested_turn_failed else "skill-body-unconfirmed"


def select_chat(thread):
    return f"""(() => {{
        const uuid = {json.dumps(thread)};
        const rows = [...document.querySelectorAll('[data-app-action-sidebar-thread-row]' +
            '[data-app-action-sidebar-thread-kind="local"][data-app-action-sidebar-thread-id]')].filter(row => {{
            const id = row.getAttribute('data-app-action-sidebar-thread-id').toLowerCase();
            return row.getClientRects().length && ['local:', 'local:local:', 'local:local-host:']
                .some(prefix => id === prefix + uuid);
        }});
        if (rows.length !== 1) return false;
        rows[0].click();
        return true;
    }})()"""


def select_skill():
    return f"""(() => {{
        const shadow = document.querySelector('[data-personal-skills-native-toolbar]')?.shadowRoot;
        const filter = shadow?.querySelector('input[type="search"]');
        if (!filter) return false;
        filter.value = {json.dumps(SKILL)};
        filter.dispatchEvent(new Event('input', {{bubbles: true}}));
        const rows = [...shadow.querySelectorAll('.skill-entry > .skill')].filter(row =>
            row.querySelector('.skill-title')?.textContent === filter.value);
        const button = rows.length === 1 && rows[0].querySelector('[aria-label="填入输入框"]');
        if (!button || button.disabled || !button.getClientRects().length) return false;
        button.click();
        return true;
    }})()"""


def editor_action(mode, draft=""):
    return fr"""(() => {{
        const mode = {json.dumps(mode)};
        const draft = {json.dumps(draft)};
        const prompt = {json.dumps(PROMPT)};
        const toolbar = document.querySelector('[data-personal-skills-native-toolbar]');
        const root = toolbar?.nextElementSibling;
        if (!root?.matches('[data-codex-composer-root]')) return false;
        const editors = [...root.querySelectorAll('[contenteditable="true"]')]
            .filter(node => node.getClientRects().length);
        if (editors.length !== 1) return false;
        const editor = editors[0];
        const normalized = text => text.replace(/\s+/g, ' ').trim();
        const actual = () => normalized(editor.innerText);
        if (mode === 'empty') return !actual();
        if (actual() !== normalized(draft)) return false;
        if (mode === 'matches') return true;
        const buttons = [...root.querySelectorAll('button')].filter(button =>
            button.getClientRects().length && (button.type === 'submit' ||
                ['send-button', 'composer-send-button'].includes(button.dataset.testid) ||
                /^(send|send message|send prompt|发送|发送消息)$/.test(
                    (button.getAttribute('aria-label') || button.getAttribute('title') || '').toLowerCase())));
        if (buttons.length !== 1 || buttons[0].disabled || buttons[0].getAttribute('aria-disabled') === 'true')
            return false;
        if (mode === 'ready-to-send') return true;
        editor.focus();
        const selection = window.getSelection();
        if (document.activeElement !== editor || !selection) return false;
        selection.collapse(editor, editor.childNodes.length);
        if (!document.execCommand('insertText', false, '\n\n' + prompt)
                || actual() !== normalized(draft + ' ' + prompt))
            return false;
        buttons[0].click();
        return true;
    }})()"""
