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
    if (!path) return;
    if (!pathInput) { showToast(document.body.dataset.dropHere); return; } // dropped on another screen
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
    ok.textContent = box.dataset.ok || "OK";
    const no = document.createElement("button");
    no.className = "btn";
    no.textContent = box.dataset.cancel || "Cancel";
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
  async function copyText(text) {
    try {
      await navigator.clipboard.writeText(text);
      return true;
    } catch (err) {
      // Some webviews block the async clipboard API: fall back to a hidden textarea.
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.setAttribute("readonly", "");
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.append(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    }
  }
  document.body.addEventListener("click", async (e) => {
    const btn = e.target.closest("[data-copy]");
    if (!btn) return;
    if (await copyText(btn.dataset.copy)) showToast(toast.dataset.copied);
  });

  // ---- result screen: tabs, filters, long prompts --------------------------------------------
  document.body.addEventListener("click", (e) => {
    const tab = e.target.closest("[data-tab]");
    if (tab) {
      document.querySelectorAll("[data-tab]").forEach((b) => b.classList.toggle("on", b === tab));
      document.querySelectorAll(".tabp").forEach((p) => { p.hidden = p.id !== tab.dataset.tab; });
      const frame = document.querySelector("#" + tab.dataset.tab + " iframe[data-src]");
      if (frame && !frame.src) frame.src = frame.dataset.src; // load the big report only when asked
      return;
    }
    const filter = e.target.closest("[data-filter]");
    if (filter) {
      document.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("on", b === filter));
      const f = filter.dataset.filter;
      document.querySelectorAll(".shot").forEach((card) => {
        card.hidden = !(f === "all" || (f === "low" && card.dataset.low === "1") ||
                        (f.startsWith("made:") && card.dataset.made === f.slice(5)));
      });
      return;
    }
    const more = e.target.closest("[data-toggle-prompt]");
    if (more) {
      const box = more.closest(".body").querySelector(".prompt");
      const open = box.classList.toggle("open");
      more.textContent = open ? more.dataset.less : more.dataset.more;
    }
  });

  // Web links (e.g. in the remake plan) open in the default browser, never inside the app window.
  document.body.addEventListener("click", (e) => {
    const a = e.target.closest("a[href]");
    if (!a || !/^https?:\/\//i.test(a.getAttribute("href"))) return;
    try { if (new URL(a.href).origin === location.origin) return; } catch (err) { return; }
    e.preventDefault();
    if (window.pywebview && window.pywebview.api && window.pywebview.api.open_url) {
      window.pywebview.api.open_url(a.href);
    } else {
      window.open(a.href, "_blank", "noopener");
    }
  });

  // Flash messages fade out on their own.
  document.body.addEventListener("htmx:afterSwap", (e) => {
    const flash = e.detail.target.querySelector && e.detail.target.querySelector(".flash");
    if (flash) setTimeout(() => flash.remove(), 6000);
  });
})();
