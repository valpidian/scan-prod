document.addEventListener("DOMContentLoaded", () => {
  const token = document.querySelector('meta[name="csrf-token"]')?.getAttribute("content");
  if (token && window.fetch && !window.__csrfWrappedFetch) {
    const originalFetch = window.fetch.bind(window);
    window.fetch = (input, init = {}) => {
      const next = { ...init, headers: new Headers(init.headers || {}) };
      const method = String(next.method || "GET").toUpperCase();
      if (!["GET", "HEAD", "OPTIONS", "TRACE"].includes(method)) {
        next.headers.set("X-CSRFToken", token);
      }
      return originalFetch(input, next);
    };
    window.__csrfWrappedFetch = true;
  }

  const sidebar = document.querySelector(".app-sidebar");
  if (sidebar) {
    sidebar.dataset.ready = "true";
  }
});
