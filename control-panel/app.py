"""Windows desktop window for the Personal Skills local marketplace."""

import argparse
from collections import Counter
from pathlib import Path
import queue
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from catalog import CATEGORIES, MARKET_ROOT, POLICIES, scan
from controller import Preferences, run_task
from floating import Hotkey
from native import apply_global, invocation, project_cli_flags, snapshot_discovery, watch_session
from runtime import Blocked


MODES = {
    "smart": ("智能", "由 Codex 在当前自动候选中选择。"),
    "specified": ("指定", "生成已选技能的显式引用。其他自动候选仍可参与。"),
    "isolated": ("隔离", "选择本次会话的限制级别。"),
}
LEVELS = {"提示词级": "prompt", "技能发现级": "discovery", "运行环境级": "runtime"}
CATEGORY_LABELS = dict(zip(CATEGORIES, ("学习", "开发", "研究", "办公", "设计", "管理")))
BG, PAPER, INK, MUTE, GREEN, GREEN_LIGHT = "#f3f5f1", "#ffffff", "#172726", "#4e625c", "#176653", "#dceee5"


class Panel:
    def __init__(self, window, preferences, default_project):
        self.window, self.preferences = window, preferences
        self.events = queue.Queue()
        self.current = {}
        workspace = preferences.data.get("toolbar", {})
        self.bound_project = Path(workspace.get("project") or default_project).expanduser().resolve()
        profile = preferences.project_profile(self.bound_project)
        self.checked = dict(profile.get("selected", {}))
        self.categories = {}
        self.rows, self.plugins, self.scan_errors = [], [], []
        self.category = profile.get("category", "Development")
        if self.category not in CATEGORIES:
            self.category = "Development"
        self.task = None
        self.closing = False
        self.cancelled = threading.Event()
        self.query = tk.StringVar()
        self.source = tk.StringVar(value="全部来源")
        self.project = tk.StringVar(value=str(self.bound_project))
        self.mode = tk.StringVar(value=profile.get("mode", "smart"))
        if self.mode.get() not in MODES:
            self.mode.set("smart")
        self.level = tk.StringVar(value=profile.get("level", "提示词级"))
        if self.level.get() not in LEVELS:
            self.level.set("提示词级")
        self.actual_level = tk.StringVar(value="实际隔离：未启动")
        self.topmost = bool(workspace.get("topmost", True))
        self.expanded = not bool(workspace.get("collapsed", True))
        self.size = [max(610, int(workspace.get("width", 670))), max(635, int(workspace.get("height", 770)))]
        self.position = [int(workspace.get("x", 36)), int(workspace.get("y", 140))]
        self.drag_start = None
        self.dragged = False
        self.hotkey_label = tk.StringVar(value="Ctrl+Alt+K")
        self.hotkey_ready = False
        self.observer = None
        self.self_reports = []
        self.unobserved = "尚未从此面板复制或启动调用"
        self.observer_stop = threading.Event()
        self.observe = tk.BooleanVar(value=bool(workspace.get("observe", False)))
        self.native_busy = False
        self.provider = tk.StringVar(value=preferences.data.get("provider", "http://127.0.0.1:11434/v1"))
        self.model = tk.StringVar(value=preferences.data.get("model", ""))
        self.image = tk.StringVar(value=preferences.data.get("image", ""))
        self.count = tk.StringVar()
        self.selected_count = tk.StringVar()
        self.status = tk.StringVar(value="就绪")
        self.mode_note = tk.StringVar()
        self.policy = tk.StringVar()
        self.selection_info = tk.StringVar()
        self.running_ids = tk.StringVar(value="尚无任务")
        window.title("Skill Control Panel · Personal Skills")
        window.overrideredirect(True)
        window.attributes("-topmost", self.topmost)
        window.configure(background=BG)
        self.styles()
        self.build()
        self.refresh()
        self.show_mode()
        self.apply_layout()
        self.query.trace_add("write", lambda *_: self.render())
        self.drain_callback = window.after(120, self.drain)
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.bind("<Escape>", lambda _: self.expand(False))
        self.hotkey = Hotkey(self.events)

    def styles(self):
        style = ttk.Style(self.window)
        style.theme_use("clam")
        style.configure(".", font=("Microsoft YaHei UI", 10), foreground=INK, background=BG)
        style.configure("TFrame", background=BG)
        style.configure("Card.TFrame", background=PAPER)
        style.configure("Card.TLabel", background=PAPER, foreground=INK)
        style.configure("H2.Card.TLabel", background=PAPER, font=("Microsoft YaHei UI", 13, "bold"))
        style.configure("Muted.Card.TLabel", background=PAPER, foreground=MUTE)
        style.configure("TButton", padding=(9, 6))
        style.configure("Category.TButton", padding=(7, 6), background=PAPER)
        style.configure("Active.Category.TButton", background=GREEN_LIGHT, foreground=GREEN)
        style.map("Category.TButton", background=[("active", GREEN_LIGHT)])
        style.configure("Run.TButton", background=GREEN, foreground=PAPER, padding=8)
        style.map("Run.TButton", background=[("active", "#104d40"), ("disabled", "#9aa9a2")])
        style.configure("Treeview", background=PAPER, fieldbackground=PAPER, rowheight=30,
                        borderwidth=0, font=("Microsoft YaHei UI", 10))
        style.configure("Treeview.Heading", background="#e9efeb", font=("Microsoft YaHei UI", 10, "bold"))
        style.map("Treeview", background=[("selected", GREEN_LIGHT)], foreground=[("selected", INK)])

    def label(self, parent, text=None, **kwargs):
        return ttk.Label(parent, text=text, style="Card.TLabel", **kwargs)

    def section(self, parent, name):
        ttk.Label(parent, text=name, style="H2.Card.TLabel").pack(anchor="w", pady=(0, 7))

    def build(self):
        self.shell = tk.Frame(self.window, background=PAPER, highlightthickness=1, highlightbackground="#becdc4")
        self.shell.pack(fill="both", expand=True)
        self.header = tk.Frame(self.shell, background="#112f2a", padx=10, pady=4)
        label = tk.Label(self.header, text="⠿  Personal Skills", background="#112f2a", foreground=PAPER,
                         font=("Segoe UI", 12, "bold"), cursor="fleur")
        label.pack(side="left")
        self.bind_drag(self.header)
        self.bind_drag(label)
        self.pin = ttk.Button(self.header, text="取消置顶" if self.topmost else "置顶", command=self.toggle_pin)
        self.pin.pack(side="right", padx=(5, 0))
        ttk.Button(self.header, text="折叠", command=lambda: self.expand(False)).pack(side="right")
        ttk.Button(self.header, text="隐藏", command=self.toggle_visibility).pack(side="right", padx=(0, 5))
        self.nav = ttk.Frame(self.shell, padding=(3, 3), style="Card.TFrame")
        self.category_icons = {}
        self.menu = tk.Menu(self.window, tearoff=False)
        self.menu.add_command(label="展开 / 折叠", command=lambda: self.expand(not self.expanded))
        self.menu.add_command(label="切换置顶", command=self.toggle_pin)
        self.menu.add_command(label="隐藏窗口", command=self.toggle_visibility)
        self.menu.add_command(label="退出工具栏", command=self.close)
        for index, (name, zh) in enumerate(CATEGORIES.items()):
            self.nav.columnconfigure(index, weight=1, uniform="category")
            file = MARKET_ROOT / "plugins" / f"personal-{name.lower()}" / "assets" / "icon.png"
            try:
                self.category_icons[name] = tk.PhotoImage(file=str(file)).subsample(5)
            except tk.TclError:
                pass
            button = ttk.Button(self.nav, text=zh, style="Category.TButton", compound="left",
                                image=self.category_icons.get(name, ""), command=lambda value=name: self.set_category(value))
            button.grid(row=0, column=index, sticky="ew", padx=1)
            self.bind_drag(button, collapse_only=True)
            button.bind("<Button-3>", lambda e: self.menu.tk_popup(e.x_root, e.y_root))
            self.categories[name] = button
        self.content = ttk.Frame(self.shell, padding=(9, 5, 9, 3), style="Card.TFrame")
        content = self.content
        toolbar = ttk.Frame(content)
        toolbar.pack(fill="x", pady=(0, 5))
        ttk.Label(toolbar, text="项目").pack(side="left")
        project_entry = ttk.Entry(toolbar, textvariable=self.project)
        project_entry.pack(side="left", fill="x", expand=True, padx=7)
        project_entry.bind("<Return>", lambda _: self.refresh())
        ttk.Button(toolbar, text="选目录", command=self.browse).pack(side="left")
        ttk.Button(toolbar, text="重新扫描", command=self.refresh).pack(side="left", padx=5)
        ttk.Button(toolbar, text="插件与扫描详情", command=self.about_scan).pack(side="left")
        listings = ttk.Frame(content, style="Card.TFrame")
        listings.pack(fill="both", expand=True)
        self.build_catalog(listings)
        self.build_task(content)
        bottom = ttk.Frame(content)
        bottom.pack(fill="x")
        ttk.Label(bottom, textvariable=self.status, wraplength=505).pack(side="left", fill="x", expand=True)
        ttk.Label(bottom, textvariable=self.hotkey_label).pack(side="left", padx=4)
        grip = ttk.Label(bottom, text="◢", cursor="size_nw_se")
        grip.pack(side="right")
        grip.bind("<Button-1>", self.begin_resize)
        grip.bind("<B1-Motion>", self.resize)
        grip.bind("<ButtonRelease-1>", lambda _: self.save_toolbar())

    def save_toolbar(self):
        x, y = self.position
        width, height = self.size
        scope = {"mode": self.mode.get(), "level": self.level.get(), "category": self.category,
                 "selected": dict(self.checked)}
        self.preferences.project_profile(self.bound_project).update(scope)
        self.preferences.data["toolbar"] = {
            "position": [x, y], "x": x, "y": y, "width": width, "height": height,
            **scope, "collapsed": not self.expanded, "topmost": self.topmost,
            "project": str(self.bound_project), "observe": self.observe.get(),
        }
        self.preferences.save()

    def apply_layout(self):
        self.header.pack_forget()
        self.nav.pack_forget()
        self.content.pack_forget()
        if self.expanded:
            self.header.pack(fill="x")
        self.nav.pack(fill="x")
        if self.expanded:
            self.content.pack(fill="both", expand=True)
        for name, button in self.categories.items():
            button.configure(text=CATEGORY_LABELS[name] if self.expanded or name not in self.category_icons else "",
                             width=9 if self.expanded else 3)
        self.geometry()

    def geometry(self):
        screen_w, screen_h = self.window.winfo_screenwidth(), self.window.winfo_screenheight()
        width, height = self.size if self.expanded else (258, 43)
        width, height = min(width, screen_w), min(height, screen_h - 45)
        x = min(max(0, self.position[0]), max(0, screen_w - width))
        y = min(max(0, self.position[1]), max(0, screen_h - height - 35))
        self.position = [x, y]
        self.window.geometry(f"{width}x{height}+{x}+{y}")

    def expand(self, expanded):
        self.expanded = expanded
        self.apply_layout()
        self.save_toolbar()

    def toggle_pin(self):
        self.topmost = not self.topmost
        self.window.attributes("-topmost", self.topmost)
        self.pin.configure(text="取消置顶" if self.topmost else "置顶")
        self.save_toolbar()

    def toggle_visibility(self):
        if self.window.state() == "withdrawn":
            self.window.deiconify()
            self.window.lift()
            self.window.focus_force()
        else:
            if not self.hotkey_ready:
                self.status.set("快捷键尚未注册，隐藏前请确认可用的唤出快捷键。")
                return
            self.save_toolbar()
            self.window.withdraw()

    def bind_drag(self, widget, collapse_only=False):
        def begin(event):
            self.dragged = False
            if not (collapse_only and self.expanded):
                self.drag_start = (event.x_root, event.y_root, *self.position)

        def move(event):
            if self.drag_start:
                x, y, left, top = self.drag_start
                dx, dy = event.x_root - x, event.y_root - y
                if self.dragged or abs(dx) + abs(dy) >= 8:
                    self.dragged = True
                    self.position = [left + dx, top + dy]
                    self.geometry()

        def finish(_):
            self.drag_start = None
            if self.dragged:
                self.save_toolbar()
                self.window.after_idle(lambda: setattr(self, "dragged", False))
                return "break"

        widget.bind("<Button-1>", begin)
        widget.bind("<B1-Motion>", move)
        widget.bind("<ButtonRelease-1>", finish)

    def begin_resize(self, event):
        self.resize_start = (event.x_root, event.y_root, *self.size)

    def resize(self, event):
        x, y, width, height = self.resize_start
        self.size = [max(610, width + event.x_root - x), max(635, height + event.y_root - y)]
        self.geometry()

    def build_catalog(self, parent):
        bar = ttk.Frame(parent, style="Card.TFrame")
        bar.pack(fill="x")
        self.label(bar, "搜索").pack(side="left", padx=(0, 6))
        entry = ttk.Entry(bar, textvariable=self.query)
        entry.pack(side="left", fill="x", expand=True)
        combo = ttk.Combobox(bar, textvariable=self.source,
                             values=("全部来源", "实际封装", "索引关联", "扫描发现"),
                             state="readonly", width=11)
        combo.pack(side="left", padx=(7, 0))
        combo.bind("<<ComboboxSelected>>", lambda _: self.render())
        self.label(parent, textvariable=self.count).pack(anchor="w", pady=6)
        listings = ttk.Frame(parent, style="Card.TFrame")
        listings.pack(fill="both", expand=True)
        columns = ("check", "name", "association", "source", "state")
        self.table = ttk.Treeview(listings, columns=columns, show="headings", selectmode="browse", height=5)
        for column, title, width in zip(columns, ("选用", "Skill", "归属", "来源", "面板状态"),
                                       (47, 175, 79, 140, 95)):
            self.table.heading(column, text=title)
            self.table.column(column, width=width, minwidth=40, stretch=column in ("name", "source"))
        scrollbar = ttk.Scrollbar(listings, orient="vertical", command=self.table.yview)
        self.table.configure(yscrollcommand=scrollbar.set)
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        self.table.bind("<<TreeviewSelect>>", self.show_details)
        self.table.bind("<ButtonRelease-1>", self.click_selection)
        self.table.bind("<space>", self.toggle)
        choices = ttk.Frame(parent, style="Card.TFrame")
        choices.pack(fill="x", pady=(8, 4))
        ttk.Button(choices, text="选入 / 移除", command=self.toggle).pack(side="left")
        self.label(choices, "调用状态").pack(side="left", padx=(10, 6))
        self.policy_selector = ttk.Combobox(choices, textvariable=self.policy, width=12, state="disabled",
                                           values=tuple(POLICIES.values()))
        self.policy_selector.pack(side="left")
        self.policy_selector.bind("<<ComboboxSelected>>", self.change_policy)
        ttk.Button(choices, text="应用到 Codex…", command=self.native_policy).pack(side="right")
        self.details = self.text(parent, 4)
        self.details.pack(fill="x")

    def build_task(self, parent):
        ttk.Separator(parent).pack(fill="x", pady=6)
        modes = ttk.Frame(parent, style="Card.TFrame")
        modes.pack(fill="x")
        for key, (title, _) in MODES.items():
            ttk.Radiobutton(modes, text=title, variable=self.mode, value=key,
                            command=self.choose_mode).pack(side="left", padx=(0, 13))
        self.level_combo = ttk.Combobox(modes, textvariable=self.level, values=tuple(LEVELS), width=13,
                                       state="readonly")
        self.level_combo.pack(side="left", padx=(0, 10))
        self.level_combo.bind("<<ComboboxSelected>>", lambda _: self.choose_mode())
        self.label(modes, textvariable=self.actual_level).pack(side="right")
        self.label(parent, textvariable=self.mode_note, wraplength=570).pack(anchor="w", pady=(3, 5))
        self.label(parent, textvariable=self.selected_count).pack(anchor="w")
        selected = ttk.Frame(parent, style="Card.TFrame")
        selected.pack(fill="x", pady=(3, 7))
        self.picks = tk.Listbox(selected, height=2, relief="solid", borderwidth=1, background=PAPER, foreground=INK,
                                highlightthickness=0, selectbackground=GREEN_LIGHT, selectforeground=INK,
                                font=("Microsoft YaHei UI", 9), exportselection=False)
        self.picks.pack(side="left", fill="x", expand=True)
        ttk.Button(selected, text="移除所选", command=self.remove_pick).pack(side="right", padx=(7, 0))
        commands = ttk.Frame(parent, style="Card.TFrame")
        commands.pack(fill="x", pady=(0, 6))
        ttk.Button(commands, text="复制调用指令", command=self.copy_invocation).pack(side="left")
        self.native_button = ttk.Button(commands, text="在 Codex 中启动", style="Run.TButton", command=self.launch_native)
        self.native_button.pack(side="left", padx=5)
        ttk.Button(commands, text="调用记录", command=self.history).pack(side="right")
        ttk.Button(commands, text="高级…", command=self.advanced).pack(side="right", padx=5)

    def build_advanced(self, parent):
        self.label(parent, "可选的本地运行器与 Docker").pack(anchor="w")
        options = ttk.Frame(parent, style="Card.TFrame")
        options.pack(fill="x", pady=(4, 4))
        options.columnconfigure(1, weight=1)
        for index, (name, var) in enumerate((("模型 ID", self.model), ("回环地址", self.provider),
                                            ("隔离镜像", self.image))):
            self.label(options, name).grid(row=index, column=0, sticky="w", padx=(0, 7), pady=2)
            ttk.Entry(options, textvariable=var).grid(row=index, column=1, sticky="ew", pady=2)
        self.prompt = self.text(parent, 3, writable=True)
        self.prompt.pack(fill="x", pady=(0, 7))
        commands = ttk.Frame(parent, style="Card.TFrame")
        commands.pack(fill="x", pady=(0, 9))
        self.run_button = ttk.Button(commands, text="运行本地任务", style="Run.TButton", command=self.run)
        self.run_button.pack(side="left", fill="x", expand=True)
        self.cancel_button = ttk.Button(commands, text="取消", command=self.cancel, state="disabled")
        self.cancel_button.pack(side="left", padx=(6, 0))
        tabs = ttk.Notebook(parent)
        tabs.pack(fill="both", expand=True)
        audit_page = ttk.Frame(tabs, padding=7, style="Card.TFrame")
        reply_page = ttk.Frame(tabs, padding=7, style="Card.TFrame")
        tabs.add(audit_page, text="本次任务调用")
        tabs.add(reply_page, text="模型回复")
        self.label(audit_page, textvariable=self.running_ids, wraplength=400).pack(anchor="w")
        self.audit = self.text(audit_page, 5)
        self.audit.pack(fill="both", expand=True, pady=4)
        ttk.Button(audit_page, text="查看本地历史", command=self.history).pack(anchor="e")
        self.label(reply_page, "回复中关于 Skill 的声明属于模型自报告。", wraplength=390).pack(anchor="w")
        self.reply = self.text(reply_page, 5)
        self.reply.pack(fill="both", expand=True, pady=4)

    def text(self, parent, height, writable=False):
        return tk.Text(parent, height=height, wrap="word", relief="solid", borderwidth=1,
                       state="normal" if writable else "disabled", padx=7, pady=6,
                       background="#f8faf8", foreground=INK, font=("Microsoft YaHei UI", 10))

    def fill(self, widget, text, append=False):
        widget.configure(state="normal")
        if not append:
            widget.delete("1.0", "end")
        widget.insert("end", text)
        widget.see("end" if append else "1.0")
        widget.configure(state="disabled")

    def set_category(self, name):
        self.category = name
        self.query.set("")
        if not self.expanded:
            self.expand(True)
            self.window.focus_force()
        self.render()
        self.save_toolbar()

    def browse(self):
        value = filedialog.askdirectory(initialdir=self.project.get(), parent=self.window)
        if value:
            self.project.set(value)
            self.refresh()
            self.save_toolbar()

    def refresh(self):
        try:
            project = Path(self.project.get()).expanduser().resolve()
            if not self.project.get().strip() or not project.is_dir():
                self.status.set("请选择一个存在的项目目录。")
                return False
            if project != self.bound_project and (self.task or self.native_busy):
                self.status.set("请等当前操作完成后再切换项目。")
                return False
            self.rows, self.plugins, self.scan_errors = scan(project)
        except (OSError, ValueError) as error:
            self.status.set(f"扫描失败：{error}")
            return False
        if project != self.bound_project:
            self.save_toolbar()
            self.bound_project = project
            profile = self.preferences.project_profile(project)
            self.checked = dict(profile.get("selected", {}))
            category = profile.get("category")
            self.category = category if category in CATEGORIES else "Development"
            mode, level = profile.get("mode"), profile.get("level")
            self.mode.set(mode if mode in MODES else "smart")
            self.level.set(level if level in LEVELS else "提示词级")
            self.actual_level.set("实际隔离：未启动")
            self.query.set("")
            self.show_mode()
        all_rows = {row.key: row for row in self.rows}
        self.checked = {key: fingerprint for key, fingerprint in self.checked.items()
                        if key in all_rows and all_rows[key].fingerprint == fingerprint and
                        self.policy_for(all_rows[key]) != "off"}
        self.render()
        self.status.set(f"已读取 {len(self.rows)} 个入口、{len(self.plugins)} 个插件版本。"
                        f" 扫描问题 {len(self.scan_errors)} 条。")
        self.save_toolbar()
        return True

    def confirmed_project(self):
        try:
            if self.project.get().strip() and Path(self.project.get()).expanduser().resolve() == self.bound_project:
                return self.bound_project
        except (OSError, ValueError):
            pass
        self.status.set("项目目录已编辑。按回车或点「重新扫描」确认项目，再执行操作。")
        return None

    def policy_for(self, row):
        return self.preferences.policy(row, self.bound_project)

    def render(self):
        query = self.query.get().strip().casefold()
        source = self.source.get()
        focused = self.table.focus()
        old_row = self.current.get(focused)
        values = [row for row in self.rows if (source == "全部来源" or source == row.association) and (
            (query and any(query in str(value).casefold() for value in (
                row.name, row.description, row.origin, row.category, row.plugin))) or
            (not query and row.category == self.category))]
        self.table.delete(*self.table.get_children())
        self.current.clear()
        for i, row in enumerate(values):
            item = str(i)
            self.current[item] = row
            self.table.insert("", "end", iid=item, values=(
                "✓" if row.key in self.checked else "□", row.name + ("  ·  同名" if row.duplicate else ""),
                row.association, row.origin, POLICIES[self.policy_for(row)] if row.available else "不可用",
            ))
            if old_row and old_row.key == row.key:
                self.table.focus(item)
                self.table.selection_set(item)
        for name, button in self.categories.items():
            button.configure(style="Active.Category.TButton" if name == self.category else "Category.TButton")
        counts = Counter(row.association for row in values)
        unknown = sum(row.category == "未分类" for row in self.rows)
        self.count.set(f"{'所有分类' if query else self.category} · {len(values)} 项  "
                       f"实际封装 {counts['实际封装']} · 索引关联 {counts['索引关联']}  "
                       f"   未分类 {unknown} 项可搜索")
        self.pick_keys = list(self.checked)
        labels = {row.key: f"{row.name}  ·  {row.plugin or row.origin}" for row in self.rows}
        self.picks.delete(0, "end")
        for key in self.pick_keys:
            self.picks.insert("end", labels.get(key, key))
        self.selected_count.set(f"已选技能（{len(self.pick_keys)}）")
        self.show_details()

    def focused(self):
        return self.current.get(self.table.focus())

    def show_details(self, _=None):
        row = self.focused()
        self.policy_selector.configure(state="readonly" if row and row.available else "disabled")
        self.policy.set(POLICIES[self.policy_for(row)] if row else "")
        if not row:
            self.fill(self.details, "选择条目以查看描述、来源、路径、依赖和默认状态。")
            return
        parts = [row.description, f"来源　{row.origin}",
                 f"已安装入口　{row.plugin + ' · ' + row.version if row.plugin else '独立或系统'}",
                 f"路径　{row.path}", f"默认状态　{POLICIES[row.default]}（根据本地清单和配置）"]
        if row.license:
            parts.append(f"许可证　{row.license}")
        deps = row.dependency_notes + row.dependency_skills + row.relative
        if row.dependency_tools or row.bundle_tools:
            deps += ["MCP / 插件工具（当前运行器不连接）"]
        parts.append("已知依赖　" + ("、".join(map(str, dict.fromkeys(deps))) if deps else "未找到声明"))
        if row.duplicate or row.notes:
            parts.append(" ".join([row.duplicate, row.notes]).strip())
        self.fill(self.details, "\n".join(parts))

    def click_selection(self, event):
        if self.table.identify_column(event.x) == "#1" and self.table.identify_row(event.y):
            self.table.focus(self.table.identify_row(event.y))
            self.toggle()

    def toggle(self, _=None):
        row = self.focused()
        if not row or self.confirmed_project() is None:
            return
        if row.key in self.checked:
            self.checked.pop(row.key)
        elif row.available and self.policy_for(row) != "off":
            fingerprint = row.fingerprint
            if not fingerprint:
                self.status.set("无法校验这个技能目录。")
                return
            self.checked[row.key] = fingerprint
        else:
            self.status.set("该技能已禁用或当前入口不可用。")
        self.render()
        self.save_toolbar()

    def remove_pick(self):
        selection = self.picks.curselection()
        if selection:
            self.checked.pop(self.pick_keys[selection[0]], None)
            self.render()
            self.save_toolbar()

    def change_policy(self, _):
        if self.confirmed_project() is None:
            self.show_details()
            return
        if self.task is not None or self.native_busy:
            self.status.set("当前任务运行中，结束后可调整策略。")
            self.show_details()
            return
        row = self.focused()
        if row and row.available:
            policy = next(key for key, value in POLICIES.items() if value == self.policy.get())
            self.preferences.update_policy(row, policy, self.bound_project)
            if policy == "off":
                self.checked.pop(row.key, None)
            self.status.set("已保存面板偏好。Codex 的当前策略仍以实际配置和技能元数据为准。")
            self.render()
            self.save_toolbar()

    def show_mode(self):
        mode = self.mode.get()
        self.level_combo.configure(state="readonly" if mode == "isolated" else "disabled")
        notes = {
            "提示词级": "向 Codex 说明本次仅使用勾选项。Codex 的可用技能和权限保持原样。",
            "技能发现级": "新 CLI 会话只发现勾选的 Skill，文件读取仍由原沙箱决定。",
            "运行环境级": "高级窗口的独立容器需通过目录、读取和运行环境预检。",
        }
        self.mode_note.set(notes[self.level.get()] if mode == "isolated" else MODES[mode][1])

    def choose_mode(self):
        self.actual_level.set("实际隔离：未启动")
        self.show_mode()
        self.save_toolbar()

    def copy_invocation(self, silent=False):
        if self.confirmed_project() is None:
            return False
        try:
            message = invocation(self.rows, self.checked, self.policy_for, self.mode.get(),
                                 LEVELS[self.level.get()])
        except Blocked as error:
            self.status.set(str(error))
            return False
        self.window.clipboard_clear()
        self.window.clipboard_append(message)
        self.unobserved = "已生成调用文本，当前桌面会话尚无运行记录"
        if not silent:
            if self.mode.get() == "isolated":
                self.actual_level.set("实际隔离：仅提示词")
            self.status.set("调用指令已复制，粘贴到现有 Codex 会话。该会话的执行暂未观测。")
        return True

    def launch_native(self):
        if self.native_busy or (self.observer and self.observer.is_alive()) or self.task:
            self.status.set("请等待当前操作或被观察的会话结束。")
            return
        project = self.confirmed_project()
        if project is None:
            return
        level = LEVELS[self.level.get()] if self.mode.get() == "isolated" else None
        if level == "runtime":
            self.advanced()
            self.status.set("运行环境级隔离在高级窗口执行。")
            return
        if level != "discovery" and not self.copy_invocation(silent=True):
            return
        if level == "discovery" and not self.checked:
            self.status.set("请至少勾选一个技能。")
            return
        selected = dict(self.checked)
        picked_rows = list(self.rows)
        rules = dict(self.preferences.project_profile(project).get("policies", {}))
        observe = self.observe.get()
        self.actual_level.set("实际隔离：正在预检" if level == "discovery" else "实际隔离：未启动")
        self.save_toolbar()
        self.native_busy = True
        self.native_button.state(["disabled"])
        self.status.set("正在读取原生 Codex 配置。" if level == "discovery" else "正在打开原生 Codex。")

        def worker():
            try:
                flags = (snapshot_discovery(project, selected, picked_rows) if level == "discovery"
                         else project_cli_flags(project, picked_rows, rules))

                def emit(kind, data):
                    if kind == "native_started":
                        self.events.put((kind, level))
                    else:
                        self.events.put((kind, data))

                watch_session(self.preferences, project, flags, emit, self.observer_stop, observe)
            except (OSError, ValueError, RuntimeError) as error:
                self.events.put(("native_error", str(error)))
            finally:
                self.events.put(("native_idle", None))

        self.observer = threading.Thread(target=worker, daemon=True)
        self.observer.start()

    def native_policy(self):
        row = self.focused()
        if not row or not row.available:
            self.status.set("请先选择一个磁盘上可用的技能入口。")
            return
        desired = self.policy_for(row)
        if desired != "off" and row.default != "off" and desired != row.default:
            self.status.set("自动与手动由技能元数据决定。当前偏好已保留，现有 Skill 文件保持原样。")
            return
        if desired != "off" and row.default == "off":
            msg = (f"启用 {row.name} 的具体路径？自动策略将按其原有元数据生效。"
                   "\n\n设置会写入 Codex 用户级技能规则，可以从高级窗口撤回。")
        elif desired == "off":
            msg = (f"禁用 {row.name} 的具体路径？同名技能有自己的路径。"
                   "\n\n设置会写入 Codex 用户级技能规则，可以从高级窗口撤回。")
        else:
            self.status.set("这一入口已经使用相同的 Codex 策略。")
            return
        if messagebox.askyesno("应用到 Codex", msg, parent=self.window):
            self.config_operation(row.path, desired != "off")

    def config_operation(self, path=None, enabled=None):
        if self.native_busy or self.task:
            self.status.set("请等待当前操作结束。")
            return
        project = self.confirmed_project()
        if project is None:
            return
        self.native_busy = True
        self.native_button.state(["disabled"])
        self.status.set("正在通过 Codex 配置接口应用更改。")

        def worker():
            try:
                apply_global(self.preferences, project, path, enabled)
                result = "Codex 已保存路径规则。已载入的桌面会话可能需要重新打开。"
                if path is None:
                    result = "已撤回面板写入的 Codex 路径规则。"
                self.events.put(("config_done", result))
            except (OSError, ValueError, RuntimeError) as error:
                self.events.put(("native_error", str(error)))
            finally:
                self.events.put(("native_idle", None))

        threading.Thread(target=worker, daemon=True).start()

    def advanced(self):
        if getattr(self, "advanced_window", None) and self.advanced_window.winfo_exists():
            self.advanced_window.deiconify()
            self.advanced_window.lift()
            return
        self.advanced_window = tk.Toplevel(self.window)
        self.advanced_window.title("Personal Skills · 高级")
        self.advanced_window.geometry("585x640")
        self.advanced_window.attributes("-topmost", self.topmost)
        self.advanced_window.protocol("WM_DELETE_WINDOW", self.advanced_window.withdraw)
        content = ttk.Frame(self.advanced_window, padding=12, style="Card.TFrame")
        content.pack(fill="both", expand=True)
        self.section(content, "Codex 配置与记录")
        ttk.Checkbutton(content, text="观测由面板启动的新 CLI 会话", variable=self.observe,
                        command=self.save_toolbar).pack(anchor="w")
        self.label(content, "桌面直接投递未通过本机验证。可复制调用指令，再在目标会话发送。",
                   wraplength=545).pack(anchor="w", pady=4)
        actions = ttk.Frame(content, style="Card.TFrame")
        actions.pack(fill="x", pady=(0, 9))
        ttk.Button(actions, text="撤回 Codex 路径规则", command=self.undo_native_policy).pack(side="left")
        ttk.Button(actions, text="恢复面板默认", command=self.reset).pack(side="left", padx=5)
        ttk.Separator(content).pack(fill="x", pady=8)
        self.build_advanced(content)

    def undo_native_policy(self):
        if not self.preferences.data.get("native_rules_undo"):
            self.status.set("面板没有待撤回的 Codex 路径规则。")
            return
        if messagebox.askyesno("恢复 Codex 路径规则", "撤回面板写入的技能启停规则？",
                               parent=self.advanced_window):
            self.config_operation()

    def report(self, title, lines):
        dialog = tk.Toplevel(self.window)
        dialog.title(title)
        dialog.geometry("760x460")
        dialog.attributes("-topmost", self.topmost)
        content = self.text(dialog, 16)
        content.pack(fill="both", expand=True, padx=10, pady=10)
        self.fill(content, "\n".join(lines))
        return dialog

    def about_scan(self):
        self.report("插件与扫描详情", [f"{plugin} · {version} · {state}" for plugin, version, state in self.plugins] +
                    ["", "扫描问题"] + (self.scan_errors or ["无"]))

    def history(self):
        rows = self.preferences.audit_rows()
        lines = ["显式调用与自动调用只在收到 Codex 运行事件后记录。",
                 f"未观测 · {self.unobserved}", ""]
        lines.extend([f"{row['skill.name']} · "
                      f"{'显式调用' if row['skill.invocation_type'] == 'explicit' else '自动调用 / 检测到隐式使用'}"
                      f" · {row['turn.id']}" for row in rows] or ["暂无已观测记录。"])
        lines.extend(["", "模型自报告 · 由你标记，未由运行事件证实"])
        lines.extend(self.self_reports or ["暂无标记。"])
        dialog = self.report("Skill 调用记录", lines)
        ttk.Button(dialog, text="标记模型自报告", command=lambda: self.mark_report(dialog)).pack(anchor="e",
                                                                                           padx=10, pady=(0, 9))

    def mark_report(self, dialog):
        value = simpledialog.askstring("模型自报告", "输入模型声称使用的 Skill 名称", parent=dialog)
        if value and value.strip():
            self.self_reports.append(value.strip()[:160])
            dialog.destroy()
            self.history()

    def run(self):
        if self.task is not None or self.native_busy:
            return
        project = self.confirmed_project()
        if project is None:
            return
        mode = self.mode.get()
        if mode == "isolated" and self.level.get() != "运行环境级":
            self.status.set("请在主窗口选「运行环境级」，再使用高级运行器。")
            return
        prompt = self.prompt.get("1.0", "end-1c")
        model, url, image = self.model.get().strip(), self.provider.get().strip().rstrip("/"), self.image.get().strip()
        if not prompt.strip() or not model:
            self.status.set("请填写本地模型 ID 和任务说明。")
            return
        if mode != "smart" and not self.checked:
            self.status.set("请先选择技能。")
            return
        self.preferences.data.update(model=model, provider=url, image=image)
        self.preferences.save()
        picks = dict(self.checked)
        self.running_ids.set("正在准备独立任务")
        self.fill(self.audit, "等待运行器事件。")
        self.fill(self.reply, "")
        self.cancelled = threading.Event()
        self.have_records = False
        self.run_button.state(["disabled"])
        self.cancel_button.state(["!disabled"])
        self.status.set("正在检查运行环境。")

        def execute():
            try:
                run_task(self.preferences, project, mode, picks, prompt, model, url, image,
                         lambda kind, data: self.events.put((kind, data)), self.cancelled, project_scope=project)
                self.events.put(("done", "任务已完成。"))
            except (Blocked, OSError, ValueError, RuntimeError) as error:
                self.events.put(("done", str(error)))
            except Exception as error:
                self.events.put(("done", f"任务异常：{type(error).__name__} · {error}"))

        self.task = threading.Thread(target=execute, daemon=True)
        self.task.start()

    def drain(self):
        self.drain_callback = None
        while not self.events.empty():
            kind, data = self.events.get()
            if kind == "status":
                self.status.set(data)
                if "Codex 已确认" in data and self.mode.get() == "isolated":
                    self.actual_level.set("实际隔离：运行环境级")
            elif kind == "hotkey":
                self.toggle_visibility()
            elif kind == "hotkey_status":
                self.hotkey_label.set(data)
                self.hotkey_ready = data.startswith("Ctrl+Alt")
            elif kind == "native_started":
                self.native_busy = False
                if data == "discovery":
                    self.actual_level.set("实际隔离：技能发现级")
                    self.unobserved = "已启动技能发现级会话，等待新的运行事件"
                    self.status.set("已打开 Codex，技能目录已按勾选验证。请在终端输入任务。")
                else:
                    self.actual_level.set("实际隔离：仅提示词" if data == "prompt" else "实际隔离：无")
                    self.status.set("已打开 Codex。调用指令已复制，可在终端粘贴后补充任务。")
            elif kind == "native_audit":
                self.status.set(f"已收到 {data['skill.name']} 的 Codex 调用事件。")
            elif kind == "native_note":
                self.status.set(data)
            elif kind == "config_done":
                self.refresh()
                self.status.set(data)
            elif kind == "native_error":
                self.actual_level.set("实际隔离：未启动")
                self.status.set(data)
            elif kind == "native_idle":
                self.native_busy = False
                self.native_button.state(["!disabled"])
            elif kind == "ids":
                self.running_ids.set(f"轮次 {data['turn']}")
            elif kind == "delta":
                self.fill(self.reply, data, append=True)
            elif kind == "audit":
                label = "显式注入" if data["skill.invocation_type"] == "explicit" else "检测到隐式使用"
                self.fill(self.audit, f"{data['skill.name']}  ·  {label}  ·  Codex 运行事件\n",
                          append=self.have_records)
                self.have_records = True
            elif kind == "done":
                self.task = None
                self.run_button.state(["!disabled"])
                self.cancel_button.state(["disabled"])
                self.status.set(data)
                if self.running_ids.get() == "正在准备独立任务":
                    self.running_ids.set("未启动 Codex 轮次")
                if not self.have_records:
                    self.fill(self.audit, "暂无可核验的 Skill 调用记录。")
                if self.closing:
                    self.finish_close()
                    return
        self.drain_callback = self.window.after(120, self.drain)

    def cancel(self):
        self.cancelled.set()
        self.status.set("正在取消任务。")

    def reset(self):
        if self.confirmed_project() is None:
            return
        if self.task is not None or self.native_busy:
            self.status.set("当前任务运行中，结束后可恢复设置。")
            return
        self.preferences.project_profile(self.bound_project).pop("policies", None)
        self.checked.clear()
        self.mode.set("smart")
        self.level.set("提示词级")
        self.actual_level.set("实际隔离：未启动")
        if hasattr(self, "prompt"):
            self.prompt.delete("1.0", "end")
        self.render()
        self.show_mode()
        self.save_toolbar()
        self.status.set("已恢复技能默认状态及任务选择。")

    def close(self):
        if self.task is None:
            self.finish_close()
        else:
            self.closing = True
            self.cancel()

    def finish_close(self):
        if self.drain_callback is not None:
            self.window.after_cancel(self.drain_callback)
            self.drain_callback = None
        self.save_toolbar()
        self.observer_stop.set()
        self.hotkey.close()
        self.window.destroy()


def main():
    parser = argparse.ArgumentParser(description="Personal Skills desktop control panel")
    parser.add_argument("--project", default=str(MARKET_ROOT))
    parser.add_argument("--state-dir", default=str(Path(__file__).resolve().parent / "data"))
    parser.add_argument("--scan", action="store_true", help="scan the real catalog without opening a window")
    arguments = parser.parse_args()
    project = Path(arguments.project).expanduser().resolve()
    if arguments.scan:
        rows, plugins, errors = scan(project)
        print(f"{len(rows)} skill entries, {len(plugins)} plugin versions, "
              f"{sum(row.association == '实际封装' for row in rows)} packaged entries, {len(errors)} warnings.")
        for warning in errors:
            print(warning)
        return
    window = tk.Tk()
    Panel(window, Preferences(Path(arguments.state_dir).expanduser().resolve()), project)
    window.mainloop()


if __name__ == "__main__":
    main()
