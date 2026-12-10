/**
 * Backtrack: live agent activity timeline view.
 */
(function (global) {
  "use strict";

  const { API } = global;
  const {
    escapeHtml,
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
     8. Agent Activity Timeline View
     ======================================================================== */
  async function renderActivity(query) {
    const initialItemId = query.get("item_id") || "";
    const initialClaimId = query.get("claim_id") || "";

    setViewHtml(`
      <section class="page-section">
        <div class="container">
          <div class="page-header">
            <div>
              <span class="eyebrow"><span class="live-dot" aria-hidden="true"></span> Autonomous audit log</span>
              <h1 class="page-title">Agent activity timeline</h1>
              <p class="page-lead">Every Intake, Matcher, Verifier, Notifier and Handoff step, logged with its timestamp and execution time.</p>
            </div>
            <label for="activity-live-toggle" class="check-toggle">
              <input id="activity-live-toggle" type="checkbox" checked />
              Auto-refresh (3s)
            </label>
          </div>

          <div class="agent-legend"><span class="sr-only">Agent colour key:</span>
            ${["IntakeAgent", "MatcherAgent", "VerifierAgent", "NotifierAgent", "HandoffAgent", "Orchestrator"]
              .map((a) => `<span><span class="agent-icon agent-${a}" aria-hidden="true">${iconSvg(a)}</span>${a}</span>`)
              .join("")}
          </div>

          <form id="activity-filters" class="card filter-bar filter-bar-4">
            <div>
              <label class="form-hint" for="act-item-id">Filter by Item ID</label>
              <input id="act-item-id" class="input" type="number" min="1" value="${escapeHtml(initialItemId)}" placeholder="e.g., 2" />
            </div>
            <div>
              <label class="form-hint" for="act-claim-id">Filter by Claim ID</label>
              <input id="act-claim-id" class="input" type="number" min="1" value="${escapeHtml(initialClaimId)}" placeholder="e.g., 1" />
            </div>
            <div>
              <label class="form-hint" for="act-agent">Agent</label>
              <select id="act-agent" class="select">
                <option value="">All Agents</option>
                <option value="IntakeAgent">IntakeAgent</option>
                <option value="MatcherAgent">MatcherAgent</option>
                <option value="VerifierAgent">VerifierAgent</option>
                <option value="NotifierAgent">NotifierAgent</option>
                <option value="HandoffAgent">HandoffAgent</option>
                <option value="Orchestrator">Orchestrator</option>
              </select>
            </div>
            <div class="filter-actions">
              <button type="submit" class="btn btn-navy" style="flex:1">Apply</button>
              <button type="button" id="act-reset-btn" class="btn btn-outline">Reset</button>
            </div>
          </form>

          <div id="activity-feed">${SkeletonRows(6)}</div>
        </div>
      </section>
    `);

    const itemInput = document.getElementById("act-item-id");
    const claimInput = document.getElementById("act-claim-id");
    const agentSelect = document.getElementById("act-agent");
    const liveToggle = document.getElementById("activity-live-toggle");
    const feedEl = document.getElementById("activity-feed");

    let seenIds = new Set();
    let firstRender = true;

    async function loadEvents(isPoll = false) {
      const itemId = itemInput.value.trim();
      const claimId = claimInput.value.trim();
      const agentFilter = agentSelect.value;

      if (!isPoll) {
        firstRender = true;
        setBusy(feedEl, true);
        feedEl.innerHTML = SkeletonRows(5);
      }

      try {
        let events =
          itemId || claimId
            ? await API.getEvents({ item_id: itemId || undefined, claim_id: claimId || undefined, limit: 100 })
            : await API.getRecentEvents(50);

        if (agentFilter) {
          events = events.filter((e) => e.agent === agentFilter);
        }

        if (!events.length) {
          feedEl.innerHTML = EmptyState({
            title: "No agent events match this filter",
            body: "Clear filters or trigger an item report / claim to observe live agent execution.",
            headingTag: "h2"
          });
          return;
        }

        if (firstRender) {
          seenIds = new Set(events.map((e) => e.id));
          feedEl.innerHTML = `<div class="timeline-list">${events.map((e) => AgentEventRow(e, false)).join("")}</div>`;
          firstRender = false;
        } else {
          const fresh = events.filter((e) => !seenIds.has(e.id));
          if (fresh.length) {
            const listEl = feedEl.querySelector(".timeline-list") || feedEl;
            fresh
              .slice()
              .reverse()
              .forEach((ev) => {
                seenIds.add(ev.id);
                const wrapper = document.createElement("div");
                wrapper.innerHTML = AgentEventRow(ev, true);
                listEl.prepend(wrapper.firstElementChild);
              });
          }
        }
      } catch (err) {
        if (!isPoll) {
          Toast.show(err.message, "error");
          feedEl.innerHTML = EmptyState({ title: "Could not load agent activity", body: err.message, headingTag: "h2" });
        }
      } finally {
        setBusy(feedEl, false);
      }
    }

    document.getElementById("activity-filters").addEventListener("submit", (e) => {
      e.preventDefault();
      loadEvents(false);
    });
    agentSelect.addEventListener("change", () => loadEvents(false));
    document.getElementById("act-reset-btn").addEventListener("click", () => {
      itemInput.value = "";
      claimInput.value = "";
      agentSelect.value = "";
      loadEvents(false);
    });

    loadEvents(false);
    const timer = setInterval(() => {
      if (document.hidden || !liveToggle.checked) return;
      loadEvents(true);
    }, 3000);

    const onVisibilityChange = () => {
      if (!document.hidden && liveToggle.checked) loadEvents(true);
    };
    document.addEventListener("visibilitychange", onVisibilityChange);

    return () => {
      clearInterval(timer);
      document.removeEventListener("visibilitychange", onVisibilityChange);
    };
  }

  global.Views = global.Views || {};
  global.Views.renderActivity = renderActivity;
})(window);
