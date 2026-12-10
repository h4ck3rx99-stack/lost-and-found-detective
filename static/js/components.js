/**
 * Reusable UI components and safe browser utilities for Backtrack.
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
    const googleUser = global.Auth && global.Auth.user();
    if (googleUser) return { name: googleUser.name, contact: googleUser.email, google: true };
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
    return `CASE #LF-${String(id ?? 0).padStart(4, "0")}`;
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

  /** Format an ISO timestamp as a 24h HH:MM:SS clock for case-log rows. */
  function formatClock(iso) {
    const d = parseUtcDate(iso);
    if (!d) return "--:--:--";
    const pad = (n) => String(n).padStart(2, "0");
    return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}`;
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
      search: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>`,
      tag: `<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20.6 13.4 13.4 20.6a2 2 0 0 1-2.8 0L3 13V3h10l7.6 7.6a2 2 0 0 1 0 2.8Z"/><circle cx="7.5" cy="7.5" r="1.5"/></svg>`,
      camera: `<svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 8h3l2-3h6l2 3h3a1 1 0 0 1 1 1v10a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V9a1 1 0 0 1 1-1Z"/><circle cx="12" cy="13.5" r="3.5"/></svg>`,
      upload: `<svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 16V4m0 0-4.5 4.5M12 4l4.5 4.5"/><path d="M4 15v4a1 1 0 0 0 1 1h14a1 1 0 0 0 1-1v-4"/></svg>`,
      check: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m5 12.5 4.5 4.5L19 7.5"/></svg>`,
      building: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 21V5a1 1 0 0 1 1-1h9a1 1 0 0 1 1 1v16M15 10h4a1 1 0 0 1 1 1v10M3 21h18M8 8h3M8 12h3M8 16h3"/></svg>`,
      bell: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M18 8a6 6 0 0 0-12 0c0 7-3 9-3 9h18s-3-2-3-9"/><path d="M13.7 21a2 2 0 0 1-3.4 0"/></svg>`,
      sparkle: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v4M12 17v4M3 12h4M17 12h4M6 6l2.5 2.5M15.5 15.5 18 18M6 18l2.5-2.5M15.5 8.5 18 6"/></svg>`,
      percent: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" aria-hidden="true"><path d="M19 5 5 19"/><circle cx="7" cy="7" r="2.5"/><circle cx="17" cy="17" r="2.5"/></svg>`,
      returned: `<svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 14 4 9l5-5"/><path d="M4 9h11a5 5 0 0 1 0 10h-3"/></svg>`,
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
    const kind = isFound ? "found" : "lost";
    const imgSrc = toPublicImageSrc(item.public_image_url);
    const safeTitle = escapeHtml(item.title);
    const caseId = formatCaseId(item.id);
    const mediaHtml = imgSrc
      ? `<img src="${escapeHtml(imgSrc)}" alt="${isFound ? `Blurred preview of found item: ${safeTitle}` : `Photo of lost item: ${safeTitle}`}" loading="lazy" />`
      : `<div class="case-media-empty">${iconSvg("camera")}<span>No photo attached</span></div>`;

    const lockHtml = isFound && imgSrc
      ? `<div class="lock-overlay"><span class="lock-badge">${iconSvg("lock")} Verify to view</span></div>`
      : "";

    return `
      <article class="case-card case-card-${kind}">
        <div class="case-card-strip">
          <span class="tag-hole" aria-hidden="true"></span>
          <span class="case-id">${caseId}</span>
          <span class="stamp stamp-${kind}">${isFound ? "Found" : "Lost"}</span>
        </div>
        <a href="#/items/${item.id}" class="case-media ${isFound && imgSrc ? "is-blurred" : ""}" aria-label="Open ${caseId}: ${safeTitle}">
          ${mediaHtml}
          ${lockHtml}
        </a>
        <div class="case-body">
          <div class="badge-group">
            <span class="badge badge-category">${escapeHtml(categoryLabel(item.category))}</span>
            <span class="badge badge-status-${escapeHtml(item.status)}">${escapeHtml(statusLabel(item.status))}</span>
          </div>
          <h3 class="case-title"><a href="#/items/${item.id}">${safeTitle}</a></h3>
          <p class="case-desc">${escapeHtml(item.description)}</p>
          <div class="case-meta">
            <span>${iconSvg("pin")} ${escapeHtml(item.location_name)}</span>
            <span title="${escapeHtml(formatDateTime(item.occurred_at))}">${iconSvg("clock")} ${escapeHtml(formatRelativeTime(item.occurred_at) || formatDateTime(item.occurred_at))}</span>
          </div>
        </div>
      </article>
    `;
  }

  /** Match card: total-score ring plus a labelled 4-segment factor breakdown. */
  function StackedScoreBar(match, currentItemId = null) {
    const imgPct = pct(match.image_score);
    const txtPct = pct(match.text_score);
    const locPct = pct(match.location_score);
    const timePct = pct(match.time_score);
    const totalPct = pct(match.total_score);
    const isStrong = totalPct >= 65;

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

    const segments = [
      ["image", "Image", imgPct, 35],
      ["text", "Text", txtPct, 30],
      ["location", "Location", locPct, 20],
      ["time", "Time", timePct, 15]
    ];

    return `
      <div class="match-card">
        <div class="match-header">
          <div class="score-ring ${isStrong ? "is-strong" : ""}" style="--p:${totalPct}" role="img" aria-label="Total match score ${totalPct} percent">
            <span class="score-ring-value" aria-hidden="true">${totalPct}<small>%</small></span>
          </div>
          <div class="match-info">
            <div class="match-kicker">
              <span class="case-id">${formatCaseId(otherId)}</span>
              <span class="match-strength ${isStrong ? "is-strong" : ""}">${isStrong ? "Strong match" : "Possible match"}</span>
            </div>
            ${otherItem ? `<span class="match-title">${escapeHtml(otherItem.title)}</span>` : ""}
            ${otherItem ? `<span class="match-meta">${otherItem.type === "found" ? "Found" : "Lost"} &middot; ${escapeHtml(otherItem.location_name)} &middot; ${escapeHtml(formatDateTime(otherItem.occurred_at))}</span>` : ""}
          </div>
        </div>

        <div class="score-bar-track" role="img" aria-label="Score breakdown: Image ${imgPct}%, Text ${txtPct}%, Location ${locPct}%, Time ${timePct}%">
          ${segments
            .map(
              ([key, label, value, weight]) => `
            <div class="score-seg seg-${key}" title="${label} similarity ${value}% (weight ${weight}%)">
              <div class="seg-head"><span class="seg-label">${label}</span><span class="seg-pct">${value}%</span></div>
              <div class="seg-track"><span class="seg-fill" style="width:${value}%"></span></div>
              <span class="seg-weight">weight ${weight}%</span>
            </div>`
            )
            .join("")}
        </div>

        ${match.explanation ? `<p class="match-explanation">${escapeHtml(match.explanation)}</p>` : ""}

        <div class="match-actions">
          <a href="#/items/${otherId}" class="btn btn-outline btn-sm">Inspect case</a>
          ${canClaim ? `<a href="#/claim/${otherId}" class="btn btn-amber btn-sm">This is mine — claim it</a>` : ""}
        </div>
      </div>
    `;
  }

  function formatEventDetail(detail) {
    if (!detail || typeof detail !== "object") return "";
    const entries = Object.entries(detail).filter(([, v]) => v !== null && v !== undefined && v !== "");
    if (!entries.length) return "";
    return `<div class="attr-chips">${entries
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

  /** One case-log entry: monospace clock, agent node on the timeline, action and details. */
  function AgentEventRow(ev, isNew = false) {
    const agent = ev.agent || "Orchestrator";
    const refs = [];
    if (ev.item_id) refs.push(`<a href="#/items/${ev.item_id}" class="case-id">${formatCaseId(ev.item_id)}</a>`);
    if (ev.claim_id) refs.push(`<span class="case-id">CLAIM-${ev.claim_id}</span>`);
    const hasDuration = ev.duration_ms !== null && ev.duration_ms !== undefined;

    return `
      <div class="event-row ${isNew ? "is-new" : ""}" data-event-id="${ev.id}">
        <div class="event-time">
          <time datetime="${escapeHtml(ev.created_at || "")}">${escapeHtml(formatClock(ev.created_at))}</time>
          <span class="event-rel">${escapeHtml(formatRelativeTime(ev.created_at) || formatDateTime(ev.created_at))}</span>
        </div>
        <div class="event-node agent-icon agent-${escapeHtml(agent)}" aria-hidden="true">${iconSvg(agent)}</div>
        <div class="event-body">
          <div class="event-title-line">
            <span class="event-agent-name">${escapeHtml(agent)}</span>
            <span class="event-action">${escapeHtml(ev.action)}</span>
            ${refs.join(" ")}
            ${hasDuration ? `<span class="duration-pill" aria-label="Duration ${ev.duration_ms} milliseconds">${ev.duration_ms} ms</span>` : ""}
          </div>
          <div class="event-detail">${formatEventDetail(ev.detail)}</div>
        </div>
      </div>
    `;
  }

  function PipelineStepper(steps) {
    return `
      <ol class="pipeline" aria-label="Autonomous agent workflow progress">
        ${steps
          .map(
            (s) => `
          <li class="pipeline-step ${s.state === "active" ? "is-active" : s.state === "done" ? "is-done" : ""}">
            <div class="pipeline-step-head">
              <span class="agent-icon is-sm agent-${escapeHtml(s.agent)}" aria-hidden="true">${iconSvg(s.agent)}</span>
              <strong>${escapeHtml(s.title)}</strong>
              <span class="pipeline-status">${escapeHtml(s.stateLabel || s.state)}</span>
            </div>
            <p class="pipeline-summary">${escapeHtml(s.summary || "")}</p>
            ${s.durationMs !== null && s.durationMs !== undefined ? `<span class="duration-pill">${s.durationMs} ms</span>` : ""}
          </li>`
          )
          .join("")}
      </ol>
    `;
  }

  function SkeletonCards(count = 6) {
    return `<div class="cards-grid" role="status" aria-label="Loading items"><span class="sr-only">Loading items...</span>${Array.from({ length: count })
      .map(
        () => `
        <div class="card skeleton-card" aria-hidden="true">
          <div class="skeleton skeleton-media"></div>
          <div class="skeleton skeleton-img"></div>
          <div class="skeleton-lines">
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
        <div class="skeleton-row" aria-hidden="true">
          <div class="skeleton" style="height:36px;width:36px;border-radius:10px"></div>
          <div class="skeleton-stack">
            <div class="skeleton" style="height:16px;width:45%"></div>
            <div class="skeleton" style="height:14px;width:85%"></div>
          </div>
        </div>`
      )
      .join("")}</div>`;
  }

  const EMPTY_ILLUSTRATION = `
    <svg class="empty-illustration" viewBox="0 0 120 96" fill="none" aria-hidden="true">
      <rect x="14" y="22" width="72" height="56" rx="4" fill="#E9E3D6" stroke="#B9AE99" stroke-width="1.5"/>
      <path d="M14 30a4 4 0 0 1 4-4h20l6 6h38a4 4 0 0 1 4 4" stroke="#B9AE99" stroke-width="1.5"/>
      <rect x="26" y="46" width="34" height="3" rx="1.5" fill="#B9AE99"/>
      <rect x="26" y="55" width="22" height="3" rx="1.5" fill="#D9D1C1"/>
      <circle cx="82" cy="54" r="14" fill="#FBF9F4" stroke="#161512" stroke-width="2"/>
      <path d="m92 64 12 12" stroke="#161512" stroke-width="3" stroke-linecap="round"/>
      <path d="M76 50a7 7 0 0 1 7-3.5" stroke="#D9481F" stroke-width="2" stroke-linecap="round"/>
    </svg>`;

  function EmptyState({ title, body, actionHref = "", actionLabel = "", actionId = "", headingTag = "h2" }) {
    const tag = headingTag === "h3" ? "h3" : "h2";
    const actionHtml = actionHref
      ? `<a href="${escapeHtml(actionHref)}" class="btn btn-amber">${escapeHtml(actionLabel)}</a>`
      : actionId
      ? `<button type="button" id="${escapeHtml(actionId)}" class="btn btn-outline">${escapeHtml(actionLabel)}</button>`
      : "";
    return `
      <div class="empty-state">
        ${EMPTY_ILLUSTRATION}
        <${tag}>${escapeHtml(title)}</${tag}>
        <p>${escapeHtml(body)}</p>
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
    open({ title, bodyHtml, onMount, onClose }) {
      const root = document.getElementById("modal-root");
      if (!root) return;
      const previousFocus = document.activeElement;
      const bgLandmarks = Array.from(
        document.querySelectorAll("header.site-header, main.main-content, footer.site-footer, nav.bottom-nav")
      );
      bgLandmarks.forEach((el) => el.setAttribute("aria-hidden", "true"));

      root.innerHTML = `
        <div class="modal-panel" role="dialog" aria-modal="true" aria-labelledby="modal-heading">
          <div class="modal-head">
            <h2 id="modal-heading">${escapeHtml(title)}</h2>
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
        if (typeof onClose === "function") onClose();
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
    formatClock,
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
