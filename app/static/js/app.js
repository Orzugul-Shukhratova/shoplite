/* ShopLite client-side helpers.
 *
 * The server renders each page's layout with Jinja2. Everything that loads
 * or changes after that (catalogue, cart, orders, admin tables) comes from
 * the REST API through fetch() and is added to the page with DOM methods.
 *
 * Dynamic text always goes through textContent, never innerHTML, so data
 * stored in the database cannot be interpreted as markup. That is the
 * client-side half of the XSS defence; Jinja2 autoescaping is the other.
 */
const ShopLite = (() => {
  "use strict";

  const KEYS = { access: "shoplite.access", refresh: "shoplite.refresh", user: "shoplite.user" };

  // --- session -------------------------------------------------------------

  function session() {
    const accessToken = localStorage.getItem(KEYS.access);
    const refreshToken = localStorage.getItem(KEYS.refresh);
    if (!accessToken || !refreshToken) return null;
    let user = null;
    try {
      user = JSON.parse(localStorage.getItem(KEYS.user) || "null");
    } catch (err) {
      user = null;
    }
    return { accessToken, refreshToken, user };
  }

  function saveSession(data) {
    localStorage.setItem(KEYS.access, data.access_token);
    localStorage.setItem(KEYS.refresh, data.refresh_token);
    localStorage.setItem(KEYS.user, JSON.stringify(data.user || null));
  }

  function logout() {
    Object.values(KEYS).forEach((key) => localStorage.removeItem(key));
    renderSessionLinks();
    updateCartBadge();
  }

  /* Server-side sign-out: asks the API to revoke the refresh token so it
   * cannot mint new access tokens, then forgets the session on this device. */
  async function signOut() {
    const current = session();
    if (current) await send("POST", "/api/auth/logout", undefined, current.refreshToken);
    logout();
  }

  // --- API calls -----------------------------------------------------------

  async function send(method, url, body, token) {
    const headers = {};
    if (body !== undefined) headers["Content-Type"] = "application/json";
    if (token) headers.Authorization = "Bearer " + token;
    try {
      const res = await fetch(url, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
      });
      const data = await res.json().catch(() => null);
      return { status: res.status, ok: res.ok, data };
    } catch (err) {
      return {
        status: 0,
        ok: false,
        data: { message: "Cannot reach the server. Check your connection and try again." },
      };
    }
  }

  /* Authenticated request. Access tokens last 15 minutes, so an expired one
   * is exchanged for a fresh one through the refresh endpoint and the
   * request is retried once before the user is signed out. */
  async function api(method, url, body) {
    const current = session();
    if (!current) return { status: 401, ok: false, data: { message: "Please log in." } };

    let result = await send(method, url, body, current.accessToken);
    if (result.status === 401) {
      const renewed = await send("POST", "/api/auth/refresh", undefined, current.refreshToken);
      if (!renewed.ok || !renewed.data) {
        logout();
        return result;
      }
      localStorage.setItem(KEYS.access, renewed.data.access_token);
      result = await send(method, url, body, renewed.data.access_token);
      if (result.status === 401) logout();
    }
    return result;
  }

  /* Page-level access control. The API enforces it on every request; this
   * only stops a visitor without a session seeing an empty protected page. */
  function requireUser(role) {
    const current = session();
    if (!current) {
      const next = location.pathname + location.search;
      location.replace("/login?next=" + encodeURIComponent(next));
      return null;
    }
    if (role && (!current.user || current.user.role !== role)) {
      location.replace("/");
      return null;
    }
    return current;
  }

  // --- DOM helpers ---------------------------------------------------------

  function el(tag, attrs = {}, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(attrs)) {
      if (value === null || value === undefined || value === false) continue;
      if (key === "class") node.className = value;
      else if (key.startsWith("on") && typeof value === "function") {
        node.addEventListener(key.slice(2), value);
      } else node.setAttribute(key, value);
    }
    for (const child of children.flat(Infinity)) {
      if (child === null || child === undefined || child === false) continue;
      node.append(child instanceof Node ? child : document.createTextNode(String(child)));
    }
    return node;
  }

  function toast(message, kind = "info") {
    const holder = document.getElementById("toasts");
    if (!holder) return;
    const icons = {
      success: "check-circle",
      danger: "exclamation-triangle",
      warning: "exclamation-triangle",
      info: "info-circle",
    };
    const node = el("div", { class: `toast align-items-center text-bg-${kind} border-0`, role: "alert" },
      el("div", { class: "d-flex" },
        el("div", { class: "toast-body" },
          el("i", { class: `bi bi-${icons[kind] || icons.info} me-2` }), message),
        el("button", {
          type: "button",
          class: "btn-close btn-close-white me-2 m-auto",
          "data-bs-dismiss": "toast",
          "aria-label": "Close",
        })));
    holder.append(node);
    node.addEventListener("hidden.bs.toast", () => node.remove());
    bootstrap.Toast.getOrCreateInstance(node, { delay: 4500 }).show();
  }

  /* Show a server-side validation result inside a form: the general message
   * in the form's error area and each field message under its input. */
  function formError(form, result) {
    const data = result && result.data ? result.data : {};
    const holder = form.querySelector("[data-form-error]");
    if (holder) {
      holder.replaceChildren(
        el("div", { class: "alert alert-danger py-2 mb-0", role: "alert" },
          data.message || "Something went wrong. Please try again."));
      holder.classList.remove("d-none");
    }
    for (const [field, text] of Object.entries(data.errors || {})) {
      const input = form.elements.namedItem(field);
      if (!input) continue;
      input.classList.add("is-invalid");
      const group = input.closest(".mb-3, .col");
      const feedback = group && group.querySelector(".invalid-feedback");
      if (feedback) feedback.textContent = text;
    }
  }

  function formReset(form) {
    form.querySelectorAll(".is-invalid").forEach((node) => node.classList.remove("is-invalid"));
    const holder = form.querySelector("[data-form-error]");
    if (holder) {
      holder.replaceChildren();
      holder.classList.add("d-none");
    }
  }

  const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });

  const ORDER_STYLES = {
    pending: "warning text-dark", paid: "info text-dark", shipped: "primary",
    delivered: "success", cancelled: "secondary",
  };

  function statusBadge(status) {
    return el("span", { class: `badge rounded-pill text-bg-${ORDER_STYLES[status] || "secondary"} text-capitalize` },
      status);
  }

  // --- shared navigation ---------------------------------------------------

  function navLink(text, icon, href, style, onClick) {
    const link = el("a", { class: `btn btn-sm btn-${style} me-1`, href },
      el("i", { class: `bi bi-${icon} me-1` }), text);
    if (onClick) link.addEventListener("click", onClick);
    return link;
  }

  function renderSessionLinks() {
    const holder = document.getElementById("session-links");
    if (!holder) return;
    const current = session();
    holder.replaceChildren();

    if (!current || !current.user) {
      holder.append(
        navLink("Login", "box-arrow-in-right", "/login", "outline-light"),
        navLink("Register", "person-plus", "/register", "warning"));
      return;
    }
    const firstName = String(current.user.name || "").split(" ")[0];
    holder.append(el("span", { class: "navbar-text text-light me-3 d-none d-sm-inline" },
      "Hi, ", el("strong", {}, firstName)));
    if (current.user.role === "admin") holder.append(navLink("Admin", "gear", "/admin", "warning"));
    holder.append(
      navLink("Account", "person-circle", "/account", "outline-light"),
      navLink("My orders", "receipt", "/orders", "outline-light"),
      navLink("Sign out", "box-arrow-right", "#", "outline-light", async (event) => {
        event.preventDefault();
        await signOut();
        flash("You have been signed out.", "info");
        location.href = "/";
      }));
  }

  async function updateCartBadge() {
    const badge = document.getElementById("cart-count");
    if (!badge) return;
    let count = 0;
    if (session()) {
      const result = await api("GET", "/api/cart");
      if (result.ok) count = result.data.count;
    }
    badge.textContent = count;
    badge.classList.toggle("visually-hidden", count === 0);
  }

  /* A toast that survives a page navigation: shown once on the next load. */
  function flash(message, kind = "success") {
    sessionStorage.setItem("shoplite.flash", JSON.stringify({ message, kind }));
  }

  function showFlashed() {
    const raw = sessionStorage.getItem("shoplite.flash");
    if (!raw) return;
    sessionStorage.removeItem("shoplite.flash");
    try {
      const { message, kind } = JSON.parse(raw);
      toast(message, kind);
    } catch (err) {
      /* ignore a malformed entry */
    }
  }

  document.addEventListener("DOMContentLoaded", () => {
    renderSessionLinks();
    updateCartBadge();
    showFlashed();
  });

  return {
    session, saveSession, logout, signOut, api, requireUser, el, toast, flash, formError, formReset,
    updateCartBadge, statusBadge,
    fmt: {
      money: (value) => money.format(Number(value)),
      date: (value) => new Date(value).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" }),
    },
  };
})();
