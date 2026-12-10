/**
 * Google Sign-In for Backtrack (Google Identity Services).
 *
 * The server says whether sign-in is enabled (GET /api/auth/config). When it is, the
 * user's Google ID token is kept for this browser session only and sent as
 * `Authorization: Bearer <token>`; the server verifies it and uses the Google email as
 * the user's identity. Browsing never needs sign-in.
 */
(function (global) {
  "use strict";

  const TOKEN_KEY = "bt_google_id_token";
  const GIS_SRC = "https://accounts.google.com/gsi/client";
  const listeners = [];

  const state = { enabled: false, clientId: null, token: null, user: null, ready: false };
  let gisPromise = null;

  function readStoredToken() {
    try {
      return global.sessionStorage.getItem(TOKEN_KEY);
    } catch (_err) {
      return null;
    }
  }

  function storeToken(token) {
    try {
      if (token) global.sessionStorage.setItem(TOKEN_KEY, token);
      else global.sessionStorage.removeItem(TOKEN_KEY);
    } catch (_err) {
      // storage blocked: token simply lives in memory for this page view
    }
  }

  /** Decode the (already server-verified) JWT payload to read its expiry. */
  function tokenExpiry(token) {
    try {
      const payload = JSON.parse(atob(token.split(".")[1].replace(/-/g, "+").replace(/_/g, "/")));
      return Number(payload.exp || 0) * 1000;
    } catch (_err) {
      return 0;
    }
  }

  function emit() {
    listeners.forEach((fn) => {
      try {
        fn(state.user);
      } catch (_err) {
        // a failing listener must not break the others
      }
    });
  }

  function loadGis() {
    if (global.google && global.google.accounts && global.google.accounts.id) return Promise.resolve();
    if (!gisPromise) {
      gisPromise = new Promise((resolve, reject) => {
        const script = document.createElement("script");
        script.src = GIS_SRC;
        script.async = true;
        script.defer = true;
        script.onload = () => resolve();
        script.onerror = () => {
          gisPromise = null;
          reject(new Error("Could not load Google Sign-In."));
        };
        document.head.appendChild(script);
      });
    }
    return gisPromise;
  }

  async function fetchMe(token) {
    const res = await fetch("/api/auth/me", { headers: { Authorization: `Bearer ${token}` } });
    if (!res.ok) throw new Error("Sign-in expired");
    return res.json();
  }

  async function acceptToken(token) {
    try {
      state.user = await fetchMe(token);
      state.token = token;
      storeToken(token);
    } catch (_err) {
      state.user = null;
      state.token = null;
      storeToken(null);
    }
    emit();
  }

  function renderSlot() {
    const slot = document.getElementById("auth-slot");
    if (!slot) return;
    slot.hidden = !state.enabled;
    if (!state.enabled) return;
    if (state.user) {
      const name = global.UI ? global.UI.escapeHtml(state.user.name) : state.user.name;
      slot.innerHTML = `
        <span class="auth-user" title="${name}">${name.split(" ")[0]}</span>
        <button type="button" id="auth-signout-btn" class="btn btn-outline btn-sm">Sign out</button>`;
      document.getElementById("auth-signout-btn").addEventListener("click", signOut);
    } else {
      slot.innerHTML = `<div id="auth-header-btn" aria-label="Sign in with Google"></div>`;
      renderButton(document.getElementById("auth-header-btn"), { size: "medium", type: "standard" });
    }
  }

  /** Render Google's official sign-in button into `el`. */
  async function renderButton(el, options = {}) {
    if (!el || !state.enabled) return;
    try {
      await loadGis();
      global.google.accounts.id.renderButton(el, {
        theme: "outline",
        size: options.size || "large",
        type: options.type || "standard",
        text: "signin_with",
        shape: "pill"
      });
    } catch (err) {
      el.textContent = err.message;
    }
  }

  function signOut() {
    if (global.google && global.google.accounts && global.google.accounts.id) {
      global.google.accounts.id.disableAutoSelect();
    }
    state.user = null;
    state.token = null;
    storeToken(null);
    emit();
  }

  async function init() {
    if (global.API && global.API.isMockMode()) {
      state.ready = true;
      return;
    }
    try {
      const res = await fetch("/api/auth/config");
      const cfg = res.ok ? await res.json() : { google_sign_in: false };
      state.enabled = Boolean(cfg.google_sign_in && cfg.google_client_id);
      state.clientId = cfg.google_client_id || null;
    } catch (_err) {
      state.enabled = false;
    }

    if (state.enabled) {
      const stored = readStoredToken();
      if (stored && tokenExpiry(stored) > Date.now() + 30000) {
        await acceptToken(stored);
      } else {
        storeToken(null);
      }
      try {
        await loadGis();
        global.google.accounts.id.initialize({
          client_id: state.clientId,
          callback: (response) => acceptToken(response.credential),
          auto_select: false,
          cancel_on_tap_outside: true,
          use_fedcm_for_prompt: true
        });
      } catch (_err) {
        // Button rendering reports the failure where the user sees it
      }
    }
    state.ready = true;
    renderSlot();
  }

  const Auth = {
    init,
    renderButton,
    signOut,
    /** True when the server requires Google sign-in for personal actions. */
    isRequired: () => state.enabled,
    /** The signed-in user {email, name, picture}, or null. */
    user: () => state.user,
    /** The current Google ID token, or null. */
    token: () => state.token,
    /** Subscribe to sign-in / sign-out. */
    onChange(fn) {
      listeners.push(fn);
    }
  };

  Auth.onChange(renderSlot);
  global.Auth = Auth;
})(window);
