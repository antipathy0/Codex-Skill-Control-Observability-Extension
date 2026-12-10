(() => {
  "use strict";

  const marker = "data-personal-skills-native-toolbar";
  const stateKey = "__personalSkillsPrototype";
  const rootSelector = "[data-codex-composer-root]";
  const categories = [
    ["Learning", "学习", "book"], ["Development", "开发", "code"], ["Research", "研究", "flask"],
    ["Office", "办公", "document"], ["Design", "设计", "palette"], ["Management", "管理", "layers"],
  ];
  const iconPaths = {
    book: "M12 6.5c-2.5-2-5.3-2.7-8-2v13c2.7-.7 5.5 0 8 2 2.5-2 5.3-2.7 8-2v-13c-2.7-.7-5.5 0-8 2Zm0 0v13",
    code: "m8 7-5 5 5 5m8-10 5 5-5 5m-3-12-2 14",
    flask: "M9 3h6m-5 0v6l-5 8.4A2.4 2.4 0 0 0 7.1 21h9.8a2.4 2.4 0 0 0 2.1-3.6L14 9V3M8 14h8",
    document: "M8 3h5l5 5v11a2 2 0 0 1-2 2H8a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2Zm5 0v5h5M9 12h6m-6 4h4",
    palette: "M12 3a9 9 0 0 0 0 18h1.2a1.7 1.7 0 0 0 1.2-2.9 1.6 1.6 0 0 1 1.2-2.7H17a4 4 0 0 0 4-4.2A9 9 0 0 0 12 3ZM7.5 10h.1m3-2.8h.1m3.5 0h.1m3 2.8h.1",
    layers: "m12 3 9 5-9 5-9-5 9-5Zm-9 9 9 5 9-5m-18 4 9 5 9-5",
    grid: "M6 4h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2Zm9 0h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2h-3a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2ZM6 13h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2Zm9 0h3a2 2 0 0 1 2 2v3a2 2 0 0 1-2 2h-3a2 2 0 0 1-2-2v-3a2 2 0 0 1 2-2Z",
    star: "M11 4.3a1.1 1.1 0 0 1 2 0l2.1 4.4 4.8.7a1.1 1.1 0 0 1 .6 1.9L17 14.7l.8 4.8a1.1 1.1 0 0 1-1.6 1.2L12 18.4l-4.2 2.3a1.1 1.1 0 0 1-1.6-1.2l.8-4.8-3.5-3.4a1.1 1.1 0 0 1 .6-1.9l4.8-.7L11 4.3Z",
    recent: "M3 6v5h5M3.4 11a8.7 8.7 0 1 1 1.8 6.6M12 7.5V12l3 1.7",
    insert: "M20 5v7a3 3 0 0 1-3 3H4m4-4-4 4 4 4",
    remove: "m7 7 10 10M17 7 7 17",
    chevron: "m6 15 6-6 6 6",
    more: "M6 12h.01M12 12h.01M18 12h.01",
    report: "M20 11.5a7.5 7.5 0 0 1-7.5 7.5H9l-4 2v-4a7.5 7.5 0 0 1 7.5-13A7.5 7.5 0 0 1 20 11.5ZM9.5 11.5l2 2 3.5-3.5",
    power: "M12 3v9m-5.5-7a8 8 0 1 0 11 0",
  };
  const svgNamespace = "http://www.w3.org/2000/svg";
  const resizeDuration = 170;
  const checkboxSpinDuration = 680;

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
      --panel-accent: var(--codex-theme-accent-color, var(--color-accent, AccentColor));
      --panel-focus: var(--color-ring-accent, var(--panel-accent));
      --selected-tint: color-mix(in srgb, var(--panel-accent) 9%, transparent);
      --resize-duration: ${resizeDuration}ms;
      color: var(--panel-text);
    }
    :host-context(html[data-theme="light"]) { color-scheme: light }
    :host-context(html[data-theme="dark"]) { color-scheme: dark }
    section { background: var(--panel-surface); border-radius: 14px;
      border: 1px solid var(--panel-border); padding: 7px;
      font: 13px/1.4 system-ui, sans-serif }
    nav { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 3.5rem), 1fr)); gap: 4px }
    button { min-width: 0; border: 0; border-radius: 8px; padding: 7px 0;
      background: transparent; color: inherit; font: inherit; white-space: nowrap; cursor: pointer }
    button:not(:disabled):hover, button[aria-pressed="true"], summary:hover {
      background: color-mix(in srgb, currentColor 10%, transparent) }
    :is(button, input, summary):focus-visible { outline: 2px solid var(--panel-focus); outline-offset: 2px }
    .scope,.controls,.skill { display: flex; align-items: center; gap: 7px; flex-wrap: wrap }
    .scope { padding: 1px 3px 1px 5px; justify-content: space-between; flex-wrap: nowrap }
    .scope p,.status { margin: 2px 0; color: var(--panel-muted); font-size: 12px }
    .scope p { min-width: 0; overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
    .scope .project-name { color: var(--panel-accent); font-weight: 600 }
    .header-actions { display: flex; gap: 2px; flex: 0 0 auto }
    .icon-button { display: grid; place-items: center; min-inline-size: 28px; block-size: 28px;
      padding: 0 6px; color: var(--panel-muted) }
    .glyph { display: block; inline-size: 16px; block-size: 16px; flex: none; pointer-events: none }
    .action-face { display: grid; place-items: center; font-size: 12px; white-space: nowrap }
    .action-face > * { grid-area: 1 / 1; transition: opacity 110ms ease; pointer-events: none }
    .action-label { opacity: 0 }
    button:is(:hover, :focus-visible) .action-face .glyph { opacity: 0 }
    button:is(:hover, :focus-visible) .action-label { opacity: 1 }
    .content-body { display: flow-root; transition: opacity 130ms ease, visibility 0s }
    .content:is([data-collapsed], .resizing) { overflow: clip }
    .content[data-collapsed] { block-size: 0 }
    .content[data-collapsed] > .content-body { opacity: 0; visibility: hidden;
      transition-delay: 0s, var(--resize-duration) }
    nav .icon-button { inline-size: 100%; block-size: 33px }
    nav .glyph { inline-size: 17px; block-size: 17px }
    .icon-button[aria-pressed="true"] { color: var(--panel-text) }
    nav [data-category="Learning"] { --category-accent: light-dark(#5145b9, #aba0ff) }
    nav [data-category="Development"] { --category-accent: light-dark(#006c61, #68d7c0) }
    nav [data-category="Research"] { --category-accent: light-dark(#825100, #f3c56c) }
    nav [data-category="Office"] { --category-accent: light-dark(#245ca4, #83bcff) }
    nav [data-category="Design"] { --category-accent: light-dark(#a13664, #f49fc4) }
    nav [data-category="Management"] { --category-accent: light-dark(#70439a, #cfabf4) }
    nav .icon-button:is(:hover, [aria-pressed="true"]) { color: var(--category-accent);
      background: color-mix(in srgb, var(--category-accent) 11%, transparent) }
    nav .icon-button[aria-pressed="true"] { background: color-mix(in srgb, var(--category-accent) 23%, transparent) }
    .favorite-skill .action-face { min-inline-size: 4em }
    .favorite-skill[aria-pressed="true"] .glyph { fill: var(--panel-accent); stroke: var(--panel-accent) }
    .fold .glyph { transition: opacity 110ms ease, transform var(--resize-duration) ease }
    .fold[aria-expanded="false"] .glyph { transform: rotate(180deg) }
    .more { anchor-name: --personal-skills-more }
    .more .glyph { stroke-width: 2.7 }
    .more-menu { position-anchor: --personal-skills-more; position-area: bottom span-left;
      position-try-fallbacks: flip-block; justify-self: end; inset: auto; margin: 4px 0 0;
      padding: 4px; width: max-content; border: 0; border-radius: 9px;
      background: var(--panel-field); color: var(--panel-text); font: inherit; box-shadow: 0 4px 12px #0003 }
    .more-menu button { display: flex; align-items: center; gap: 6px; padding: 5px 8px }
    .tooltip-anchor { anchor-name: --personal-skills-tooltip }
    .tooltip { position-anchor: --personal-skills-tooltip; position-area: top span-right;
      position-try-fallbacks: flip-block, flip-inline; justify-self: start; inset: auto; margin: 5px 0;
      max-inline-size: min(280px, calc(100vw - 16px)); padding: 4px 8px; border-radius: 7px;
      border: 0; background: var(--panel-field); color: var(--panel-text);
      font: 12px/1.35 system-ui, sans-serif; box-shadow: 0 3px 10px #0002;
      max-block-size: min(18rem, 45vh); overflow: auto; overflow-wrap: anywhere; white-space: pre-line }
    details { padding: 3px 5px; font-size: 12px }
    summary { cursor: pointer; padding: 3px 5px; border-radius: 8px }
    .report-form { display: flex; align-items: center; gap: 4px;
      inline-size: min(100%, 24rem); margin-block-start: 5px }
    .report-form .icon-button { flex: none }
    .controls { padding: 5px 4px 0 }
    .browse-controls { display: flex; flex-wrap: wrap; gap: 4px; justify-content: flex-end;
      margin-inline-start: auto; max-inline-size: 100% }
    .selected { display: flex; align-items: flex-start; gap: 5px; padding: 3px 5px 0 }
    .selected > span { flex: none; color: var(--panel-muted); font-size: 12px; line-height: 28px; white-space: nowrap }
    .selected-chips { display: flex; flex: 1; align-items: flex-start; gap: 4px; min-inline-size: 0;
      block-size: 36px; box-sizing: border-box; padding: 2px 4px 0; overflow: auto hidden;
      scrollbar-width: thin; scrollbar-color: color-mix(in srgb, var(--panel-text) 32%, transparent) transparent }
    .selected button { display: flex; align-items: center; gap: 4px;
      background: color-mix(in srgb, currentColor 6%, transparent); padding: 0 7px;
      flex: none; block-size: 24px; max-inline-size: min(100%, 23rem) }
    .selected-name { overflow: hidden; text-overflow: ellipsis }
    .selected .glyph { inline-size: 13px; block-size: 13px }
    .selection-arriving { animation: selection-arriving 150ms ease-out }
    @keyframes selection-arriving { from { opacity: 0; transform: translateY(2px) } }
    :is(input[type=search], .report-form input) { box-sizing: border-box; color: inherit;
      background: color-mix(in srgb, var(--panel-text) 6%, transparent); border: 0;
      border-radius: 8px; padding: 5px 8px; font: inherit; min-inline-size: 0; max-inline-size: 100%;
      transition: background-color 110ms ease }
    :is(input[type=search], .report-form input):hover { background: color-mix(in srgb, var(--panel-text) 9%, transparent) }
    input[type=search] { flex: 1 1 min(100%, 14rem) }
    .report-form input { flex: 1; block-size: 28px }
    :is(input[type=search], .report-form input):focus { background: var(--selected-tint); outline: none }
    :is(input[type=search], .report-form input)::placeholder { color: var(--panel-muted); opacity: 1 }
    .skill { justify-content: space-between; padding: 4px 6px; border-radius: 8px }
    .skill:hover { background: color-mix(in srgb, var(--panel-text) 5%, transparent) }
    .skill.is-selected { background: var(--selected-tint) }
    .skill.is-selected:hover { background: color-mix(in srgb, var(--panel-accent) 14%, transparent) }
    .skill label { display: flex; align-items: center; gap: 7px; flex: 1; min-width: 100px; overflow-wrap: anywhere }
    .skill input[type=checkbox] { appearance: none; display: grid; place-items: center; flex: none;
      inline-size: 15px; block-size: 15px; margin: 0; border: 0; border-radius: 4px;
      background: color-mix(in srgb, var(--panel-text) 15%, transparent); cursor: pointer }
    .skill input[type=checkbox]:checked, .skill[aria-busy="true"] input[type=checkbox] { background: var(--panel-accent);
      color: var(--color-text-on-accent, #fff); color: contrast-color(var(--panel-accent)) }
    .skill input[type=checkbox]::before, .skill input[type=checkbox]::after {
      content: ""; grid-area: 1 / 1; box-sizing: border-box; opacity: 0 }
    .skill input[type=checkbox]::before { inline-size: 5px; block-size: 8px;
      border: solid currentColor; border-width: 0 1.5px 1.5px 0;
      transform: translateY(-1px) rotate(45deg) }
    .skill input[type=checkbox]::after { inline-size: 10px; block-size: 10px;
      border: 1.5px solid currentColor; border-inline-end-color: transparent; border-radius: 50% }
    .skill input[type=checkbox]:checked::before { opacity: 1 }
    .skill input[type=checkbox]:disabled { opacity: .55; cursor: default }
    .skill[aria-busy="true"] input[type=checkbox] { opacity: 1; cursor: progress }
    .skill[aria-busy="true"] input[type=checkbox]::before { opacity: 0 }
    .skill[aria-busy="true"] input[type=checkbox]::after { opacity: 1;
      animation: check-spin ${checkboxSpinDuration}ms linear var(--checkbox-spin-offset) infinite }
    .selection-changed input[type=checkbox]::after {
      animation: check-spin ${checkboxSpinDuration}ms linear var(--checkbox-spin-offset) 2, check-spinner-exit 145ms ease-out }
    .selection-changed input[type=checkbox]:not(:checked)::after { color: var(--panel-accent) }
    .selection-changed input[type=checkbox]:checked::before { animation: check-appearing 170ms ease-out }
    @keyframes check-spin { from { rotate: 0turn } to { rotate: 1turn } }
    @keyframes check-spinner-exit { from { opacity: 1 } to { opacity: 0; transform: scale(.7) } }
    @keyframes check-appearing { from { opacity: 0; transform: translateY(-1px) rotate(45deg) scale(.6) } }
    @media (forced-colors: active) {
      .skill input[type=checkbox] { appearance: auto }
      .skill input[type=checkbox]::before, .skill input[type=checkbox]::after { content: none }
      .skill[aria-busy="true"] input[type=checkbox] { appearance: none; forced-color-adjust: none;
        background: ButtonText; color: ButtonFace }
      .skill[aria-busy="true"] input[type=checkbox]::after { content: "" }
      :is(input[type=search], .report-form input):focus { outline: 2px solid Highlight; outline-offset: 2px }
      nav .icon-button[aria-pressed="true"] { color: Highlight }
    }
    @media (prefers-reduced-motion: reduce) {
      .action-face > *, .fold .glyph, .content .content-body, input[type=search], .report-form input { transition: none }
      .selection-arriving, .skill[aria-busy="true"] input[type=checkbox]::after,
      .selection-changed input[type=checkbox]:checked::before,
      .selection-changed input[type=checkbox]::after { animation: none }
    }
    .skill small { color: var(--panel-muted) }
    .skill-entry { list-style: none }
    .skill-name { flex: 1; min-inline-size: 0 }
    .skill-title-line { display: flex; align-items: baseline; gap: 7px }
    .skill-title, .skill-description, .skill-source { overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
    .skill-title-line:has(.skill-description) .skill-title { max-inline-size: 70% }
    .skill-description { flex: 1; min-inline-size: 0 }
    .skill-source { display: block }
    .entry-details { margin-inline-start: 14px; color: var(--panel-muted) }
    .entry-details summary { inline-size: fit-content }
    .entry-details summary:hover { background: color-mix(in srgb, var(--panel-text) 5%, transparent) }
    .entry-details .skill { color: var(--panel-text) }
    .entry-path { display: block; padding: 2px 6px; overflow-wrap: anywhere }
    .missing-favorite { list-style: none; padding: 4px 6px; color: var(--panel-muted) }
    .group { list-style: none; padding: 4px 0; color: var(--panel-muted); font-weight: 600 }
    button:disabled { opacity: .55; cursor: default }
    ul { margin: 6px 0 0; padding: 4px 14px; max-height: min(12rem, 28vh); overflow: auto; overflow-wrap: anywhere }
    [hidden] { display: none }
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
  const features = __PERSONAL_SKILLS_FEATURES__;
  const scopeBar = document.createElement("div");
  scopeBar.className = "scope";
  const caption = document.createElement("p");
  const content = document.createElement("div");
  content.id = "personal-skills-content";
  content.className = "content";
  const contentBody = document.createElement("div");
  contentBody.className = "content-body";
  const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
  let contentHeight;
  let contentAnimation;
  const statusLine = document.createElement("p");
  statusLine.className = "status";
  statusLine.setAttribute("role", "status");
  const controls = document.createElement("div");
  controls.className = "controls";
  const browseControls = document.createElement("div");
  browseControls.className = "browse-controls";
  const selections = document.createElement("div");
  selections.className = "selected";
  const pickedText = document.createElement("span");
  pickedText.textContent = "项目已选";
  const selectedChips = document.createElement("div");
  selectedChips.className = "selected-chips";
  selections.append(pickedText, selectedChips);
  const draftStatus = document.createElement("p");
  draftStatus.className = "status";
  draftStatus.setAttribute("role", "status");
  const filter = document.createElement("input");
  filter.type = "search";
  filter.placeholder = "搜索 Skill 或插件";
  filter.setAttribute("aria-label", "搜索 Skill 或插件");
  controls.append(filter, browseControls);
  const index = __PERSONAL_SKILLS_INDEX__;
  const events = new AbortController();
  selectedChips.addEventListener("wheel", event => {
    if (event.ctrlKey || event.deltaX || !event.deltaY || selectedChips.scrollWidth <= selectedChips.clientWidth) return;
    const unit = event.deltaMode === WheelEvent.DOM_DELTA_LINE ? 16
      : event.deltaMode === WheelEvent.DOM_DELTA_PAGE ? selectedChips.clientWidth : 1;
    const previous = selectedChips.scrollLeft;
    selectedChips.scrollLeft += event.deltaY * unit;
    if (selectedChips.scrollLeft !== previous) event.preventDefault();
  }, {passive: false, signal: events.signal});
  const draftSelections = new Map();
  let newDraftConfirmed = false;
  const evidenceLabels = {explicit: "显式调用", implicit: "自动调用（运行时检测）", self_report: "模型自报（手动标记）"};
  const auditDetails = document.createElement("details");
  const auditSummary = document.createElement("summary");
  const auditItems = document.createElement("ul");
  const auditStatus = document.createElement("p");
  auditStatus.className = "status";
  const reportForm = document.createElement("form");
  reportForm.className = "report-form";
  const reportName = document.createElement("input");
  reportName.type = "text";
  reportName.maxLength = 160;
  reportName.required = true;
  reportName.placeholder = "模型提到的 Skill";
  reportName.setAttribute("aria-label", "模型提到的 Skill 名称");
  const reportButton = document.createElement("button");
  reportButton.type = "submit";
  setIcon(reportButton, "report", "标记模型自报");
  reportForm.append(reportName, reportButton);
  auditDetails.append(auditSummary, auditStatus, auditItems, reportForm);
  let chosen = "";
  let search = "";
  const openEntries = new Set();
  let state = null;
  let note = "";
  const owner = "project";
  let focused = null;
  let epoch = 0;
  let pending = null;
  let pendingSelection = null;
  let busy = false;
  let changedView = false;
  let hostContext = null;
  let dismissed = false;

  const moreMenu = document.createElement("div");
  moreMenu.className = "more-menu";
  moreMenu.popover = "auto";
  const tooltip = document.createElement("div");
  tooltip.className = "tooltip";
  tooltip.popover = "manual";
  tooltip.setAttribute("role", "tooltip");
  let tooltipTarget = null;
  let tooltipTimer;

  const fold = setIcon(localButton("", () => setCollapsed(!content.inert)), "chevron", "折叠工具栏");
  function setCollapsed(collapsed, animate = true) {
    hideTooltip();
    if (collapsed && content.contains(shadow.activeElement)) fold.focus();
    content.inert = collapsed;
    content.toggleAttribute("data-collapsed", collapsed);
    fold.setAttribute("aria-expanded", String(!collapsed));
    const label = collapsed ? "展开工具栏" : "折叠工具栏";
    fold.setAttribute("aria-label", label);
    fold.querySelector(".action-label").textContent = label;
    if (moreMenu.matches(":popover-open")) moreMenu.hidePopover();
    resizeContent(animate);
  }

  function resizeContent(animate = true) {
    if (!content.isConnected) return;
    const height = content.inert ? 0 : contentBody.getBoundingClientRect().height;
    if (animate && height === contentHeight) return;

    const from = contentAnimation ? content.getBoundingClientRect().height : contentHeight;
    contentHeight = height;
    contentAnimation?.cancel();
    contentAnimation = null;
    if (!animate || reducedMotion.matches || from === undefined || Math.abs(from - height) < 1) {
      content.classList.remove("resizing");
      return;
    }

    content.classList.add("resizing");
    contentAnimation = content.animate([{blockSize: `${from}px`}, {blockSize: `${height}px`}],
      {duration: resizeDuration, easing: "ease-out"});
    contentAnimation.onfinish = () => {
      contentAnimation = null;
      content.classList.remove("resizing");
    };
  }
  const stopButton = localButton("停用工具栏", () => {
    dismissed = true;
    toolbar.remove();
  });
  stopButton.prepend(icon("power"));
  if (integrated) {
    const actions = document.createElement("div");
    actions.className = "header-actions";
    fold.classList.add("fold");
    fold.setAttribute("aria-controls", content.id);
    setCollapsed(false);
    const more = setIcon(document.createElement("button"), "more", "更多");
    more.type = "button";
    more.classList.add("more");
    moreMenu.addEventListener("beforetoggle", hideTooltip, {signal: events.signal});
    more.popoverTargetElement = moreMenu;
    moreMenu.append(stopButton);
    actions.append(fold, more, moreMenu);
    scopeBar.append(caption, actions);
    attachTooltip(caption, () => caption.scrollWidth > caption.clientWidth ? caption.textContent : "");
    contentBody.append(navigation, controls, selections, list, draftStatus, statusLine, auditDetails);
    content.append(contentBody);
    section.append(scopeBar, content, tooltip);
  } else {
    section.append(navigation, list);
  }
  shadow.append(section);

  function observeContext() {
    if (!features.session) return {thread: null, epoch};
    const localRows = Array.from(document.querySelectorAll(
      '[data-app-action-sidebar-thread-row][data-app-action-sidebar-thread-active="true"]' +
      '[data-app-action-sidebar-thread-kind="local"]'));
    const references = new Set();
    const newThreads = new Set();
    const uuid = /[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}/i;
    const localKey = new RegExp(`^local:(?:(local|local-host|client-new-thread):)?(${uuid.source})$`, "i");
    const savedId = new RegExp(`^${uuid.source}$`, "i");
    let rejectedRows = 0;
    for (const row of localRows) {
      const host = row.getAttribute("data-app-action-sidebar-thread-host-id");
      if (host !== "" && host !== "local" && host !== "local-host") continue;
      if (row.closest('[aria-hidden="true"],[inert]')) continue;
      const key = row.getAttribute("data-app-action-sidebar-thread-id") ?? "";
      const match = localKey.exec(key);
      if (!match) {
        rejectedRows++;
        continue;
      }
      const qualifier = match[1]?.toLowerCase();
      const id = match[2].toLowerCase();
      if (qualifier === "client-new-thread") newThreads.add(id);
      else if (!qualifier || !host || qualifier === host) references.add(id);
    }
    let composerId = null;
    if (newThreads.size === 1 && rejectedRows === 0) {
      // The sidebar can retain a client-generated key after the composer has a saved conversation.
      const anchor = findAnchor().anchor;
      const portal = anchor?.querySelectorAll(":scope > [data-above-composer-portal][data-above-composer-conversation-id]");
      if (portal?.length === 1) {
        const id = portal[0].getAttribute("data-above-composer-conversation-id");
        if (id && savedId.test(id)) {
          composerId = id.toLowerCase();
          references.add(composerId);
        }
      }
    }
    hostContext = {localRows: localRows.length, recognized: references.size,
      newThreadRows: newThreads.size, rejectedRows, composerConversation: composerId !== null};
    const next = references.size === 1 ? references.values().next().value : null;
    if (focused !== next) {
      focused = next;
      epoch += 1;
      state = pending = null;
      pendingSelection = null;
      openEntries.clear();
      selectedChips.scrollLeft = 0;
      busy = false;
      note = "";
      draftSelections.clear();
      newDraftConfirmed = false;
      reportName.value = "";
      changedView = true;
    }
    return {thread: focused, epoch};
  }

  function request(action, fields = {}) {
    observeContext();
    if (!state?.scope || busy) return false;
    pending = {scope: state.scope, owner, action, ...fields};
    if (action === "select") pendingSelection = fields.id;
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

  function localButton(label, activate, disabled = false) {
    const node = document.createElement("button");
    node.type = "button";
    node.textContent = label;
    node.disabled = disabled;
    node.addEventListener("click", activate);
    return node;
  }

  function icon(name) {
    const glyph = document.createElementNS(svgNamespace, "svg");
    glyph.classList.add("glyph");
    glyph.setAttribute("viewBox", "0 0 24 24");
    glyph.setAttribute("aria-hidden", "true");
    glyph.setAttribute("fill", "none");
    glyph.setAttribute("stroke", "currentColor");
    glyph.setAttribute("stroke-width", "1.8");
    glyph.setAttribute("stroke-linecap", "round");
    glyph.setAttribute("stroke-linejoin", "round");
    const path = document.createElementNS(svgNamespace, "path");
    path.setAttribute("d", iconPaths[name]);
    glyph.append(path);
    return glyph;
  }

  function actionFace(name, label) {
    const face = document.createElement("span");
    face.className = "action-face";
    face.setAttribute("aria-hidden", "true");
    const text = document.createElement("span");
    text.className = "action-label";
    text.textContent = label;
    face.append(icon(name), text);
    return face;
  }

  function setIcon(button, name, label, visualLabel = label) {
    button.classList.add("icon-button");
    button.setAttribute("aria-label", label);
    button.append(actionFace(name, visualLabel));
    return button;
  }

  function hideTooltip() {
    clearTimeout(tooltipTimer);
    if (tooltip.matches(":popover-open")) tooltip.hidePopover();
    tooltipTarget?.classList.remove("tooltip-anchor");
    tooltipTarget = null;
  }

  function releaseTooltip(trigger) {
    if (!trigger || tooltipTarget !== trigger) return;
    clearTimeout(tooltipTimer);
    tooltipTimer = setTimeout(hideTooltip, 140);
  }

  function attachTooltip(trigger, readText, focusTarget = trigger) {
    function show(delay) {
      hideTooltip();
      tooltipTarget = trigger;
      tooltipTimer = setTimeout(() => {
        const text = readText();
        if (!text || !trigger.isConnected || !visible(trigger) || moreMenu.matches(":popover-open")) {
          hideTooltip();
          return;
        }
        tooltip.textContent = text;
        trigger.classList.add("tooltip-anchor");
        tooltip.showPopover();
      }, delay);
    }
    trigger.addEventListener("pointerenter", event => { if (event.pointerType !== "touch") show(350); });
    trigger.addEventListener("pointerleave", () => releaseTooltip(trigger));
    focusTarget.addEventListener("focus", () => { if (focusTarget.matches(":focus-visible")) show(0); });
    focusTarget.addEventListener("blur", () => releaseTooltip(trigger));
  }

  tooltip.addEventListener("pointerenter", () => clearTimeout(tooltipTimer), {signal: events.signal});
  tooltip.addEventListener("pointerleave", () => releaseTooltip(tooltipTarget), {signal: events.signal});
  document.addEventListener("keydown", event => {
    if (event.key === "Escape" && tooltip.matches(":popover-open")) hideTooltip();
  }, {signal: events.signal});

  function groupSkillEntries(skills, matches) {
    const ranks = new Map(matches.map((skill, index) => [skill.id, index]));
    const families = Map.groupBy(skills, skill => skill.name.toLowerCase());
    const entries = [];
    for (const family of families.values()) {
      if (!family.some(skill => ranks.has(skill.id))) continue;
      const enabled = family.filter(skill => skill.available && skill.discovery === true);
      const versions = [...Map.groupBy(enabled, skill => skill.pickerName
        ? skill.pickerName.toLowerCase() : skill.equivalence ? JSON.stringify(skill.equivalence) : skill.id).values()];
      const other = [];
      for (const skill of family) {
        if (enabled.includes(skill)) continue;
        if (enabled.length && (!skill.available || skill.discovery === false)) other.push(skill);
        else versions.push([skill]);
      }
      // A disabled sibling belongs under the first available version.
      versions.forEach((members, index) => {
        const inactive = index === 0 ? other : [];
        const rank = Math.min(...[...members, ...inactive].map(skill => ranks.get(skill.id) ?? Infinity));
        if (rank === Infinity) return;
        entries.push({primary: members[0], members, inactive, rank, showSource: versions.length > 1,
          key: members.map(skill => skill.id).sort().join(":")});
      });
    }
    return entries.sort((a, b) => a.rank - b.rank);
  }

  function renderList(changedSelection) {
    const skills = state?.skills ?? [];
    const favorites = new Set(state?.favorites ?? []);
    const recent = state?.recent ?? [];
    const missing = !search && chosen === "favorites" ? state?.missingFavorites ?? [] : [];
    const stale = new Set(missing.map(skill => skill.id));
    const searchWords = search.toLowerCase().split(/\s+/);
    const rows = search ? skills.filter(skill => {
      const metadata = [skill.name, skill.plugin, skill.origin, skill.description, ...(skill.entryPaths ?? [])]
        .join(" ").toLowerCase();
      return searchWords.every(word => metadata.includes(word));
    }) : chosen === "recent" ? recent.map(id => skills.find(skill => skill.id === id)).filter(Boolean)
      : skills.filter(skill => chosen === "all" || (chosen === "favorites" ? favorites.has(skill.id) && !stale.has(skill.id)
        : skill.category === chosen));
    if (list.contains(tooltipTarget)) hideTooltip();
    list.hidden = !chosen && !search;
    if (list.hidden) return;
    if (!rows.length && !missing.length) {
      const empty = document.createElement("li");
      empty.textContent = !state ? "正在读取技能目录" : !search && chosen === "favorites" ? "当前项目还没有收藏"
        : !search && chosen === "recent" ? "当前对话还没有已观测的调用" : "没有匹配的 Skill";
      list.replaceChildren(empty);
      return;
    }
    const restricted = !search && (chosen === "favorites" || chosen === "recent");
    const entries = groupSkillEntries(restricted ? rows : skills, rows);
    const groups = new Map();
    for (const entry of entries) {
      const group = !search && chosen === "recent" ? "" : entry.primary.plugin || "本地 Skill";
      if (!groups.has(group)) groups.set(group, []);
      groups.get(group).push(entry);
    }
    const items = [];
    for (const [name, skillsInGroup] of groups) {
      if (name) {
        const heading = document.createElement("li");
        heading.className = "group";
        heading.textContent = name;
        items.push(heading);
      }
      for (const entry of skillsInGroup) items.push(renderEntry(entry, favorites, changedSelection));
    }
    for (const skill of missing) {
      const row = document.createElement("li");
      row.className = "missing-favorite";
      row.append(skill.name + " · 收藏入口已移除或不可用，请重新选择。 ");
      const path = document.createElement("small");
      path.className = "entry-path";
      path.textContent = skill.path;
      row.append(localButton("移除收藏", () => request("favorite", {id: skill.id, favorite: false}),
        busy || !state.scope), path);
      items.push(row);
    }
    const scroll = list.scrollTop;
    list.replaceChildren(...items);
    list.scrollTop = scroll;
  }

  function renderEntry(entry, favorites, changedSelection) {
    const {primary, members, inactive, key, showSource} = entry;
    const container = document.createElement("li");
    container.className = "skill-entry";
    const selectedId = members.find(skill => state.selected.includes(skill.id))?.id || primary.id;
    const favoriteId = members.find(skill => favorites.has(skill.id))?.id || primary.id;
    const count = members.reduce((total, skill) => total + (skill.entryPaths?.length || 1), 0);
    container.append(renderSkill(primary, {showSource, selectedId, favoriteId, favorite: favorites.has(favoriteId),
      selectionChanged: members.some(skill => skill.id === changedSelection)}));
    if (count === 1 && !inactive.length) return container;

    const details = document.createElement("details");
    details.className = "entry-details";
    details.open = openEntries.has(key);
    const summary = document.createElement("summary");
    summary.textContent = [count > 1 ? `${count} 个入口` : "", inactive.length ? `其他入口 · ${inactive.length}` : ""]
      .filter(Boolean).join(" · ");
    summary.addEventListener("click", () => {
      if (details.open) openEntries.delete(key);
      else openEntries.add(key);
    });
    details.append(summary);
    for (const skill of [...members, ...inactive]) {
      const paths = skill.entryPaths?.length ? skill.entryPaths : [skill.origin || skill.name];
      for (const entryPath of paths) {
        const path = document.createElement("small");
        path.className = "entry-path";
        path.textContent = entryPath + (skill.discovery === false || !skill.available ? " · 未启用" : "");
        details.append(path);
      }
    }
    container.append(details);
    return container;
  }

  function renderSkill(skill, {favorite, selectionChanged, showSource, selectedId, favoriteId}) {
    const row = document.createElement("div");
    row.className = "skill";
    const label = document.createElement("label");
    const checked = document.createElement("input");
    checked.type = "checkbox";
    checked.checked = state.selected.includes(selectedId);
    row.classList.toggle("is-selected", checked.checked);
    row.classList.toggle("selection-changed", selectionChanged);
    const savingSelection = selectedId === pendingSelection;
    if (savingSelection) row.setAttribute("aria-busy", "true");
    if (savingSelection || selectionChanged) {
      const phase = (document.timeline.currentTime ?? 0) % checkboxSpinDuration;
      row.style.setProperty("--checkbox-spin-offset", `${-phase}ms`);
    }
    checked.disabled = busy || !state.scope || !skill.available || skill.policy === "off" ||
      (!checked.checked && skill.discovery === false);
    checked.addEventListener("change", () => request("select", {id: selectedId, selected: checked.checked}));
    const name = document.createElement("span");
    name.className = "skill-name";
    const titleLine = document.createElement("span");
    titleLine.className = "skill-title-line";
    const title = document.createElement("span");
    title.className = "skill-title";
    title.textContent = skill.name;
    titleLine.append(title);
    const description = typeof skill.description === "string" ? skill.description.replace(/\s+/g, " ").trim() : "";
    if (description) {
      const summary = document.createElement("small");
      summary.className = "skill-description";
      summary.textContent = description;
      summary.setAttribute("aria-hidden", "true");
      titleLine.append(summary);
    }
    name.append(titleLine);
    if (showSource) {
      const source = document.createElement("small");
      source.className = "skill-source";
      source.textContent = skill.plugin || skill.entryPaths?.[0] || skill.origin;
      name.append(source);
    }
    label.append(checked, name);
    const sourceDescription = [...new Set([skill.plugin, skill.origin, ...(skill.entryPaths ?? [])].filter(Boolean))].join(" · ");
    const detail = [description, sourceDescription].filter(Boolean).join("\n\n");
    checked.setAttribute("aria-label", skill.name);
    if (detail) {
      checked.setAttribute("aria-description", detail);
      attachTooltip(label, () => detail, checked);
    }
    const actual = document.createElement("small");
    actual.textContent = !skill.available ? "入口不可用"
      : skill.discovery === false ? "发现检查：未启用" : skill.discovery !== true ? "发现状态未核对"
      : skill.policy === "off" ? "工具栏偏好：跳过" : "发现检查：可用";
    if (skill.draftIssue && skill.policy !== "off") {
      actual.textContent = "可用 · 同名，无法直接填入";
      actual.tabIndex = 0;
      actual.setAttribute("aria-description", skill.draftIssue);
      attachTooltip(actual, () => skill.draftIssue);
    }
    const favoriteLabel = favorite ? "取消收藏" : "收藏";
    const favoriteButton = setIcon(localButton("",
      () => request("favorite", {id: favoriteId, favorite: !favorite}), busy || !state.scope || (!favorite && !skill.available)),
      "star", favoriteLabel + " " + skill.name, favoriteLabel);
    favoriteButton.classList.add("favorite-skill");
    favoriteButton.setAttribute("aria-pressed", String(favorite));
    row.append(label, actual, favoriteButton);
    if (features.draft) {
      row.append(setIcon(localButton("", () => request("invoke", {id: skill.id}),
        busy || !state.scope || skill.discovery !== true || skill.policy === "off" || Boolean(skill.draftIssue)),
      "insert", "填入输入框"));
    }
    return row;
  }

  function renderPanel(changedSelection) {
    if (!integrated) return;
    changedView = false;
    caption.textContent = state?.project || (features.session ? "选择本地对话" : "当前构建支持目录浏览");
    caption.classList.toggle("project-name", Boolean(state?.project));
    stopButton.disabled = busy;
    const browse = [["all", "全部", "grid"], ["favorites", "收藏", "star"], ["recent", "最近使用", "recent"]];
    browseControls.replaceChildren(...browse.map(([key, label, glyph]) => {
      const button = setIcon(localButton("", () => {
        filter.value = search = "";
        choose(key);
        renderPanel();
      }, key !== "all" && !state?.scope), glyph, label);
      button.setAttribute("aria-pressed", String(chosen === key));
      return button;
    }));
    const picked = (state?.skills ?? []).filter(skill => state.selected.includes(skill.id));
    const pickedScroll = selectedChips.scrollLeft;
    selectedChips.replaceChildren(...picked.map(skill => {
      const label = "取消选择 " + skill.name;
      const chip = localButton("", () => request("select", {id: skill.id, selected: false}), busy);
      const name = document.createElement("span");
      name.className = "selected-name";
      name.textContent = skill.name;
      chip.append(name, actionFace("remove", "取消"));
      chip.setAttribute("aria-label", label);
      if (skill.id === changedSelection) chip.classList.add("selection-arriving");
      return chip;
    }));
    selectedChips.scrollLeft = pickedScroll;
    if (features.draft) {
      browseControls.append(setIcon(localButton("", () => request("prepare", {quick: true}),
        busy || !state?.scope || !picked.length || picked.some(skill => skill.discovery !== true || skill.draftIssue)),
      "insert", "填入所选"));
    }
    statusLine.textContent = note || (features.session ? state?.status : "") || "";
    const evidence = state?.audit ?? [];
    const latest = state?.latestTurn;
    const relevant = latest ? evidence.filter(item => item.turn === latest) : evidence;
    const runtime = relevant.find(item => item.kind === "explicit" || item.kind === "implicit");
    const selfReport = relevant.some(item => item.kind === "self_report");
    const auditCaption = latest ? "最近一轮" : "调用记录";
    const collecting = Boolean(state?.auditEnabled);
    auditDetails.hidden = !state?.scope;
    auditSummary.textContent = runtime
      ? auditCaption + " · " + runtime.skill + " · " + evidenceLabels[runtime.kind]
      : auditCaption + (collecting ? " · 暂未观测到调用" : " · 本次未采集") + (selfReport ? " · 有模型自报" : "");
    auditStatus.hidden = Boolean(runtime) && collecting;
    auditStatus.textContent = collecting
      ? "等待当前聊天的 Skill 调用事件。"
      : state?.auditStatus || "本次启动未开启 Skill 调用事件采集。";
    auditItems.hidden = !evidence.length;
    const turns = new Map();
    if (latest) turns.set(latest, []);
    for (const item of evidence) {
      if (!turns.has(item.turn)) turns.set(item.turn, []);
      turns.get(item.turn).push(item);
    }
    const history = [];
    for (const [turn, items] of turns) {
      if (!items.length) continue;
      const heading = document.createElement("li");
      heading.className = "group";
      heading.textContent = turn === latest ? "最近一轮" : "历史轮次 · " + turn.slice(-8);
      attachTooltip(heading, () => turn);
      history.push(heading);
      for (const item of items) {
        const row = document.createElement("li");
        row.textContent = item.skill + " · " + evidenceLabels[item.kind] + (item.plugin ? " · " + item.plugin : "");
        history.push(row);
      }
    }
    if (auditItems.contains(tooltipTarget)) hideTooltip();
    auditItems.replaceChildren(...history);
    reportName.disabled = reportButton.disabled = busy || !state?.scope;
    renderList(changedSelection);
    renderDraftStatus();
  }

  function choose(category) {
    chosen = chosen === category ? "" : category;
    for (const item of navigation.children) {
      item.setAttribute("aria-pressed", String(item.dataset.category === chosen));
    }
  }

  filter.addEventListener("input", () => {
    search = filter.value.trim();
    renderList();
  }, {signal: events.signal});

  function sameContext(context) {
    const fresh = observeContext();
    return context?.[0] === fresh.epoch && context?.[1] === fresh.thread;
  }

  function getRequest() {
    const context = observeContext();
    if (changedView) renderPanel();
    const request = pending;
    pending = null;
    return {context, owner, request, hostContext, dismissed, layout: inspect()};
  }

  function setView(next, message) {
    if (next?.context && !sameContext(next.context)) return false;
    if (next && next.owner !== owner && next.hasSession) return false;
    const changedSelection = pendingSelection !== null && state && next &&
      state.selected.includes(pendingSelection) !== next.selected.includes(pendingSelection) ? pendingSelection : undefined;
    pendingSelection = null;
    state = next;
    busy = false;
    if (message !== null) {
      note = newDraftConfirmed ? "" : message;
      newDraftConfirmed = false;
    }
    renderPanel(changedSelection);
    return true;
  }

  const chipSelector = "span[skill-mention-name][skill-mention-path]";
  const pickerChipSelector = chipSelector + ", span[app-mention-name][app-mention-path]";
  const pickerSelector = '[data-mention-section-id="skills-and-apps"] [data-mention-section-items] > button[data-list-navigation-item]';
  const pickerName = value => value.normalize("NFKC").trim().toLowerCase().replace(/[\s_-]+/g, "-");

  function matchingPickerOption(name, label) {
    const segments = name.split(":");
    const titles = new Set([name, segments.at(-1), label].filter(Boolean).map(pickerName));
    const rows = Array.from(document.querySelectorAll(pickerSelector)).filter(option => {
      const [title] = option.innerText.trim().split("\n");
      return visible(option) && !option.disabled && titles.has(pickerName(title));
    });
    if (segments.length === 1) return rows[0];
    const qualified = rows.find(option => {
      const lines = option.innerText.trim().split("\n");
      return pickerName(lines[0]) === pickerName(name) ||
        pickerName(lines.at(-1)).endsWith("-" + pickerName(segments[0]));
    });
    return qualified || (rows.length === 1 ? rows[0] : null);
  }

  function deletePickerQuery(editor, query) {
    const walker = document.createTreeWalker(editor, NodeFilter.SHOW_TEXT);
    let tail = null;
    for (let node = walker.nextNode(); node; node = walker.nextNode()) tail = node;
    if (!tail || !tail.data.replaceAll("\u00a0", " ").endsWith(query)) return;
    const range = document.createRange();
    range.setStart(tail, tail.length - query.length);
    range.setEnd(tail, tail.length);
    deleteDraftRange(range);
  }

  function deleteDraftRange(range) {
    const selection = window.getSelection();
    selection?.removeAllRanges();
    selection?.addRange(range);
    if (selection) document.execCommand("delete");
  }

  async function appendPickerDraft(context, editor, text, mentions) {
    const active = () => sameContext(context) && editor.isConnected && document.activeElement === editor;
    const matchesChip = (chip, name) => chip.getAttribute("skill-mention-name")?.toLowerCase() === name.toLowerCase()
      && Boolean(chip.getAttribute("skill-mention-path"));
    const limit = performance.now() + 4000;
    for (const {name, label} of mentions) {
      if (performance.now() >= limit || !active() || typeof name !== "string" ||
          !/^[a-z0-9][a-z0-9_-]*(?::[a-z0-9][a-z0-9_-]*)?$/i.test(name)) {
        return false;
      }
      const existing = Array.from(editor.querySelectorAll(chipSelector)).find(chip => matchesChip(chip, name));
      if (existing) {
        const path = existing.getAttribute("skill-mention-path");
        draftSelections.set(path, {name, path});
        continue;
      }
      const separator = editor.textContent && !/\s$/.test(editor.innerText) ? " " : "";
      const query = separator + "$" + name;
      window.getSelection().collapse(editor, editor.childNodes.length);
      if (!document.execCommand("insertText", false, query)) return false;
      const deadline = Math.min(limit, performance.now() + 3500);
      let option;
      while (performance.now() < deadline && active() && editor.innerText.trimEnd().endsWith("$" + name)) {
        option = matchingPickerOption(name, label);
        if (option) break;
        await new Promise(resolve => setTimeout(resolve, 50));
      }
      if (!option || !active()) {
        if (active()) deletePickerQuery(editor, query);
        return false;
      }
      const before = new Set(editor.querySelectorAll(pickerChipSelector));
      option.click();
      await new Promise(resolve => setTimeout(resolve, 55));
      if (!active()) return false;
      const inserted = Array.from(editor.querySelectorAll(pickerChipSelector)).filter(node => !before.has(node));
      const chip = inserted.find(node => matchesChip(node, name));
      if (!chip) {
        if (editor.innerText.trimEnd().endsWith("$" + name)) {
          deletePickerQuery(editor, query);
        } else if (inserted.length === 1) {
          const range = document.createRange();
          range.selectNode(inserted[0]);
          deleteDraftRange(range);
        }
        return false;
      }
      const path = chip.getAttribute("skill-mention-path");
      draftSelections.set(path, {name, path});
    }
    const body = text.split("\n").slice(1).join("\n").trim();
    if (body) {
      window.getSelection().collapse(editor, editor.childNodes.length);
      if (!document.execCommand("insertText", false, "\n\n" + body)) return false;
    }
    newDraftConfirmed = true;
    renderDraftStatus();
    return true;
  }

  async function appendDraft(context, text, mentions) {
    if (!features.draft || !sameContext(context) || typeof text !== "string" || !text || text.length > 4096) return false;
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

    if (features.pickerDraft) return appendPickerDraft(context, editor, text, mentions);
    if (!features.nameDraft || mentions.some(mention => mention.reference)) return false;
    const count = ({name}) => draftNames(editor).filter(value => value === name).length;
    const before = mentions.map(count);
    if (!document.execCommand("insertText", false, prefix + text)) return false;
    await Promise.race([
      new Promise(resolve => requestAnimationFrame(() => requestAnimationFrame(resolve))),
      new Promise(resolve => setTimeout(resolve, 450)),
    ]);
    const confirmed = sameContext(context) && mentions.every((mention, index) => count(mention) > before[index]);
    if (confirmed) {
      for (const mention of mentions) draftSelections.set(mention.path, mention);
      newDraftConfirmed = true;
      renderDraftStatus();
    }
    return confirmed;
  }

  function draftNames(editor) {
    return Array.from((editor?.innerText || "").matchAll(/(?:^|\s)\$((?:[A-Za-z0-9][A-Za-z0-9_-]*:)?[A-Za-z0-9][A-Za-z0-9_-]*)(?=\s|$)/g),
      match => match[1]);
  }

  function renderDraftStatus() {
    const active = draftSelections.size && findAnchor().anchor;
    const editor = active ? Array.from(active.querySelectorAll('[contenteditable="true"]')).find(visible) : null;
    const chips = editor?.querySelectorAll("[skill-mention-path]") ?? [];
    const paths = new Set(Array.from(chips, chip => chip.getAttribute("skill-mention-path")));
    const literals = features.nameDraft && !features.pickerDraft ? new Set(draftNames(editor)) : null;
    const names = [...draftSelections.values()]
      .filter(({name, path}) => literals ? literals.has(name) : paths.has(path))
      .map(({name}) => name);
    const text = names.length ? "用户指定 · " + names.join("、") + " · 草稿待发送" : "";
    if (draftStatus.textContent !== text) draftStatus.textContent = text;
    if (draftStatus.hidden !== !text) draftStatus.hidden = !text;
  }
  for (const [category, label, glyph] of categories) {
    const button = document.createElement("button");
    button.type = "button";
    button.dataset.category = category;
    setIcon(button, glyph, label);
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => {
      choose(category);
      if (integrated) {
        filter.value = search = "";
        renderPanel();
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
    if (integrated) renderDraftStatus();
  }

  function schedule() {
    if (integrated) observeContext();
    if (timer === undefined) timer = setTimeout(align, 120);
  }

  const observer = new MutationObserver(schedule);
  observer.observe(document.body, {
    childList: true, subtree: true, attributes: true, attributeFilter: ["class", "style", "hidden", "contenteditable", "aria-hidden",
      "data-app-action-sidebar-thread-active", "data-app-action-sidebar-thread-id",
      "data-app-action-sidebar-thread-host-id", "data-above-composer-conversation-id", "skill-mention-path"],
  });
  window.addEventListener("resize", schedule, { signal: events.signal });
  const contentObserver = new ResizeObserver(() => resizeContent());
  if (integrated) {
    contentObserver.observe(contentBody);
    reducedMotion.addEventListener("change", () => resizeContent(false), {signal: events.signal});
  }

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
    contentObserver.disconnect();
    contentAnimation?.cancel();
    events.abort();
    clearTimeout(timer);
    hideTooltip();
    toolbar.remove();
    delete globalThis[stateKey];
    return !toolbar.isConnected;
  }

  function reloadState() {
    if (!integrated || busy || pending || dismissed) return null;
    return {chosen, search, state, note, focused, epoch, draftSelections, openEntries: Array.from(openEntries),
      collapsed: content.inert, auditOpen: auditDetails.open, searchFocused: shadow.activeElement === filter};
  }

  function restoreReloadState(saved) {
    choose(saved.chosen);
    filter.value = search = saved.search;
    setCollapsed(saved.collapsed, false);
    auditDetails.open = saved.auditOpen;
    focused = saved.focused;
    epoch = saved.epoch;
    const current = observeContext();
    if (current.thread === saved.focused && current.epoch === saved.epoch) {
      state = saved.state;
      note = saved.note;
      for (const key of saved.openEntries ?? []) openEntries.add(key);
      for (const [path, mention] of saved.draftSelections) {
        draftSelections.set(path, typeof mention === "string" ? {name: mention, path} : mention);
      }
    }
    renderPanel();
    resizeContent(false);
    if (saved.searchFocused && !content.inert) filter.focus();
    return true;
  }

  globalThis[stateKey] = { inspect, dispose, getRequest, setView, appendDraft, reloadState, restoreReloadState };
  if (integrated) renderPanel();
  align();
  if (integrated) resizeContent(false);
  return inspect();
})();
