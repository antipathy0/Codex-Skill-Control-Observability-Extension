(() => {
  "use strict";
  const host = window.chrome?.webview;
  const id = (name) => document.getElementById(name);
  if (!host) { id("status").textContent = "请通过本地工作台启动器打开。"; return; }
  const categories = [["Learning", "学习"], ["Development", "开发"], ["Research", "研究"],
    ["Office", "办公"], ["Design", "设计"], ["Management", "管理"]];
  const policies = { auto: "自动", manual: "仅手动", off: "禁用" };
  let view = null;
  let activePanel = null;
  let busy = false;
  let passive = false;
  let category = "Learning";
  let query = "";
  let detailed = null;

  function text(tag, value = "", className = "") {
    const element = document.createElement(tag);
    element.textContent = value;
    if (className) element.className = className;
    return element;
  }

  function send(op, value = {}, quiet = false) {
    if (busy) return;
    busy = true;
    passive = quiet;
    if (!quiet) id("status").textContent = "正在处理…";
    host.postMessage({ op, scope: view?.scope, ...value });
  }

  function choice(values, selected, label) {
    const select = text("select");
    select.setAttribute("aria-label", label);
    for (const [key, name] of values) {
      const opt = text("option", name);
      opt.value = key;
      select.append(opt);
    }
    select.value = selected;
    return select;
  }

  function button(name, action, events) {
    const item = text("button", name);
    item.type = "button";
    item.addEventListener("click", action, { signal: events.signal });
    return item;
  }

  function toolbar(revision) {
    const element = text("div");
    element.setAttribute("data-personal-skills-fixture-toolbar", String(revision));
    const shadow = element.attachShadow({ mode: "open" });
    const events = new AbortController();
    const style = text("style", `
      :host{display:block;color:#172d26}
      *{box-sizing:border-box}
      section{border:1px solid #bdd0c2;background:#eaf2eb;border-radius:11px;padding:12px}
      .row{display:flex;gap:7px;align-items:center;flex-wrap:wrap}
      button,input,select{font:inherit;color:inherit;background:#fff;border:1px solid #c2d2c6;border-radius:6px;padding:5px 8px}
      button:not(:disabled){cursor:pointer}button[aria-pressed=true]{background:#cde5d4;border-color:#5e8e72}
      button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:2px solid #207055;outline-offset:1px}
      nav{display:grid;grid-template-columns:repeat(auto-fit,minmax(70px,1fr));gap:6px;margin:7px 0}
      .query{width:min(100%,370px);margin:4px 0}.meta{font-size:12px;color:#415c50}
      .list{max-height:min(170px,22vh);overflow:auto;margin:7px 0;background:white;border:1px solid #c6d8cb;border-radius:8px}
      .item{display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:start;gap:5px;padding:7px;border-bottom:1px solid #e1ebe4}
      .item:last-child{border-bottom:0}
      .item summary,.item label{overflow-wrap:anywhere}.item details{grid-column:1/-1}
      .item summary{cursor:pointer}.item p{margin:3px 0;white-space:pre-wrap;overflow-wrap:anywhere}
      .chips{display:flex;gap:5px;flex-wrap:wrap;padding:4px 0 8px}.chip{background:#d5eadb;padding:2px 7px;border-radius:12px;overflow-wrap:anywhere}
      .actions{margin-top:6px}.audit{margin-top:10px}.audit li{overflow-wrap:anywhere}
      .audit ul{max-height:148px;overflow:auto;padding-left:20px}.muted{color:#415c50}
      .primary{background:#20654e;color:white;border-color:#20654e}
    `);
    const section = text("section");
    section.setAttribute("aria-label", "Personal Skills 工具栏");
    const overview = text("strong", "技能分类");
    const nav = text("nav");
    nav.setAttribute("aria-label", "技能分类");
    for (const [key, name] of categories) {
      const tab = button(name, () => { category = key; query = ""; search.value = ""; renderList(); }, events);
      tab.dataset.category = key;
      tab.setAttribute("aria-label", `${name} ${key}`);
      nav.append(tab);
    }
    const search = text("input", "", "query");
    search.type = "search";
    search.value = query;
    search.placeholder = "跨分类搜索技能、来源或说明";
    search.setAttribute("aria-label", "搜索技能");
    const counts = text("div", "", "meta");
    const list = text("div", "", "list");
    const picks = text("div", "", "chips");
    const settings = text("div", "", "row");
    const actions = text("div", "", "row actions");
    const audit = text("details", "", "audit");
    const auditSummary = text("summary", "调用记录");
    const auditItems = text("div");
    const report = text("input");
    report.maxLength = 160;
    report.placeholder = "记录模型自报告的技能名";
    report.setAttribute("aria-label", "模型自报告");
    const auditControls = text("div", "", "row");
    auditControls.append(report, button("标记", () => { if (report.value.trim()) send("report", { value: report.value.trim() }); }, events),
      button("刷新记录", () => send("read"), events));
    audit.append(auditSummary, auditItems, auditControls);
    let rowEvents = null;
    let modeEvents = null;
    actions.append(button("核对 Codex 技能", () => send("refresh"), events),
      button("复制调用指令", () => send("copy"), events));
    const launch = button("启动新 Codex CLI 会话", () => send("launch"), events);
    launch.className = "primary";
    actions.append(launch, button("恢复本项目默认设置", () => send("reset"), events));
    section.append(overview, nav, search, counts, list, picks, settings, actions, audit);
    shadow.append(style, section);

    function renderList() {
      if (!view) return;
      const needle = query.trim().toLowerCase();
      for (const tab of nav.children) tab.setAttribute("aria-pressed", String(!needle && tab.dataset.category === category));
      const rows = view.skills.filter((row) => needle
        ? [row.name, row.description, row.origin, row.category].some((value) => value.toLowerCase().includes(needle))
        : row.category === category);
      const packaged = rows.filter((row) => row.association === "实际封装").length;
      counts.textContent = `${needle ? "搜索结果" : category} · ${rows.length} 项 · 实际封装 ${packaged} · 索引关联 ${rows.filter((row) => row.association === "索引关联").length}`;
      const position = list.scrollTop;
      rowEvents?.abort();
      rowEvents = new AbortController();
      list.replaceChildren();
      if (!rows.length) list.append(text("p", "没有匹配的技能。", "muted"));
      for (const row of rows) {
        const item = text("div", "", "item");
        const label = text("label");
        const input = text("input");
        input.type = "checkbox";
        input.checked = view.selected.includes(row.id);
        input.disabled = !row.available || row.policy === "off";
        input.addEventListener("change", () => send("select", { id: row.id, selected: input.checked }), { signal: rowEvents.signal });
        label.append(input, document.createTextNode(` ${row.name} · ${row.association}`));
        const policy = choice(Object.entries(policies), row.policy, `${row.name} 的项目偏好`);
        policy.disabled = !row.available;
        policy.addEventListener("change", () => send("policy", { id: row.id, value: policy.value }), { signal: rowEvents.signal });
        const detail = text("details");
        detail.open = detailed === row.id;
        detail.addEventListener("toggle", () => { if (detail.open) detailed = row.id; }, { signal: rowEvents.signal });
        const actual = row.checkedByCodex === null ? "未核对" : row.checkedByCodex ? "已启用" : "已禁用";
        detail.append(text("summary", "技能详情"), text("p", row.description), text("p", `来源　${row.origin}`),
          text("p", `默认策略　${policies[row.effective] ?? row.effective} · Codex 发现状态　${actual}`),
          text("p", `依赖　${row.dependencies.join("、") || "无声明"}`));
        if (row.duplicate) detail.append(text("p", row.duplicate));
        if (row.license) detail.append(text("p", `许可证　${row.license}`));
        item.append(label, policy, detail);
        list.append(item);
      }
      list.scrollTop = position;
    }

    function render() {
      if (!view) return;
      renderList();
      const selected = view.skills.filter((row) => view.selected.includes(row.id));
      picks.replaceChildren(text("span", `已选 ${selected.length}`));
      for (const row of selected) {
        const chip = text("button", row.name, "chip");
        chip.type = "button";
        chip.dataset.skillId = row.id;
        chip.setAttribute("aria-label", `移除 ${row.name}`);
        picks.append(chip);
      }
      const mode = choice([["smart", "智能"], ["specified", "指定"], ["isolated", "隔离"]], view.mode, "调用模式");
      const level = choice(["提示词级", "技能发现级", "运行环境级"].map((value) => [value, value]), view.requestedLevel, "隔离等级");
      modeEvents?.abort();
      modeEvents = new AbortController();
      mode.addEventListener("change", () => send("mode", { value: mode.value }), { signal: modeEvents.signal });
      level.addEventListener("change", () => send("level", { value: level.value }), { signal: modeEvents.signal });
      settings.replaceChildren(text("span", "调用模式"), mode);
      if (view.mode === "isolated") settings.append(level);
      settings.append(text("span", `实际状态　${view.activeLevel}`, "meta"));
      auditItems.replaceChildren(text("p", view.session ? "仅显示所选会话的运行事件。" : "未绑定会话，以下为本机历史。当前任务未观测。", "muted"));
      const history = text("ul");
      for (const event of view.audit) history.append(text("li", `${event.kind === "explicit" ? "显式调用" : "检测到隐式调用"} · ${event.skill} · ${event.turn}`));
      for (const name of view.reports) history.append(text("li", `模型自报告 · ${name}`));
      if (!history.childElementCount) history.append(text("li", "未观测到运行事件。"));
      auditItems.append(history);
      report.value = "";
    }

    search.addEventListener("input", () => { query = search.value; renderList(); }, { signal: events.signal });
    picks.addEventListener("click", (event) => {
      const skill = event.target.closest("button[data-skill-id]");
      if (skill) send("select", { id: skill.dataset.skillId, selected: false });
    }, { signal: events.signal });
    activePanel = { render };
    render();
    return { element, dispose() {
      events.abort();
      rowEvents?.abort();
      modeEvents?.abort();
      element.remove();
      activePanel = null;
    } };
  }

  const runtime = window.createPersonalSkillsFixtureRuntime(id("workspace"), (state) => {
    id("stop").disabled = state !== "mounted";
    if (state === "conflict" || state === "incompatible") id("status").textContent = "输入区冲突或宿主不兼容，工具栏已停用。";
  }, toolbar);
  id("reload").addEventListener("click", runtime.reload);
  id("stop").addEventListener("click", runtime.stop.bind(null, "stopped"));
  id("project-picker").addEventListener("click", () => send("pickProject"));
  id("load-sessions").addEventListener("click", () => send("sessions"));
  id("sessions").addEventListener("change", (event) => send(event.target.value ? "session" : "clearSession", { value: event.target.value }));
  id("workspace").addEventListener("submit", (event) => {
    event.preventDefault();
    id("echo").textContent = id("probe").value;
  });
  host.addEventListener("message", (event) => {
    busy = false;
    const quiet = passive;
    passive = false;
    const { error, view: next, copied, cancelled } = event.data;
    if (quiet && (!next || JSON.stringify(next) === JSON.stringify(view))) return;
    if (next) {
      if (view && next.projectPath !== view.projectPath) { detailed = null; category = "Learning"; }
      view = next;
      id("project").textContent = next.projectPath;
      const options = [["", "未绑定桌面会话"], ...next.sessions.map((session) => [session.id, session.name])];
      id("sessions").replaceChildren(...choice(options, view.session ?? "", "").children);
      id("sessions").value = view.session ?? "";
    }
    activePanel?.render();
    id("status").textContent = error ?? (cancelled ? "已取消。"
      : `${copied ? "已复制调用指令。 " : ""}${view?.skills.length ?? 0} 个技能入口 · ${view?.plugins ?? 0} 个插件版本 · ${view?.warnings ?? 0} 条扫描问题`);
  });
  runtime.start();
  send("read");
  window.setInterval(() => {
    const editor = activePanel ? document.activeElement?.shadowRoot?.activeElement : null;
    const focused = document.activeElement;
    if (view && document.visibilityState === "visible" &&
        !(document.hasFocus() && (editor?.matches("input,select") || focused?.matches("input,select")))) {
      send("read", {}, true);
    }
  }, 2500);
})();
