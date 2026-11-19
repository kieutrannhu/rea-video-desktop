// Small glue for the window. Page updates are done by htmx; this file only handles what htmx can't:
// the sidebar toggle, choosing a video (native file dialog / drag and drop via pywebview), our own
// confirm dialog (native confirm() is not reliable inside every webview) and copy feedback.
(function () {
  "use strict";

  // ---- sidebar collapse, saved in settings.json -----------------------------------------------
  const side = document.getElementById("side");
  const toggle = document.getElementById("collapse");
  if (side && toggle) {
    toggle.addEventListener("click", () => {
      const on = !side.classList.contains("collapsed");
      side.classList.toggle("collapsed", on);
      const label = on ? toggle.dataset.expand : toggle.dataset.collapse;
      toggle.title = label;
      toggle.setAttribute("aria-label", label);
      htmx.ajax("POST", "/ui/sidebar", { values: { collapsed: on ? "1" : "0" }, swap: "none" });
    });
  }

  // ---- choosing a video ----------------------------------------------------------------------
  const pathInput = document.getElementById("path");
  function setVideo(path) {
    if (!pathInput || !path) return;
    pathInput.value = path;
    const name = path.split(/[\\/]/).pop();
    const chosen = document.getElementById("chosen");
    document.getElementById("chosen-name").textContent = name;
    chosen.hidden = false;
  }
  // Called from Python (desktop.py) when a file is dropped on the window: only pywebview knows the full path.
  window.reaSetVideo = setVideo;

  const pick = document.getElementById("pick");
  if (pick) {
    pick.addEventListener("click", async () => {
      if (window.pywebview && window.pywebview.api && window.pywebview.api.pick_video) {
        const path = await window.pywebview.api.pick_video();
        if (path) setVideo(path);
      } else if (pathInput) {
        pathInput.focus();
      }
    });
  }

  const drop = document.getElementById("drop");
  if (drop) {
    ["dragenter", "dragover"].forEach((ev) =>
      drop.addEventListener(ev, (e) => { e.preventDefault(); drop.classList.add("over"); }));
    ["dragleave", "drop"].forEach((ev) =>
      drop.addEventListener(ev, () => drop.classList.remove("over")));
    drop.addEventListener("drop", (e) => {
      e.preventDefault();
      // In a plain browser there is no full path; inside the app desktop.py receives the drop instead.
      if (!window.pywebview) document.getElementById("drop-browser-only").hidden = false;
    });
  }

  // ---- confirm dialog for hx-confirm ---------------------------------------------------------
  document.body.addEventListener("htmx:confirm", (evt) => {
    const question = evt.detail.question;
    if (!question) return;
    evt.preventDefault();
    const box = document.getElementById("dialog");
    box.innerHTML = "";
    const dlg = document.createElement("dialog");
    dlg.className = "modal";
    const p = document.createElement("p");
    p.textContent = question; // text only: names can come from a video file
    const row = document.createElement("div");
    row.className = "row";
    const ok = document.createElement("button");
    ok.className = "btn primary";
    ok.textContent = "OK";
    const no = document.createElement("button");
    no.className = "btn";
    no.textContent = document.documentElement.lang === "vi" ? "Thôi" : "Cancel";
    row.append(ok, no);
    dlg.append(p, row);
    box.append(dlg);
    dlg.showModal();
    ok.addEventListener("click", () => { dlg.close(); box.innerHTML = ""; evt.detail.issueRequest(true); });
    no.addEventListener("click", () => { dlg.close(); box.innerHTML = ""; });
  });

  // ---- copy buttons and toast ----------------------------------------------------------------
  const toast = document.getElementById("toast");
  function showToast(text) {
    if (!toast) return;
    toast.textContent = text;
    toast.classList.add("show");
    setTimeout(() => toast.classList.remove("show"), 2000);
  }
  document.body.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-copy]");
    if (!btn) return;
    try {
      await navigator.clipboard.writeText(btn.dataset.copy);
      showToast(toast.dataset.copied);
    } catch (err) { /* clipboard blocked: nothing to do */ }
  });

  // Flash messages fade out on their own.
  document.body.addEventListener("htmx:afterSwap", (e) => {
    const flash = e.detail.target.querySelector && e.detail.target.querySelector(".flash");
    if (flash) setTimeout(() => flash.remove(), 6000);
  });
})();
