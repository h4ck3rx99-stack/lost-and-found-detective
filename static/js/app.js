/**
 * Backtrack: hash router and app bootstrap. Each view lives in static/js/views/.
 */
(function (global) {
  "use strict";

  const { API } = global;
  const {
    EmptyState,
    Toast
  } = global.UI;
  const {
    refreshUnreadBadge,
    setViewHtml
  } = global.AppShared;
  const Views = global.Views;

  let activeCleanup = null;
  let navigationSeq = 0;

  function updateActiveNav(path) {
    const links = document.querySelectorAll(".primary-nav .nav-link, .bottom-nav .nav-link");
    links.forEach((link) => {
      const route = link.getAttribute("data-route");
      const match =
        route === "/"
          ? path === "/"
          : path === route || path.startsWith(route + "/");
      link.classList.toggle("active", match);
      if (match) {
        link.setAttribute("aria-current", "page");
      } else {
        link.removeAttribute("aria-current");
      }
    });
  }

  function parseHash() {
    const raw = (global.location.hash || "#/").slice(1) || "/";
    const [pathPart, queryPart] = raw.split("?");
    const path = pathPart.startsWith("/") ? pathPart : `/${pathPart}`;
    const query = new URLSearchParams(queryPart || "");
    return { path, query };
  }

  function closeMobileNav() {
    const nav = document.getElementById("primary-nav");
    const toggle = document.getElementById("nav-toggle");
    if (nav && nav.classList.contains("is-open")) {
      nav.classList.remove("is-open");
      if (toggle) toggle.setAttribute("aria-expanded", "false");
    }
  }


  /* ========================================================================
     Router & Bootstrap
     ======================================================================== */
  /** Render the view for `path`; resolves to that view's cleanup function, if any. */
  function renderRoute(path, query) {
    if (path === "/" || path === "") return Views.renderHome();
    if (path === "/report/lost") return Views.renderReport("lost");
    if (path === "/report/found") return Views.renderReport("found");
    if (path === "/browse") return Views.renderBrowse();
    if (/^\/items\/\d+$/.test(path)) return Views.renderItemDetail(path.split("/")[2]);
    if (/^\/claim\/\d+$/.test(path)) return Views.renderClaim(path.split("/")[2]);
    if (path === "/notifications") return Views.renderNotifications();
    if (path === "/desk") return Views.renderSecurityDesk();
    if (path === "/activity") return Views.renderActivity(query);
    setViewHtml(`
      <section class="page-section">
        <div class="container">
          <h1 class="page-title">Case route not found</h1>
          ${EmptyState({
            title: "Unknown route",
            body: `No view matches "${path}".`,
            actionHref: "#/",
            actionLabel: "Return to Dashboard",
            headingTag: "h2"
          })}
        </div>
      </section>
    `);
    return null;
  }

  function runCleanup(cleanup) {
    if (typeof cleanup !== "function") return;
    try {
      cleanup();
    } catch (_err) {
      // a failing cleanup must not block navigation
    }
  }

  async function navigate() {
    runCleanup(activeCleanup);
    activeCleanup = null;
    closeMobileNav();

    const { path, query } = parseHash();
    updateActiveNav(path);

    // Views render asynchronously. If the user navigates again before one finishes,
    // that render is stale: its errors (from DOM it no longer owns) are ignored and
    // its cleanup runs at once, so it can never replace the current view's cleanup.
    const seq = ++navigationSeq;
    let cleanup = null;
    try {
      cleanup = await renderRoute(path, query);
    } catch (err) {
      if (seq !== navigationSeq) return;
      throw err;
    }
    if (seq !== navigationSeq) {
      runCleanup(cleanup);
      return;
    }
    activeCleanup = typeof cleanup === "function" ? cleanup : null;
    global.scrollTo({ top: 0, behavior: "auto" });
  }

  function init() {
    const navToggle = document.getElementById("nav-toggle");
    const nav = document.getElementById("primary-nav");
    if (navToggle && nav) {
      navToggle.addEventListener("click", () => {
        const open = nav.classList.toggle("is-open");
        navToggle.setAttribute("aria-expanded", String(open));
      });
    }

    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && nav && nav.classList.contains("is-open")) {
        closeMobileNav();
        navToggle?.focus();
      }
    });

    const mockBanner = document.getElementById("mock-banner");
    if (API.isMockMode() && mockBanner) {
      mockBanner.hidden = false;
      document.getElementById("mock-reset-btn")?.addEventListener("click", () => {
        global.MockAPI.reset();
        Toast.show("Demo mock data reset.", "success");
        refreshUnreadBadge();
        navigate();
      });
    }

    global.addEventListener("hashchange", navigate);
    global.Auth.onChange(() => {
      refreshUnreadBadge();
      navigate();
    });
    global.Auth.init().finally(() => {
      if (parseHash().path !== "/notifications") {
        refreshUnreadBadge();
      }
      navigate();
    });
  }

  document.addEventListener("DOMContentLoaded", init);
})(window);
