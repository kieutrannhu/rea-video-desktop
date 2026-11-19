// Sidebar collapse. Step 6 persists this in settings.json (ui.sidebar_collapsed); until then it is
// kept per window in localStorage, wrapped in try/catch because storage can be unavailable.
(function () {
  const side = document.getElementById("side");
  const btn = document.getElementById("collapse");
  if (!side || !btn) return;
  function set(on) {
    side.classList.toggle("collapsed", on);
    const label = on ? btn.dataset.expand : btn.dataset.collapse;
    btn.title = label;
    btn.setAttribute("aria-label", label);
    try { localStorage.setItem("sidebarCollapsed", on ? "1" : "0"); } catch (e) { /* ignore */ }
  }
  btn.addEventListener("click", () => set(!side.classList.contains("collapsed")));
  try { if (localStorage.getItem("sidebarCollapsed") === "1") set(true); } catch (e) { /* ignore */ }
})();
