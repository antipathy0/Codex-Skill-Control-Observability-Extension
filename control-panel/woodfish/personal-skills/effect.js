"use strict";

const OWNER = "data-personal-skills-toolbar";
const CATEGORIES = [
  ["Learning", "学习", "◇"], ["Development", "开发", "‹/›"], ["Research", "研究", "⌕"],
  ["Office", "办公", "▤"], ["Design", "设计", "◈"], ["Management", "管理", "☷"]
];
const POLICIES = {auto: "自动调用", manual: "仅手动", off: "禁用"};
const MODES = {smart: "智能", specified: "指定", isolated: "隔离"};
// A pair belongs here only after exercising it on a real desktop and checking teardown.
const VERIFIED_HOSTS = Object.freeze([]);
const CSS = `
:host{display:block;margin:0 0 10px;color:var(--color-text,#25282d);font:14px/1.4 system-ui,sans-serif}
*{box-sizing:border-box} section{border:1px solid var(--color-border,#d6d8db);border-radius:17px;padding:12px;background:var(--app-color-background-surface,#fff)}
header,.options,.actions,.skill{display:flex;align-items:center;gap:8px} header strong{flex:1} .muted{color:var(--color-text-secondary,#5b6270);font-size:12px}
nav{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:4px;margin:9px 0}
button,select,input{font:inherit;color:inherit;border:1px solid transparent;border-radius:8px;background:transparent;padding:6px 8px}
button{cursor:pointer} button:hover,button[aria-pressed=true]{background:var(--color-surface-elevated,#edf0f2)}
button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible{outline:2px solid var(--app-color-accent-blue,#278265);outline-offset:2px}
nav button{white-space:nowrap;font-size:12px;line-height:1.4}nav span{display:block;font-size:18px}
.picks{min-height:25px;display:flex;flex-wrap:wrap;gap:4px;margin:3px 0 6px}
.pill{border-radius:20px;background:var(--color-surface-elevated,#edf0f2);padding:2px 7px}
.options{flex-wrap:wrap}.options span{margin-left:auto}.options button{font-size:13px}
.list{border-top:1px solid var(--color-border,#d6d8db);margin-top:9px;padding-top:7px;max-height:230px;overflow:auto}
.list input[type=search]{width:100%;border-color:var(--color-border,#d6d8db);margin:2px 0;padding-inline:8px}
.skill{padding:6px 0;border-top:1px solid var(--color-border,#e4e5e7);align-items:start}
.skill details{flex:1;min-width:0}.skill summary{cursor:pointer;overflow-wrap:anywhere}.skill p{margin:5px 0}
.skill select{font-size:12px;border-color:var(--color-border,#d6d8db);max-width:105px}.skill input{margin:5px 0 0}
`;

function compatible(host, pairs = VERIFIED_HOSTS) {
  return Boolean(host && host.protocol === 1 && pairs.some(
    (pair) => pair.codex === host.codex && pair.loader === host.loader && pair.build === host.build
  ));
}

function button(text, click, pressed) {
  const result = document.createElement("button");
  result.type = "button";
  result.textContent = text;
  if (pressed !== undefined) result.setAttribute("aria-pressed", String(pressed));
  result.addEventListener("click", click);
  return result;
}

function label(text, kind = "span", className = "") {
  const node = document.createElement(kind);
  node.className = className;
  node.textContent = text;
  return node;
}

function composer(selector) {
  const roots = [...document.querySelectorAll(selector)].filter((node) =>
    node.isConnected && node.getClientRects().length && getComputedStyle(node).visibility === "visible"
  );
  if (!roots.length) return {anchor: null};
  if (roots.length !== 1) return {anchor: null, unsafe: true};
  const [anchor] = roots;
  if (!(anchor instanceof HTMLElement) || !anchor.matches("[data-codex-composer-root]") ||
      !anchor.querySelector('[contenteditable="true"]') || anchor.closest("[role=dialog]")) {
    return {anchor: null, unsafe: true};
  }
  return {anchor};
}

