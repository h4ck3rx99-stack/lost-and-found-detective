/**
 * Backtrack: dashboard view.
 */
(function (global) {
  "use strict";

  const { API } = global;
  const {
    escapeHtml,
    pct,
    iconSvg,
    AgentEventRow,
    SkeletonRows,
    EmptyState,
    setBusy,
    Toast
  } = global.UI;
  const {
    setViewHtml
  } = global.AppShared;

  /* ========================================================================
     1. Home / Dashboard View
     ======================================================================== */
  async function renderHome() {
    setViewHtml(`
      <section class="hero">
        <div class="container hero-grid">
          <div>
            <span class="eyebrow">Lost &amp; found for S-VYASA / NIAT</span>
            <h1 class="hero-title">Lost something on campus? <em>Let’s backtrack.</em></h1>
            <p class="hero-desc">
              Tell us what went missing, or what you picked up. Our agents compare photos, descriptions, places and times, then ask the owner a few private questions before anything is handed over.
            </p>
            <div class="hero-ctas">
              <a href="#/report/lost" class="hero-cta hero-cta-lost">I lost something <span class="hero-cta-arrow" aria-hidden="true">&rarr;</span></a>
              <a href="#/report/found" class="hero-cta hero-cta-found">I found something <span class="hero-cta-arrow" aria-hidden="true">&rarr;</span></a>
            </div>
          </div>
          <aside class="hero-dossier" aria-label="How Backtrack works">
            <div class="dossier-head">
              <span>How it works</span>
              <span class="dossier-live"><span class="live-dot" aria-hidden="true"></span>Agents online</span>
            </div>
            <ol class="dossier-steps">
              <li><span class="step-num">01</span><span><strong>Intake</strong> reads your report and hides identifying details on found items behind a blurred photo.</span></li>
              <li><span class="step-num">02</span><span><strong>Matcher</strong> scores every candidate on image, text, location and time.</span></li>
              <li><span class="step-num">03</span><span><strong>Verifier</strong> asks three ownership questions, then issues a QR pass for the Security Desk.</span></li>
            </ol>
          </aside>
        </div>
      </section>

      <div class="container">
        <section id="home-stats" class="stats-grid" aria-label="Platform statistics">
          ${Array.from({ length: 6 })
            .map(
              () => `<div class="stat-card" aria-hidden="true"><div class="skeleton" style="height:12px;width:65%"></div><div class="skeleton" style="height:30px;width:45%;margin-top:auto"></div></div>`
            )
            .join("")}
        </section>

        <section class="page-section">
          <div class="section-head">
            <div>
              <span class="eyebrow"><span class="live-dot" aria-hidden="true"></span> Live case log &middot; refreshes every 3s</span>
              <h2 class="page-title" style="font-size:1.6rem">Agents at work</h2>
            </div>
            <a href="#/activity" class="btn btn-outline btn-sm">Open full activity log</a>
          </div>
          <div id="home-live-feed">${SkeletonRows(4)}</div>
        </section>
      </div>
    `);

    let seenEventIds = new Set();
    let initialLoad = true;
    const statsEl = document.getElementById("home-stats");
    const feedEl = document.getElementById("home-live-feed");
    setBusy(statsEl, true);
    setBusy(feedEl, true);

    async function loadStats() {
      try {
        const s = await API.getStats();
        if (!statsEl) return;
        const tiles = [
          ["stat-lost", "Lost open", s.lost_open, "", "search"],
          ["stat-found", "Found open", s.found_open, "", "tag"],
          ["stat-matches", "AI matches", s.matches, "", "sparkle"],
          ["stat-returned", "Returned", s.returned, "", "returned"],
          ["stat-score", "Avg match", pct(s.avg_match_score), "%", "percent"],
          ["stat-rate", "Recovery rate", pct(s.recovery_rate), "%", "HandoffAgent"]
        ];
        statsEl.innerHTML = tiles
          .map(
            ([cls, label, value, unit, icon]) => `
          <div class="stat-card ${cls}">
            <div class="stat-top"><span class="stat-label">${label}</span>${iconSvg(icon)}</div>
            <div class="stat-value">${escapeHtml(value)}${unit ? `<small>${unit}</small>` : ""}</div>
          </div>`
          )
          .join("");
      } catch (err) {
        Toast.show(err.message, "error");
      } finally {
        setBusy(statsEl, false);
      }
    }

    async function pollFeed() {
      if (!feedEl) return;
      try {
        const events = await API.getRecentEvents(15);
        if (!events.length) {
          feedEl.innerHTML = EmptyState({
            title: "Agents are standing by",
            body: "No agent events recorded yet. Report a lost or found item to watch the autonomous pipeline run.",
            actionHref: "#/report/lost",
            actionLabel: "Report an item",
            headingTag: "h3"
          });
          return;
        }
        if (initialLoad) {
          seenEventIds = new Set(events.map((e) => e.id));
          feedEl.innerHTML = `<div class="timeline-list">${events.map((e) => AgentEventRow(e, false)).join("")}</div>`;
          initialLoad = false;
        } else {
          const fresh = events.filter((e) => !seenEventIds.has(e.id));
          if (fresh.length) {
            const listEl = feedEl.querySelector(".timeline-list") || feedEl;
            fresh
              .slice()
              .reverse()
              .forEach((ev) => {
                seenEventIds.add(ev.id);
                const wrapper = document.createElement("div");
                wrapper.innerHTML = AgentEventRow(ev, true);
                listEl.prepend(wrapper.firstElementChild);
              });
          }
        }
      } catch (err) {
        if (initialLoad) {
          feedEl.innerHTML = EmptyState({
            title: "Unable to load live feed",
            body: err.message,
            headingTag: "h3"
          });
        }
      } finally {
        setBusy(feedEl, false);
      }
    }

    loadStats();
    pollFeed();
    const timer = setInterval(() => {
      if (document.hidden) return;
      pollFeed();
      loadStats();
    }, 3000);

    const onVisibilityChange = () => {
      if (!document.hidden) {
        pollFeed();
        loadStats();
      }
    };
    document.addEventListener("visibilitychange", onVisibilityChange);

    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }

  global.Views = global.Views || {};
  global.Views.renderHome = renderHome;
})(window);
