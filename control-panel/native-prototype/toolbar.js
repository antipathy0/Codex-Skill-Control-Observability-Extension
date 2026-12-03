(() => {
  "use strict";

  const marker = "data-personal-skills-native-toolbar";
  const stateKey = "__personalSkillsPrototype";
  const rootSelector = "[data-codex-composer-root]";
  const categories = [
    ["Learning", "学习"], ["Development", "开发"], ["Research", "研究"],
    ["Office", "办公"], ["Design", "设计"], ["Management", "管理"],
  ];

  const css = `
    :host {
      display: block;
      min-width: 0;
      margin-block-end: 8px;
      color-scheme: light dark;
      --panel-surface: var(--app-color-background-surface, light-dark(#f7f8fa, #202124));
      --panel-field: var(--app-color-background-elevated-secondary-opaque, light-dark(#fff, #303238));
      --panel-text: var(--color-text, light-dark(#202124, #f1f2f4));
      --panel-muted: var(--color-text-secondary, light-dark(#565c65, #c0c3cb));
      --panel-border: var(--color-border, light-dark(#d8dce3, #50525b));
      color: var(--panel-text);
    }
    :host-context(html[data-theme="light"]) { color-scheme: light }
    :host-context(html[data-theme="dark"]) { color-scheme: dark }
    section { background: var(--panel-surface); border-radius: 14px;
      border: 1px solid var(--panel-border); padding: 7px;
      font: 13px/1.4 system-ui, sans-serif }
    nav { display: grid; grid-template-columns: repeat(6, minmax(0, 1fr)); gap: 4px }
    button { min-width: 0; border: 1px solid transparent; border-radius: 8px; padding: 7px 0;
      background: transparent; color: inherit; font: inherit; white-space: nowrap; cursor: pointer }
    button:hover, button[aria-pressed="true"] { background: color-mix(in srgb, currentColor 10%, transparent) }
    button:focus-visible { outline: 2px solid var(--app-color-accent-blue, Highlight); outline-offset: -2px }
    .scope,.controls,.skill { display: flex; align-items: center; gap: 7px; flex-wrap: wrap }
    .scope { padding: 1px 5px; justify-content: space-between }
    .scope p,.status { margin: 2px 0; color: var(--panel-muted); font-size: 12px }
    details { padding: 3px 5px; font-size: 12px }
    summary { cursor: pointer }
    form { display: flex; flex-wrap: wrap; gap: 4px }
    .controls { padding: 5px 4px 0 }
    .controls button,.skill button,form button { border-color: var(--panel-border); padding: 3px 6px }
    select,input[type=search],form input { color: inherit; background: var(--panel-field); border: 1px solid var(--panel-border);
      border-radius: 6px; padding: 3px 5px; font: inherit }
    input[type=search] { width: min(100%, 230px) }
    input[type=search]::placeholder { color: var(--panel-muted); opacity: 1 }
    .skill { justify-content: space-between; padding: 4px 0; border-bottom: 1px solid var(--panel-border) }
    .skill label { flex: 1; min-width: 100px; overflow-wrap: anywhere }
    .skill small { color: var(--panel-muted) }
    button:disabled,select:disabled { opacity: .55; cursor: default }
    ul { margin: 6px 0 0; padding: 4px 22px; max-height: 108px; overflow: auto; overflow-wrap: anywhere }
  `;

  if (window.top !== window || location.href.split("#", 1)[0] !== "app://-/index.html") return { state: "wrong-window" };
  if (globalThis[stateKey]) return globalThis[stateKey].inspect();

  function visible(node) {
    const rectangle = node.getBoundingClientRect();
    return rectangle.width > 0 && rectangle.height > 0 && getComputedStyle(node).visibility === "visible";
  }

  function findAnchor() {
    const visibleRoots = Array.from(document.querySelectorAll(rootSelector)).filter(visible);
    if (visibleRoots.length === 0) return { state: "waiting-for-composer" };
    if (visibleRoots.length !== 1) return { state: "ambiguous-composer" };
    const [anchor] = visibleRoots;
    const parent = anchor.parentElement;
    const editors = Array.from(anchor.querySelectorAll('[contenteditable="true"]')).filter(visible);
    if (!parent || anchor.closest('dialog, [role="dialog"]') || editors.length !== 1 ||
        !anchor.querySelector("[data-composer-body]")) return { state: "unexpected-composer" };
    if (getComputedStyle(parent).display.includes("flex") &&
        getComputedStyle(parent).flexDirection !== "column") return { state: "unexpected-layout" };
    return { state: "ready", anchor };
  }

  const toolbar = document.createElement("div");
  toolbar.setAttribute(marker, "");
  const shadow = toolbar.attachShadow({ mode: "open" });
  const style = new CSSStyleSheet();
  style.replaceSync(css);
  shadow.adoptedStyleSheets = [style];
  const section = document.createElement("section");
  section.setAttribute("aria-label", "Personal Skills");
  const navigation = document.createElement("nav");
  navigation.setAttribute("aria-label", "技能分类");
  const list = document.createElement("ul");
  list.hidden = true;
  list.setAttribute("aria-label", "索引中的技能");
  const integrated = __PERSONAL_SKILLS_BRIDGE__;
  const scopeBar = document.createElement("div");
  scopeBar.className = "scope";
  const statusLine = document.createElement("p");
  statusLine.className = "status";
  statusLine.setAttribute("role", "status");
  const controls = document.createElement("div");
  controls.className = "controls";
  const index = __PERSONAL_SKILLS_INDEX__;
  const events = new AbortController();
  const policies = {auto: "自动", manual: "仅手动", off: "禁用"};
  const modes = {smart: "智能", specified: "指定", isolated: "隔离意图"};
  const evidenceLabels = {explicit: "显式调用", implicit: "自动调用（运行时检测）", self_report: "模型自报（手动标记）"};
  const auditDetails = document.createElement("details");
  const auditSummary = document.createElement("summary");
  const auditItems = document.createElement("ul");
  const auditStatus = document.createElement("p");
  auditStatus.className = "status";
  const reportForm = document.createElement("form");
  const reportName = document.createElement("input");
  reportName.type = "text";
  reportName.maxLength = 160;
  reportName.required = true;
  reportName.placeholder = "模型提到的 Skill";
  reportName.setAttribute("aria-label", "模型提到的 Skill 名称");
  const reportButton = document.createElement("button");
  reportButton.type = "submit";
  reportButton.textContent = "标记模型自报";
  reportForm.append(reportName, reportButton);
  auditDetails.append(auditSummary, auditStatus, auditItems, reportForm);
  let chosen = "";
  let search = "";
  let state = null;
  let note = "";
  let owner = "project";
  let focused = null;
  let epoch = 0;
  let pending = null;
  let busy = false;
  let changedView = false;
  let hostContext = null;
  let dismissed = false;

  if (integrated) section.append(scopeBar, navigation, controls, list, statusLine, auditDetails);
  else section.append(navigation, list);
  shadow.append(section);

  function observeContext() {
    const localRows = Array.from(document.querySelectorAll(
      '[data-app-action-sidebar-thread-row][data-app-action-sidebar-thread-active="true"]' +
      '[data-app-action-sidebar-thread-kind="local"]'));
    const references = new Set(localRows.flatMap(row => {
      const host = row.getAttribute("data-app-action-sidebar-thread-host-id");
      if (host !== "" && host !== "local" && host !== "local-host") return [];
      if (row.closest('[aria-hidden="true"],[inert]')) return [];
      const key = row.getAttribute("data-app-action-sidebar-thread-id") ?? "";
      const match = /^local:([0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12})$/i.exec(key);
      return match ? [match[1]] : [];
    }));
    hostContext = {localRows: localRows.length, recognized: references.size};
    const next = references.size === 1 ? references.values().next().value : null;
    if (focused !== next) {
      focused = next;
      epoch += 1;
      state = pending = null;
      busy = false;
      note = "";
      reportName.value = "";
      changedView = true;
    }
    return {thread: focused, epoch};
  }

  function request(action, fields = {}) {
    observeContext();
    if (!state?.scope || busy) return false;
    pending = {scope: state.scope, owner, action, ...fields};
    busy = true;
    note = "";
    renderPanel();
    return true;
  }

  reportForm.addEventListener("submit", event => {
    event.preventDefault();
    const skill = reportName.value.trim();
    if (skill && request("self-report", {skill})) reportName.value = "";
  }, {signal: events.signal});

  function selection(options, value, description, change, disabled = false) {
    const select = document.createElement("select");
    select.setAttribute("aria-label", description);
    select.disabled = disabled;
    for (const [id, label] of Object.entries(options)) {
      const option = document.createElement("option");
      option.value = id;
      option.textContent = label;
      select.append(option);
    }
    select.value = value;
    select.addEventListener("change", () => change(select.value));
    return select;
  }

  function localButton(label, activate, disabled = false) {
    const node = document.createElement("button");
    node.type = "button";
    node.textContent = label;
    node.disabled = disabled;
    node.addEventListener("click", activate);
    return node;
  }

  function renderList() {
    const rows = !state ? [] : state.skills.filter(skill => {
      if (!search) return skill.category === chosen;
      return (skill.name + " " + skill.origin).toLowerCase().includes(search.toLowerCase());
    });
    list.hidden = !chosen && !search;
    if (list.hidden) return;
    if (!rows.length) {
      const empty = document.createElement("li");
      empty.textContent = state ? "没有匹配的 Skill" : "正在读取技能目录";
      list.replaceChildren(empty);
      return;
    }
    list.replaceChildren(...rows.map(skill => {
      const row = document.createElement("li");
      row.className = "skill";
      const label = document.createElement("label");
      const checked = document.createElement("input");
      checked.type = "checkbox";
      checked.checked = state.selected.includes(skill.id);
      checked.disabled = busy || !state.scope || !skill.available || skill.policy === "off";
      checked.addEventListener("change", () => request("select", {id: skill.id, selected: checked.checked}));
      label.append(checked, " " + skill.name);
      label.title = skill.origin;
      const actual = document.createElement("small");
      actual.textContent = skill.discovery === true
        ? "已发现 · " + (policies[skill.effective] ?? "状态未核对")
        : skill.discovery === false ? "已停用" : "发现状态未核对";
      row.append(label, actual,
        selection(policies, skill.policy, skill.name + " 的偏好", value => request("policy", {id: skill.id, value}),
          busy || !state.scope || !skill.available),
        localButton("填入输入框", () => request("invoke", {id: skill.id}),
          busy || !state.scope || skill.discovery !== true || skill.policy === "off"));
      return row;
    }));
  }

  function renderPanel() {
    if (!integrated) return;
    changedView = false;
    const caption = document.createElement("p");
    caption.textContent = state?.project || "选择本地对话";
    scopeBar.replaceChildren(caption, selection({project: "项目偏好", session: "会话偏好"},
      owner, "设置范围", value => {
        owner = value;
        state = null;
        note = "";
        renderPanel();
      }, busy || !state?.hasSession),
      localButton("停用工具栏", () => {
        dismissed = true;
        toolbar.remove();
      }, busy));
    const filter = controls.querySelector('input[type="search"]') ?? document.createElement("input");
    if (filter.type !== "search") {
      filter.type = "search";
      filter.placeholder = "搜索 Skill";
      filter.setAttribute("aria-label", "搜索 Skill");
      filter.addEventListener("input", () => {
        search = filter.value.trim();
        renderList();
      });
    }
    const modesPicker = selection(modes, state?.mode ?? "smart", "调用模式",
      value => request("mode", {value}), busy || !state?.scope);
    const prepare = localButton("填入所选", () => request("prepare"),
      busy || !state?.scope || !state?.invocationAvailable);
    const focusInSearch = shadow.activeElement === filter;
    controls.replaceChildren(filter, modesPicker, prepare);
    if (state?.mode === "isolated" && state.requestedLevel !== "提示词级") {
      controls.append(localButton("改用提示词级", () => request("level", {value: "提示词级"}),
        busy || !state.scope));
    }
    if (focusInSearch) filter.focus();
    statusLine.textContent = note || state?.status || "";
    const evidence = state?.audit ?? [];
    const latest = state?.latestTurn;
    const relevant = latest ? evidence.filter(item => item.turn === latest) : evidence;
    const runtime = relevant.find(item => item.kind === "explicit" || item.kind === "implicit");
    const selfReport = relevant.some(item => item.kind === "self_report");
    const auditCaption = latest ? "最近一轮" : "调用记录";
    auditDetails.hidden = !state?.scope;
    auditSummary.textContent = runtime
      ? auditCaption + " · " + runtime.skill + " · " + evidenceLabels[runtime.kind]
      : auditCaption + " · 运行事件未观测" + (selfReport ? " · 有模型自报" : "");
    auditStatus.hidden = Boolean(runtime) && Boolean(state?.auditEnabled);
    auditStatus.textContent = state?.auditEnabled
      ? "等待当前会话的 Codex 运行事件。"
      : "本次启动未启用事件采集。";
    auditItems.hidden = !evidence.length;
    auditItems.replaceChildren(...evidence.map(item => {
      const node = document.createElement("li");
      node.textContent = item.skill + " · " + evidenceLabels[item.kind];
      node.title = "轮次 " + item.turn;
      return node;
    }));
    reportName.disabled = reportButton.disabled = busy || !state?.scope;
    renderList();
  }

  function sameContext(context) {
    const fresh = observeContext();
    return context?.[0] === fresh.epoch && context?.[1] === fresh.thread;
  }

  function getRequest() {
    const context = observeContext();
    if (changedView) renderPanel();
    const request = pending;
    pending = null;
    return {context, owner, request, hostContext, dismissed};
  }

  function setView(next, message) {
    if (next?.context && !sameContext(next.context)) return false;
    if (next && next.owner !== owner && next.hasSession) return false;
    if (!next?.hasSession) owner = "project";
    state = next;
    busy = false;
    if (message !== null) note = message;
    renderPanel();
    return true;
  }

  async function appendDraft(context, text, mentions) {
    if (!sameContext(context) || typeof text !== "string" || !text || text.length > 4096) return false;
    const match = findAnchor();
    if (match.anchor?.previousElementSibling !== toolbar) return false;
    const editors = Array.from(match.anchor.querySelectorAll('[contenteditable="true"]')).filter(visible);
    if (editors.length !== 1) return false;
    const editor = editors[0];
    editor.focus();
    const selection = window.getSelection();
    if (!selection || document.activeElement !== editor) return false;
    selection.collapse(editor, editor.childNodes.length);
    const prefix = editor.textContent ? "\n\n" : "";
    if (!mentions?.length) return document.execCommand("insertText", false, prefix + text);

    const chipSelector = "span[skill-mention-name][skill-mention-path]";
    const count = path => Array.from(editor.querySelectorAll(chipSelector))
      .filter(chip => chip.getAttribute("skill-mention-path") === path).length;
    const before = new Map(mentions.map(mention => [mention.path, count(mention.path)]));
    const content = document.createElement("div");
    const references = document.createElement("p");
    for (const {name, path} of mentions) {
      const span = document.createElement("span");
      span.setAttribute("skill-mention-name", name);
      span.setAttribute("skill-mention-display-name", name);
      span.setAttribute("skill-mention-path", path);
      span.textContent = "$" + name;
      references.append(span, " ");
    }
    content.append(references);
    for (const line of text.split("\n").slice(1)) {
      const paragraph = document.createElement("p");
      paragraph.textContent = line;
      content.append(paragraph);
    }
    const data = new DataTransfer();
    data.setData("text/plain", prefix + text);
    data.setData("text/html", (prefix ? "<p></p>" : "") + content.innerHTML);
    editor.dispatchEvent(new ClipboardEvent("paste", {bubbles: true, cancelable: true, clipboardData: data}));
    await Promise.race([
      new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))),
      new Promise(resolve => setTimeout(resolve, 450)),
    ]);
    return sameContext(context) && mentions.every(({path}) => count(path) > before.get(path));
  }
  for (const [category, label] of categories) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.category = category;
    button.textContent = label;
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => {
      chosen = chosen === category ? "" : category;
      for (const item of navigation.children) {
        item.setAttribute("aria-pressed", String(item.dataset.category === chosen));
      }
      if (integrated) {
        renderList();
        return;
      }
      const skills = index[chosen] ?? [];
      list.replaceChildren(...skills.map(name => {
        const item = document.createElement("li");
        item.textContent = name;
        return item;
      }));
      list.hidden = !chosen;
    }, { signal: events.signal });
    navigation.append(button);
  }

  let timer;
  let status = "waiting-for-composer";
  let anchor;
  function align() {
    timer = undefined;
    const result = findAnchor();
    anchor = result.anchor;
    status = result.state;
    const existingToolbars = document.querySelectorAll("[" + marker + "]");
    if (Array.from(existingToolbars).some(node => node !== toolbar)) {
      status = "foreign-toolbar";
    }
    if (status !== "ready" || dismissed) {
      toolbar.remove();
    } else if (toolbar.nextElementSibling !== anchor) {
      anchor.before(toolbar);
    }
  }

  function schedule() {
    if (integrated) observeContext();
    if (timer === undefined) timer = setTimeout(align, 120);
  }

  const observer = new MutationObserver(schedule);
  observer.observe(document.body, {
    childList: true, subtree: true, attributes: true, attributeFilter: ["class", "style", "hidden", "contenteditable", "aria-hidden",
      "data-app-action-sidebar-thread-active", "data-app-action-sidebar-thread-id",
      "data-app-action-sidebar-thread-host-id"],
  });
  window.addEventListener("resize", schedule, { signal: events.signal });

  function inspect() {
    const mounted = toolbar.isConnected && toolbar.nextElementSibling === anchor;
    const result = { state: mounted ? "mounted" : status, buttons: mounted ? navigation.children.length : 0 };
    if (mounted) {
      const bar = toolbar.getBoundingClientRect();
      const input = anchor.getBoundingClientRect();
      result.aboveComposer = bar.height > 0 && bar.bottom <= input.top && bar.right > input.left && input.right > bar.left;
    }
    return result;
  }

  function dispose() {
    observer.disconnect();
    events.abort();
    clearTimeout(timer);
    toolbar.remove();
    delete globalThis[stateKey];
    return !toolbar.isConnected;
  }

  globalThis[stateKey] = { inspect, dispose, getRequest, setView, appendDraft };
  if (integrated) renderPanel();
  align();
  return inspect();
})();
