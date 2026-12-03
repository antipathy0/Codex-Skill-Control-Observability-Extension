(() => {
  "use strict";

  const workspace = document.getElementById("fixture-workspace");
  const output = document.getElementById("runtime-status");
  const mount = document.getElementById("mount");
  const reload = document.getElementById("reload");
  const stop = document.getElementById("stop");
  const messages = {
    mounted: "已挂载",
    stopped: "已停用",
    disabled: "安装已停用。请在 Loader 启用后重新打开。",
    waiting: "等待测试输入区",
    conflict: "存在重复输入区或未知工具栏，已停止挂载。",
    incompatible: "宿主版本、协议或输入区结构不匹配，已停止挂载。",
  };
  const runtime = window.createPersonalSkillsFixtureRuntime(workspace, (state, revision) => {
    output.dataset.state = state;
    output.textContent = state === "mounted" ? `${messages[state]} · 渲染修订 ${revision}` : messages[state];
    mount.disabled = ["mounted", "waiting", "disabled"].includes(state);
    stop.disabled = !["mounted", "waiting"].includes(state);
    reload.disabled = state === "disabled";
  });

  mount.addEventListener("click", runtime.start);
  reload.addEventListener("click", runtime.reload);
  stop.addEventListener("click", () => runtime.stop());
  workspace.addEventListener("submit", (event) => {
    if (!event.target.matches("form[data-fixture-composer]")) return;
    event.preventDefault();
    const fields = new FormData(event.target);
    const value = String(fields.get("message") ?? "").trim();
    if (value) {
      const prefix = fields.get("mode") === "带前缀" ? "测试回显 · " : "";
      document.getElementById("message-log").textContent = prefix + value;
      event.target.reset();
    }
  });
  let resumeAfterHide = false;
  window.addEventListener("pagehide", () => {
    resumeAfterHide = ["mounted", "waiting"].includes(output.dataset.state);
    runtime.stop();
  });
  window.addEventListener("pageshow", (event) => {
    if (event.persisted && resumeAfterHide) runtime.start();
  });
  runtime.start();
})();
