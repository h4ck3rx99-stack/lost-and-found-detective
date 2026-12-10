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
  async function navigate() {
    if (typeof activeCleanup === "function") {
      try {
        activeCleanup();
      } catch (_err) {
        // ignore cleanup errors
      }
      activeCleanup = null;
    }
    closeMobileNav();

    const { path, query } = parseHash();
    updateActiveNav(path);

    let cleanup = null;
    if (path === "/" || path === "") {
      cleanup = await Views.renderHome();
    } else if (path === "/report/lost") {
      cleanup = await Views.renderReport("lost");
    } else if (path === "/report/found") {
      cleanup = await Views.renderReport("found");
    } else if (path === "/browse") {
      cleanup = await Views.renderBrowse();
    } else if (/^\/items\/\d+$/.test(path)) {
      cleanup = await Views.renderItemDetail(path.split("/")[2]);
    } else if (/^\/claim\/\d+$/.test(path)) {
      cleanup = await Views.renderClaim(path.split("/")[2]);
    } else if (path === "/notifications") {
      cleanup = await Views.renderNotifications();
    } else if (path === "/desk") {
      cleanup = await Views.renderSecurityDesk();
    } else if (path === "/activity") {
      cleanup = await Views.renderActivity(query);
    } else {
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
    }

    if (typeof cleanup === "function") activeCleanup = cleanup;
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
