/**
 * API client for Backtrack.
 * Maps 1:1 to docs/CONTRACT.md endpoints and delegates to MockAPI when ?mock=1.
 */
(function (global) {
  "use strict";

  function isMockMode() {
    try {
      const params = new URLSearchParams(global.location.search);
      return params.get("mock") === "1";
    } catch (_err) {
      return false;
    }
  }

  /** Merge the Google ID token (when signed in) into request headers. */
  function withAuth(options = {}) {
    const token = global.Auth && global.Auth.token();
    if (!token) return options;
    return { ...options, headers: { ...(options.headers || {}), Authorization: `Bearer ${token}` } };
  }

  async function request(path, options = {}) {
    const res = await fetch(path, withAuth(options));
    const contentType = res.headers.get("content-type") || "";
    let payload = null;
    if (contentType.includes("application/json")) {
      payload = await res.json().catch(() => null);
    } else {
      const text = await res.text().catch(() => "");
      payload = text ? { detail: text } : null;
    }
    if (!res.ok) {
      const message =
        (payload && typeof payload.detail === "string" && payload.detail) ||
        `Request failed (${res.status})`;
      const err = new Error(message);
      err.status = res.status;
      err.detail = message;
      throw err;
    }
    return payload;
  }

  function buildQuery(params) {
    const qs = new URLSearchParams();
    Object.entries(params || {}).forEach(([k, v]) => {
      if (v !== undefined && v !== null && String(v).trim() !== "") {
        qs.set(k, String(v).trim());
      }
    });
    const encoded = qs.toString();
    return encoded ? `?${encoded}` : "";
  }

  const API = {
    isMockMode,

    health() {
      if (isMockMode()) return global.MockAPI.health();
      return request("/health");
    },

    getLocations() {
      if (isMockMode()) return global.MockAPI.getLocations();
      return request("/api/locations");
    },

    createItem(formData) {
      if (isMockMode()) return global.MockAPI.createItem(formData);
      return request("/api/items", { method: "POST", body: formData });
    },

    listItems(filters = {}) {
      if (isMockMode()) return global.MockAPI.listItems(filters);
      return request(`/api/items${buildQuery(filters)}`);
    },

    getItem(id) {
      if (isMockMode()) return global.MockAPI.getItem(id);
      return request(`/api/items/${encodeURIComponent(id)}`);
    },

    getItemMatches(id) {
      if (isMockMode()) return global.MockAPI.getItemMatches(id);
      return request(`/api/items/${encodeURIComponent(id)}/matches`);
    },

    getMyItems(contact) {
      if (isMockMode()) return global.MockAPI.getMyItems(contact);
      return request(`/api/my/items${buildQuery({ contact })}`);
    },

    createClaim(payload) {
      if (isMockMode()) return global.MockAPI.createClaim(payload);
      return request("/api/claims", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
    },

    submitClaimAnswers(claimId, answers) {
      if (isMockMode()) return global.MockAPI.submitClaimAnswers(claimId, answers);
      return request(`/api/claims/${encodeURIComponent(claimId)}/answers`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ answers })
      });
    },

    async getClaimImageSrc(claimId) {
      if (isMockMode()) return global.MockAPI.getClaimImageSrc(claimId);
      const res = await fetch(`/api/claims/${encodeURIComponent(claimId)}/image`, withAuth());
      if (!res.ok) {
        const errPayload = await res.json().catch(() => null);
        throw new Error((errPayload && errPayload.detail) || `Failed to load verified image (${res.status})`);
      }
      const blob = await res.blob();
      return URL.createObjectURL(blob);
    },

    getNotifications(contact) {
      if (isMockMode()) return global.MockAPI.getNotifications(contact);
      return request(`/api/notifications${buildQuery({ contact })}`);
    },

    markNotificationRead(id) {
      if (isMockMode()) return global.MockAPI.markNotificationRead(id);
      return request(`/api/notifications/${encodeURIComponent(id)}/read`, {
        method: "POST"
      });
    },

    verifyHandoff(code) {
      if (isMockMode()) return global.MockAPI.verifyHandoff(code);
      return request("/api/handoff/verify", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ code })
      });
    },

    getEvents(params = {}) {
      if (isMockMode()) return global.MockAPI.getEvents(params);
      return request(`/api/events${buildQuery(params)}`);
    },

    getRecentEvents(limit = 50) {
      if (isMockMode()) return global.MockAPI.getRecentEvents(limit);
      return request(`/api/events/recent${buildQuery({ limit })}`);
    },

    getStats() {
      if (isMockMode()) return global.MockAPI.getStats();
      return request("/api/stats");
    }
  };

  global.API = API;
})(window);
