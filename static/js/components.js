/**
 * Reusable UI components and safe browser utilities for Lost & Found Detective.
 */
(function (global) {
  "use strict";

  const CATEGORIES = [
    { value: "bottle", label: "Bottle" },
    { value: "id_card", label: "ID Card" },
    { value: "earphones", label: "Earphones" },
    { value: "charger", label: "Charger" },
    { value: "calculator", label: "Calculator" },
    { value: "bag", label: "Bag" },
    { value: "keys", label: "Keys" },
    { value: "umbrella", label: "Umbrella" },
    { value: "phone", label: "Phone" },
    { value: "wallet", label: "Wallet" },
    { value: "laptop", label: "Laptop" },
    { value: "stationery", label: "Stationery" },
    { value: "clothing", label: "Clothing" },
    { value: "jewellery", label: "Jewellery" },
    { value: "other", label: "Other" }
  ];

  const STATUS_LABELS = {
    open: "Open",
    matched: "Matched",
    claim_pending: "Claim Pending",
    returned: "Returned",
    flagged: "Flagged"
  };

  function escapeHtml(value) {
    return String(value ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  const safeStorage = {
    get(key, fallback = "") {
      try {
        const val = global.localStorage.getItem(key);
        return val !== null ? val : fallback;
      } catch (_err) {
        return fallback;
      }
    },
    set(key, val) {
      try {
        global.localStorage.setItem(key, String(val ?? ""));
      } catch (_err) {
        // ignore storage quota/privacy mode errors
      }
    }
  };

  function getRememberedUser() {
    return {
      name: safeStorage.get("lfd_reporter_name", ""),
      contact: safeStorage.get("lfd_reporter_contact", "")
    };
  }

  function setRememberedUser(name, contact) {
    if (name !== undefined) safeStorage.set("lfd_reporter_name", name.trim());
    if (contact !== undefined) safeStorage.set("lfd_reporter_contact", contact.trim());
  }

  function categoryLabel(cat) {
    const found = CATEGORIES.find((c) => c.value === cat);
    return found ? found.label : String(cat || "Other");
  }

  function statusLabel(status) {
    return STATUS_LABELS[status] || String(status || "open");
  }

  function formatCaseId(id) {
    return `CASE-${String(id ?? 0).padStart(4, "0")}`;
  }

  function parseUtcDate(iso) {
    if (!iso) return null;
    const raw = String(iso).trim();
    const hasZone = /(?:Z|[+-]\d{2}:?\d{2})$/i.test(raw);
    const normalized = !hasZone && /^\d{4}-\d{2}-\d{2}T/.test(raw) ? `${raw}Z` : raw;
    const d = new Date(normalized);
    return Number.isNaN(d.getTime()) ? null : d;
  }

  function formatDateTime(iso) {
    if (!iso) return "Unknown time";
    const d = parseUtcDate(iso);
    if (!d) return String(iso);
    return d.toLocaleString(undefined, {
      month: "short",
      day: "numeric",
      hour: "2-digit",
      minute: "2-digit"
    });
  }

  function formatRelativeTime(iso) {
    const d = parseUtcDate(iso);
    if (!d) return "";
    const diffSec = Math.round((Date.now() - d.getTime()) / 1000);
    if (Number.isNaN(diffSec)) return "";
    if (diffSec < 45) return "Just now";
    if (diffSec < 3600) return `${Math.floor(diffSec / 60)}m ago`;
    if (diffSec < 86400) return `${Math.floor(diffSec / 3600)}h ago`;
    return `${Math.floor(diffSec / 86400)}d ago`;
  }

  function toPublicImageSrc(url) {
    if (!url) return null;
    if (url.startsWith("/") || url.startsWith("http") || url.startsWith("data:") || url.startsWith("blob:")) {
      return url;
    }
    return `/media/public/${encodeURIComponent(url)}`;
  }

  function pct(val) {
    const n = Number(val || 0);
    const ratio = n > 1 ? n / 100 : n;
    return Math.round(Math.max(0, Math.min(1, ratio)) * 100);
  }

  function iconSvg(name) {
    const icons = {
      lock: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" aria-hidden="true"><rect x="3" y="11" width="18" height="11" rx="2"/><path d="M7 11V7a5 5 0 0 1 10 0v4"/></svg>`,
      pin: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 22s7-5.5 7-12a7 7 0 1 0-14 0c0 6.5 7 12 7 12Z"/><circle cx="12" cy="10" r="2.5"/></svg>`,
      clock: `<svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></svg>`,
      search: `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>`,
      IntakeAgent: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Z"/><path d="M14 2v6h6"/><path d="M8 13h8M8 17h5"/></svg>`,
      MatcherAgent: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="10" cy="10" r="6"/><path d="m21 21-6-6"/></svg>`,
      VerifierAgent: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10Z"/><path d="m9 12 2 2 4-4"/></svg>`,
      NotifierAgent: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.73 21a2 2 0 0 1-3.46 0"/></svg>`,
      HandoffAgent: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><path d="M14 14h3v3h-3zM18 18h3v3h-3zM14 20h2"/></svg>`,
      Orchestrator: `<svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="12" cy="12" r="3"/><path d="M12 2v4m0 12v4M2 12h4m12 0h4m-3-7-2.8 2.8M7.8 16.2 5 19m14 0-2.8-2.8M7.8 7.8 5 5"/></svg>`
    };
    return icons[name] || icons.Orchestrator;
  }

  function ItemCard(item) {
    const isFound = item.type === "found";
    const imgSrc = toPublicImageSrc(item.public_image_url);
    const safeTitle = escapeHtml(item.title);
    const mediaHtml = imgSrc
      ? `<img src="${escapeHtml(imgSrc)}" alt="${isFound ? `Blurred preview of found item: ${safeTitle}` : `Photo of lost item: ${safeTitle}`}" loading="lazy" />`
      : `<div class="case-media-empty"><span>No photo attached</span></div>`;

    const lockHtml = isFound
      ? `<div class="lock-overlay">
           <span class="lock-badge">${iconSvg("lock")} Verify to view</span>
         </div>`
      : "";

    return `
      <article class="case-card">
        <div class="case-card-strip">
          <span class="case-id">${formatCaseId(item.id)}</span>
          <div class="badge-group">
            <span class="badge badge-${escapeHtml(item.type)}">${item.type === "found" ? "Found" : "Lost"}</span>
            <span class="badge badge-status-${escapeHtml(item.status)}">${escapeHtml(statusLabel(item.status))}</span>
          </div>
        </div>
        <a href="#/items/${item.id}" class="case-media ${isFound && imgSrc ? "is-blurred" : ""}" aria-label="Open case ${formatCaseId(item.id)}: ${safeTitle}">
          ${mediaHtml}
          ${lockHtml}
        </a>
        <div class="case-body">
          <div class="badge-group">
            <span class="badge badge-category">${escapeHtml(categoryLabel(item.category))}</span>
          </div>
          <h3 class="case-title">
            <a href="#/items/${item.id}" style="text-decoration:none">${safeTitle}</a>
          </h3>
          <p class="case-desc">${escapeHtml(item.description)}</p>
          <div class="case-meta">
            <span>${iconSvg("pin")} ${escapeHtml(item.location_name)}</span>
            <span title="${escapeHtml(formatDateTime(item.occurred_at))}">${iconSvg("clock")} ${escapeHtml(formatRelativeTime(item.occurred_at) || formatDateTime(item.occurred_at))}</span>
          </div>
        </div>
      </article>
    `;
  }

  function StackedScoreBar(match, currentItemId = null) {
    const imgPct = pct(match.image_score);
    const txtPct = pct(match.text_score);
    const locPct = pct(match.location_score);
    const timePct = pct(match.time_score);
    const totalPct = pct(match.total_score);

    // Weighted contribution widths summing to totalPct
    const wImg = Math.round(imgPct * 0.35 * 10) / 10;
    const wTxt = Math.round(txtPct * 0.30 * 10) / 10;
    const wLoc = Math.round(locPct * 0.20 * 10) / 10;
    const wTime = Math.round(timePct * 0.15 * 10) / 10;

    let otherItem = null;
    if (currentItemId && match.lost_item && match.found_item) {
      otherItem = Number(currentItemId) === Number(match.lost_item_id) ? match.found_item : match.lost_item;
    } else {
      otherItem = match.found_item || match.lost_item || null;
    }

    const otherId =
      otherItem?.id ||
      (currentItemId && Number(currentItemId) === Number(match.lost_item_id)
        ? match.found_item_id
        : match.lost_item_id);

    const canClaim = otherItem && otherItem.type === "found" && otherItem.status !== "returned";

    return `
      <div class="match-card">
        <div class="match-header">
          <div>
            <span class="case-id">${formatCaseId(otherId)}</span>
            ${otherItem ? `<strong style="margin-left:0.45rem">${escapeHtml(otherItem.title)}</strong>` : ""}
            ${otherItem ? `<div class="form-hint">${escapeHtml(otherItem.type.toUpperCase())} &middot; ${escapeHtml(otherItem.location_name)} &middot; ${escapeHtml(formatDateTime(otherItem.occurred_at))}</div>` : ""}
          </div>
          <span class="match-total-pill" aria-label="Total match score ${totalPct} percent">${totalPct}% Match</span>
        </div>

        <div class="score-bar-track" role="img" aria-label="Score breakdown: Image ${imgPct}%, Text ${txtPct}%, Location ${locPct}%, Time ${timePct}%">
          <div class="score-seg seg-image" style="width:${wImg}%" title="Image similarity contribution (${imgPct}%)"></div>
          <div class="score-seg seg-text" style="width:${wTxt}%" title="Text similarity contribution (${txtPct}%)"></div>
          <div class="score-seg seg-location" style="width:${wLoc}%" title="Location proximity contribution (${locPct}%)"></div>
          <div class="score-seg seg-time" style="width:${wTime}%" title="Timestamp proximity contribution (${timePct}%)"></div>
        </div>

        <div class="score-legend">
          <span class="legend-item"><span class="legend-dot seg-image"></span> Image (35%): <span class="legend-pct">${imgPct}%</span></span>
          <span class="legend-item"><span class="legend-dot seg-text"></span> Text (30%): <span class="legend-pct">${txtPct}%</span></span>
          <span class="legend-item"><span class="legend-dot seg-location"></span> Location (20%): <span class="legend-pct">${locPct}%</span></span>
          <span class="legend-item"><span class="legend-dot seg-time"></span> Time (15%): <span class="legend-pct">${timePct}%</span></span>
        </div>

        ${match.explanation ? `<p class="match-explanation">${escapeHtml(match.explanation)}</p>` : ""}

        <div style="display:flex;flex-wrap:wrap;gap:0.6rem;margin-top:0.85rem">
          <a href="#/items/${otherId}" class="btn btn-outline btn-sm">Inspect Case</a>
          ${canClaim ? `<a href="#/claim/${otherId}" class="btn btn-amber btn-sm">This is mine — claim it</a>` : ""}
        </div>
      </div>
    `;
  }

  function formatEventDetail(detail) {
    if (!detail || typeof detail !== "object") return "";
    const entries = Object.entries(detail).filter(([, v]) => v !== null && v !== undefined && v !== "");
    if (!entries.length) return "";
    return `<div class="attr-chips" style="margin-top:0.45rem">${entries
      .slice(0, 6)
      .map(([k, v]) => {
        const displayVal = Array.isArray(v)
          ? v.join(", ")
          : typeof v === "object"
          ? JSON.stringify(v)
          : String(v);
        return `<span class="attr-chip"><span class="attr-key">${escapeHtml(k.replace(/_/g, " "))}:</span> <span class="attr-val">${escapeHtml(displayVal)}</span></span>`;
      })
      .join("")}</div>`;
  }

  function AgentEventRow(ev, isNew = false) {
    const agent = ev.agent || "Orchestrator";
    const refs = [];
    if (ev.item_id) refs.push(`<a href="#/items/${ev.item_id}" class="case-id">${formatCaseId(ev.item_id)}</a>`);
    if (ev.claim_id) refs.push(`<span class="case-id">CLAIM-${ev.claim_id}</span>`);

    return `
      <div class="event-row ${isNew ? "is-new" : ""}" data-event-id="${ev.id}">
        <div class="agent-icon agent-${escapeHtml(agent)}" aria-hidden="true">${iconSvg(agent)}</div>
        <div>
          <div class="event-title-line">
            <span class="event-agent-name">${escapeHtml(agent)}</span>
            <span class="event-action">${escapeHtml(ev.action)}</span>
            ${refs.join(" ")}
          </div>
          <div class="event-detail">${formatEventDetail(ev.detail)}</div>
        </div>
        <div class="event-meta">
          <div>${escapeHtml(formatRelativeTime(ev.created_at) || formatDateTime(ev.created_at))}</div>
          ${ev.duration_ms !== null && ev.duration_ms !== undefined ? `<span class="duration-pill">${ev.duration_ms} ms</span>` : ""}
        </div>
      </div>
    `;
  }

  function PipelineStepper(steps) {
    return `
      <div class="pipeline" aria-label="Autonomous agent workflow progress">
        ${steps
          .map(
            (s) => `
          <div class="pipeline-step ${s.state === "active" ? "is-active" : s.state === "done" ? "is-done" : ""}">
            <div style="display:flex;align-items:center;justify-content:space-between;gap:0.5rem;margin-bottom:0.45rem">
              <div style="display:flex;align-items:center;gap:0.5rem">
                <span class="agent-icon agent-${escapeHtml(s.agent)}" style="width:30px;height:30px">${iconSvg(s.agent)}</span>
                <strong>${escapeHtml(s.title)}</strong>
              </div>
              <span class="pipeline-status">${escapeHtml(s.stateLabel || s.state)}</span>
            </div>
            <p class="form-hint" style="margin:0">${escapeHtml(s.summary || "")}</p>
            ${s.durationMs !== null && s.durationMs !== undefined ? `<span class="duration-pill" style="margin-top:0.5rem">${s.durationMs} ms</span>` : ""}
          </div>`
          )
          .join("")}
      </div>
    `;
  }

  function SkeletonCards(count = 6) {
    return `<div class="cards-grid" role="status" aria-label="Loading items"><span class="sr-only">Loading items...</span>${Array.from({ length: count })
      .map(
        () => `
        <div class="card" style="overflow:hidden" aria-hidden="true">
          <div class="skeleton" style="height:175px;border-radius:0"></div>
          <div style="padding:1rem;display:grid;gap:0.65rem">
            <div class="skeleton" style="height:18px;width:72%"></div>
            <div class="skeleton" style="height:14px;width:94%"></div>
            <div class="skeleton" style="height:14px;width:55%"></div>
          </div>
        </div>`
      )
      .join("")}</div>`;
  }

  function SkeletonRows(count = 4) {
    return `<div class="timeline-list" role="status" aria-label="Loading activity"><span class="sr-only">Loading activity...</span>${Array.from({ length: count })
      .map(
        () => `
        <div class="card card-pad" style="display:grid;gap:0.5rem" aria-hidden="true">
          <div class="skeleton" style="height:16px;width:45%"></div>
          <div class="skeleton" style="height:14px;width:85%"></div>
        </div>`
      )
      .join("")}</div>`;
  }

  function EmptyState({ title, body, actionHref = "", actionLabel = "", actionId = "", headingTag = "h2" }) {
    const tag = headingTag === "h3" ? "h3" : "h2";
    const actionHtml = actionHref
      ? `<a href="${escapeHtml(actionHref)}" class="btn btn-amber" style="margin-top:1rem">${escapeHtml(actionLabel)}</a>`
      : actionId
      ? `<button type="button" id="${escapeHtml(actionId)}" class="btn btn-outline" style="margin-top:1rem">${escapeHtml(actionLabel)}</button>`
      : "";
    return `
      <div class="empty-state">
        <div>${iconSvg("search")}</div>
        <${tag}>${escapeHtml(title)}</${tag}>
        <p style="margin:0 auto;max-width:48ch">${escapeHtml(body)}</p>
        ${actionHtml}
      </div>
    `;
  }

  function setBusy(el, busy) {
    if (!el) return;
    el.setAttribute("aria-busy", busy ? "true" : "false");
  }

  function setFieldError(inputEl, message) {
    if (!inputEl) return;
    const errId = `${inputEl.id}-error`;
    let errEl = document.getElementById(errId);
    if (!errEl) {
      errEl = document.createElement("p");
      errEl.id = errId;
      errEl.className = "field-error";
      errEl.setAttribute("aria-live", "polite");
      inputEl.insertAdjacentElement("afterend", errEl);
    }
    if (message) {
      inputEl.setAttribute("aria-invalid", "true");
      inputEl.setAttribute("aria-describedby", errId);
      errEl.textContent = message;
      errEl.hidden = false;
    } else {
      inputEl.removeAttribute("aria-invalid");
      if (inputEl.getAttribute("aria-describedby") === errId) {
        inputEl.removeAttribute("aria-describedby");
      }
      errEl.textContent = "";
      errEl.hidden = true;
    }
  }

  function clearFormErrors(formEl) {
    if (!formEl) return;
    formEl.querySelectorAll("[aria-invalid='true']").forEach((el) => setFieldError(el, ""));
  }

  const Toast = {
    show(message, type = "info", durationMs = 4200) {
      const root = document.getElementById("toast-root");
      if (!root) return;
      const el = document.createElement("div");
      el.className = `toast ${type === "error" ? "is-error" : type === "success" ? "is-success" : ""}`;
      el.setAttribute("role", type === "error" ? "alert" : "status");
      el.innerHTML = `
        <span>${escapeHtml(message)}</span>
        <button type="button" class="toast-close" aria-label="Dismiss notification">&times;</button>
      `;
      const closeBtn = el.querySelector(".toast-close");
      const remove = () => {
        if (el.parentNode) el.parentNode.removeChild(el);
      };
      closeBtn.addEventListener("click", remove);
      root.appendChild(el);
      if (durationMs > 0) {
        setTimeout(remove, durationMs);
      }
    }
  };

  const Modal = {
    open({ title, bodyHtml, onMount }) {
      const root = document.getElementById("modal-root");
      if (!root) return;
      const previousFocus = document.activeElement;
      const bgLandmarks = Array.from(
        document.querySelectorAll("header.site-header, main.main-content, footer.site-footer")
      );
      bgLandmarks.forEach((el) => el.setAttribute("aria-hidden", "true"));

      root.innerHTML = `
        <div class="modal-panel" role="dialog" aria-modal="true" aria-labelledby="modal-heading">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:1rem;margin-bottom:1rem">
            <h2 id="modal-heading" style="margin:0;font-size:1.2rem">${escapeHtml(title)}</h2>
            <button type="button" id="modal-close-btn" class="btn btn-outline btn-sm" aria-label="Close modal">Close</button>
          </div>
          <div id="modal-body">${bodyHtml}</div>
        </div>
      `;
      root.hidden = false;
      root.setAttribute("aria-hidden", "false");

      const panel = root.querySelector(".modal-panel");
      const getFocusable = () =>
        Array.from(
          panel.querySelectorAll(
            'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])'
          )
        );

      const close = () => {
        root.hidden = true;
        root.setAttribute("aria-hidden", "true");
        root.innerHTML = "";
        bgLandmarks.forEach((el) => el.removeAttribute("aria-hidden"));
        document.removeEventListener("keydown", onKeyDown);
        if (previousFocus && typeof previousFocus.focus === "function") {
          previousFocus.focus();
        }
      };

      const onKeyDown = (e) => {
        if (e.key === "Escape") {
          e.preventDefault();
          close();
          return;
        }
        if (e.key === "Tab") {
          const focusable = getFocusable();
          if (!focusable.length) {
            e.preventDefault();
            return;
          }
          const first = focusable[0];
          const last = focusable[focusable.length - 1];
          if (e.shiftKey && document.activeElement === first) {
            e.preventDefault();
            last.focus();
          } else if (!e.shiftKey && document.activeElement === last) {
            e.preventDefault();
            first.focus();
          }
        }
      };

      document.addEventListener("keydown", onKeyDown);
      root.querySelector("#modal-close-btn").addEventListener("click", close);
      root.addEventListener("click", (e) => {
        if (e.target === root) close();
      });

      if (typeof onMount === "function") {
        onMount({ close, body: root.querySelector("#modal-body") });
      }
      root.querySelector("#modal-close-btn").focus();
      return { close };
    }
  };

  global.UI = {
    CATEGORIES,
    STATUS_LABELS,
    escapeHtml,
    safeStorage,
    getRememberedUser,
    setRememberedUser,
    categoryLabel,
    statusLabel,
    formatCaseId,
    formatDateTime,
    formatRelativeTime,
    toPublicImageSrc,
    pct,
    iconSvg,
    ItemCard,
    StackedScoreBar,
    AgentEventRow,
    PipelineStepper,
    SkeletonCards,
    SkeletonRows,
    EmptyState,
    setBusy,
    setFieldError,
    clearFormErrors,
    Toast,
    Modal
  };
})(window);
