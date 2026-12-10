/**
 * Backtrack: helpers shared by several views (locations cache, inbox badge,
 * view mounting, and the Google sign-in gate).
 */
(function (global) {
  "use strict";

  const { API } = global;
  const {
    escapeHtml,
    getRememberedUser
  } = global.UI;

  let cachedLocations = null;
  let locationsPromise = null;

  function toLocalDatetimeInputValue(date = new Date()) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  async function loadLocationsCached() {
    if (cachedLocations) return cachedLocations;
    if (!locationsPromise) {
      locationsPromise = API.getLocations()
        .then((locs) => {
          cachedLocations = locs;
          return locs;
        })
        .catch((err) => {
          locationsPromise = null;
          throw err;
        });
    }
    return locationsPromise;
  }

  async function refreshUnreadBadge(prefetchedList = null) {
    const badge = document.getElementById("nav-unread-badge");
    if (!badge) return;
    const { contact } = getRememberedUser();
    if (!contact) {
      badge.hidden = true;
      return;
    }
    try {
      const list = Array.isArray(prefetchedList)
        ? prefetchedList
        : await API.getNotifications(contact);
      const unread = list.filter((n) => !n.read).length;
      if (unread > 0) {
        badge.textContent = unread > 99 ? "99+" : String(unread);
        badge.hidden = false;
      } else {
        badge.hidden = true;
      }
    } catch (_err) {
      badge.hidden = true;
    }
  }


  function setViewHtml(html) {
    const appEl = document.getElementById("app");
    appEl.innerHTML = html;
  }

  /**
   * When Google sign-in is required and the user is signed out, replace the view with a
   * sign-in prompt and return true; the view re-renders automatically after sign-in.
   */
  function renderSignInGate(eyebrow, title, body) {
    const Auth = global.Auth;
    if (!Auth || !Auth.isRequired() || Auth.user()) return false;
    setViewHtml(`
      <section class="page-section">
        <div class="container" style="max-width:640px">
          <div class="card card-pad signin-gate">
            <span class="eyebrow">${escapeHtml(eyebrow)}</span>
            <h1 class="page-title">${escapeHtml(title)}</h1>
            <p class="page-lead">${escapeHtml(body)}</p>
            <div id="signin-gate-btn" class="signin-gate-btn"></div>
            <p class="form-hint">We only use your verified Google name and email to file reports and send you match alerts. Browsing case files never needs an account.</p>
            <a href="#/browse" class="btn btn-outline btn-sm">Browse case files instead</a>
          </div>
        </div>
      </section>
    `);
    Auth.renderButton(document.getElementById("signin-gate-btn"));
    return true;
  }

  /** Readonly attribute for identity inputs that come from the signed-in Google account. */
  function identityLock(remembered) {
    return remembered.google ? 'readonly aria-readonly="true"' : "";
  }

  global.AppShared = {
    toLocalDatetimeInputValue,
    loadLocationsCached,
    refreshUnreadBadge,
    setViewHtml,
    renderSignInGate,
    identityLock,
  };
})(window);
