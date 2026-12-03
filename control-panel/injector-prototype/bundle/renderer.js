(() => {
  "use strict";

  const marker = "data-personal-skills-fixture-toolbar";
  const categories = [
    ["Learning", "学习"], ["Development", "开发"], ["Research", "研究"],
    ["Office", "办公"], ["Design", "设计"], ["Management", "管理"],
  ];
  const styles = `
    :host { display: block; color: #1e302a }
    section { border: 1px solid #bccfc2; border-radius: 12px; padding: 12px; background: #eaf2eb }
    h2 { margin: 0 0 9px; font: 600 15px/1.25 system-ui, sans-serif }
    nav { display: grid; grid-template-columns: repeat(auto-fit, minmax(77px, 1fr)); gap: 5px }
    button { padding: 6px 4px; border: 1px solid #c4d6ca; border-radius: 7px; background: white;
      color: inherit; font: 13px/1.45 system-ui, sans-serif; cursor: pointer }
    button:hover, button[aria-pressed=true] { background: #d2e7d8; border-color: #5f8972 }
    button:focus-visible { outline: 2px solid #17684d; outline-offset: 1px }
    p { margin: 7px 0 0; font: 13px/1.45 system-ui, sans-serif; color: #3b5147 }
  `;

  function toolbar(revision) {
    const element = document.createElement("div");
    element.setAttribute(marker, String(revision));
    const shadow = element.attachShadow({ mode: "open" });
    const style = document.createElement("style");
    style.textContent = styles;
    const section = document.createElement("section");
    section.setAttribute("aria-label", "Personal Skills 样例工具栏");
    const heading = document.createElement("h2");
    heading.textContent = "Personal Skills";
    const nav = document.createElement("nav");
    nav.setAttribute("aria-label", "技能分类");
    const caption = document.createElement("p");
    caption.textContent = "选择分类以测试交互。";
    caption.setAttribute("aria-live", "polite");
    const events = new AbortController();
    for (const [name, label] of categories) {
      const button = document.createElement("button");
      button.type = "button";
      button.textContent = label;
      button.setAttribute("aria-label", `${label} ${name}`);
      button.setAttribute("aria-pressed", "false");
      button.addEventListener("click", () => {
        for (const item of nav.children) item.setAttribute("aria-pressed", String(item === button));
        caption.textContent = `${name} · 样例分类`;
      }, { signal: events.signal });
      nav.append(button);
    }
    section.append(heading, nav, caption);
    shadow.append(style, section);
    return {
      element,
      dispose() {
        events.abort();
        element.remove();
      },
    };
  }

  function createRuntime(workspace, report, createToolbar = toolbar) {
    const root = document.documentElement;
    const parent = workspace.parentElement;
    let instance = null;
    let observer = null;
    let frame = null;
    let revision = 0;

    const compatible = () => (location.protocol === "file:" || location.href === "https://personal-skills.invalid/panel")
      && root.dataset.host === "personal-skills-fixture" && root.dataset.build === "fixture-1"
      && root.dataset.protocol === "1" && workspace.parentElement === parent && workspace.isConnected;

    function removeToolbar() {
      instance?.dispose();
      instance = null;
    }

    function stop(state = "stopped") {
      observer?.disconnect();
      observer = null;
      if (frame !== null) cancelAnimationFrame(frame);
      frame = null;
      removeToolbar();
      report(state, revision);
    }

    function reconcile() {
      frame = null;
      if (!compatible()) {
        stop("incompatible");
        return;
      }
      if (root.dataset.install !== "enabled") {
        stop("disabled");
        return;
      }
      const composers = [...workspace.children].filter((node) => node.hasAttribute("data-fixture-composer"));
      const foreign = [...workspace.children].some((node) => (
        node.hasAttribute(marker) && node !== instance?.element
      ));
      if (foreign || composers.length > 1) {
        stop("conflict");
        return;
      }
      if (!composers.length || composers[0].getClientRects().length === 0) {
        removeToolbar();
        report("waiting", revision);
        return;
      }
      const composer = composers[0];
      if (composer.tagName !== "FORM" || !composer.querySelector("textarea")
        || !composer.querySelector('button[type="submit"]')) {
        stop("incompatible");
        return;
      }
      if (!instance) instance = createToolbar(revision);
      if (composer.previousElementSibling !== instance.element) composer.before(instance.element);
      report("mounted", revision);
    }

    function start() {
      if (!compatible() || root.dataset.install !== "enabled") {
        stop(compatible() ? "disabled" : "incompatible");
        return;
      }
      if (observer) return;
      revision += 1;
      observer = new MutationObserver(() => {
        if (frame === null) frame = requestAnimationFrame(reconcile);
      });
      observer.observe(workspace, {
        subtree: true, childList: true, attributes: true,
        attributeFilter: ["data-fixture-composer", marker, "class", "style", "hidden", "type"],
      });
      observer.observe(parent, { childList: true });
      observer.observe(root, {
        attributes: true, attributeFilter: ["data-host", "data-build", "data-protocol", "data-install"],
      });
      reconcile();
    }

    function reload() {
      stop();
      start();
    }

    return Object.freeze({ start, stop, reload });
  }

  Object.defineProperty(window, "createPersonalSkillsFixtureRuntime", { value: createRuntime });
})();