function mountToolbar(api, selector, log = () => {}, preview = false) {
  const box = document.createElement("div");
  box.setAttribute(OWNER, "");
  const shadow = box.attachShadow({mode: "open"});
  const style = label(CSS, "style");
  const pane = document.createElement("section");
  pane.setAttribute("aria-label", "Personal Skills");
  shadow.append(style, pane);
  let disposed = false;
  let activeCategory = "";
  let snapshot = null;
  let filter = "";
  let timer = null;
  let operation = 0;
  let observation = 0;
  const detailsOpen = new Set();
  let unsubscribe = () => {};
  const mutations = new MutationObserver(schedule);

  function dispose() {
    if (disposed) return;
    disposed = true;
    operation += 1;
    observation += 1;
    mutations.disconnect();
    unsubscribe();
    clearTimeout(timer);
    box.remove();
  }

  async function write(action, data) {
    const scope = snapshot && snapshot.scope;
    if (!scope || disposed || !box.isConnected) return;
    const epoch = ++operation;
    const observationAtStart = observation;
    try {
      const next = await api.change({scope, action, ...data});
      if (!disposed && epoch === operation && observationAtStart === observation &&
          box.isConnected && snapshot?.scope === scope && next?.scope === scope) {
        snapshot = next;
        render();
      }
    } catch (error) {
      if (!disposed && epoch === operation) log(String(error));
    }
  }

  function makeSkill(skill) {
    const row = document.createElement("div");
    row.className = "skill";
    const check = document.createElement("input");
    check.type = "checkbox";
    check.checked = snapshot.selected.includes(skill.id);
    check.disabled = !skill.available || skill.policy === "off";
    check.setAttribute("aria-label", `选用 ${skill.name} · ${skill.origin}`);
    check.addEventListener("change", () => write("select", {id: skill.id, selected: check.checked}));
    const details = document.createElement("details");
    details.open = detailsOpen.has(skill.id);
    details.addEventListener("toggle", () => {
      if (details.open) detailsOpen.add(skill.id);
      else detailsOpen.delete(skill.id);
    });
    details.append(label(skill.name, "summary"), label(skill.description, "p"),
      label(`来源 · ${skill.origin}`, "p", "muted"),
      label(`Codex 状态 · ${POLICIES[skill.effective] || "未知"}`, "p", "muted"));
    if (skill.dependencies?.length) {
      details.append(label(`已知依赖 · ${skill.dependencies.join("、")}`, "p", "muted"));
    }
    const state = document.createElement("select");
    state.disabled = !skill.available;
    state.setAttribute("aria-label", `${skill.name} 的项目策略`);
    for (const [value, text] of Object.entries(POLICIES)) {
      const option = label(text, "option");
      option.value = value;
      state.append(option);
    }
    state.value = skill.policy;
    state.addEventListener("change", () => write("policy", {id: skill.id, value: state.value}));
    row.append(check, details, state);
    return row;
  }

  function render() {
    const header = document.createElement("header");
    header.append(label(snapshot.project, "strong"),
      label(preview ? "界面验收 · 演示数据" : "项目独立配置", "span", "muted"),
      label(`${snapshot.selected.length} 个已选`, "span", "muted"));
    const nav = document.createElement("nav");
    nav.setAttribute("aria-label", "技能分类");
    for (const [key, text, icon] of CATEGORIES) {
      const item = button(text, () => {
        activeCategory = activeCategory === key ? "" : key;
        filter = "";
        render();
      }, key === activeCategory);
      item.setAttribute("aria-label", `${text} ${key}`);
      item.prepend(label(icon));
      nav.append(item);
    }
    const chips = document.createElement("div");
    chips.className = "picks";
    chips.setAttribute("aria-label", "已选技能");
    for (const item of snapshot.skills.filter((skill) => snapshot.selected.includes(skill.id))) {
      chips.append(label(item.name, "span", "pill"));
    }
    const modes = document.createElement("div");
    modes.className = "options";
    for (const [value, text] of Object.entries(MODES)) {
      modes.append(button(text, () => write("mode", {value}), value === snapshot.mode));
    }
    modes.append(label(snapshot.level, "span", "muted"));
    pane.replaceChildren(header, nav, chips, modes);
    if (!activeCategory) return;
    const list = document.createElement("div");
    list.className = "list";
    const search = document.createElement("input");
    search.type = "search";
    search.value = filter;
    search.placeholder = "搜索名称、来源或描述";
    search.setAttribute("aria-label", "搜索技能");
    const results = document.createElement("div");
    function filterRows() {
      const query = filter.trim().toLowerCase();
      const matches = snapshot.skills.filter((skill) => query
        ? [skill.name, skill.origin, skill.description].some((value) => value.toLowerCase().includes(query))
        : skill.category === activeCategory);
      results.replaceChildren(...(matches.length ? matches.map(makeSkill) : [label("没有匹配的技能", "p", "muted")]));
    }
    search.addEventListener("input", () => { filter = search.value; filterRows(); });
    list.append(search, results);
    filterRows();
    pane.append(list);
  }

  function align() {
    timer = null;
    if (disposed) return;
    const {anchor, unsafe} = composer(selector);
    if (unsafe || [...document.querySelectorAll(`[${OWNER}]`)].some((node) => node !== box)) {
      dispose();
      log("输入框结构不唯一或无法验证，工具栏已停用。");
      return;
    }
    if (!anchor || !snapshot) {
      box.remove();
    } else if (box.nextElementSibling !== anchor) {
      anchor.before(box);
    }
  }

  function schedule() {
    if (!disposed && timer === null) timer = setTimeout(align, 120);
  }

  async function refresh() {
    const current = ++observation;
    const prior = snapshot;
    snapshot = null;
    box.remove();
    try {
      const next = await api.read();
      if (disposed || current !== observation) return;
      if (next?.scope && Array.isArray(next.skills) && Array.isArray(next.selected)) {
        if (prior && prior.scope !== next.scope) {
          filter = "";
          detailsOpen.clear();
        }
        snapshot = next;
        render();
        align();
      }
    } catch (error) {
      if (!disposed && current === observation) log(String(error));
    }
  }

  unsubscribe = api.onContext(refresh);
  mutations.observe(document.body, {childList: true, subtree: true});
  void refresh();
  return {dispose};
}

function effect(ctx) {
  const api = ctx.lib?.personalSkillsPanel;
  if (!compatible(api?.host) || typeof api.read !== "function" || typeof api.change !== "function" ||
      typeof api.onContext !== "function" || !ctx.selectors.editorRoot) {
    ctx.log("Personal Skills 已停用：客户端版本或宿主通道尚未通过验证。");
    return {};
  }
  return mountToolbar(api, ctx.selectors.editorRoot, (message) => ctx.log(message));
}

module.exports = effect;
module.exports.mountToolbar = mountToolbar;
module.exports.compatible = compatible;
