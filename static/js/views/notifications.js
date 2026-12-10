/**
 * Backtrack: notifications inbox view.
 */
(function (global) {
  "use strict";

  const { API } = global;
  const {
    escapeHtml,
    getRememberedUser,
    setRememberedUser,
    formatCaseId,
    formatDateTime,
    iconSvg,
    SkeletonRows,
    EmptyState,
    setBusy,
    Toast
  } = global.UI;
  const {
    refreshUnreadBadge,
    setViewHtml,
    renderSignInGate,
    identityLock
  } = global.AppShared;

  /* ========================================================================
     6. Notifications Inbox View
     ======================================================================== */
  async function renderNotifications() {
    if (
      renderSignInGate(
        "Campus Inbox",
        "Sign in to see your notifications",
        "Your inbox holds match alerts, claim updates and handoff passes for your Google account."
      )
    ) {
      return null;
    }
    const remembered = getRememberedUser();
    setViewHtml(`
      <section class="page-section">
        <div class="container" style="max-width:860px">
          <div class="page-header">
            <div>
              <span class="eyebrow">Campus Inbox</span>
              <h1 class="page-title">Notifications</h1>
              <p class="page-lead">Match alerts, claim updates, verification results, and handoff confirmations for your contact.</p>
            </div>
          </div>

          <form id="notif-contact-form" class="card card-pad desk-form" style="margin-bottom:var(--s-5)">
            <div class="form-field">
              <label class="form-label" for="notif-contact-input">Active campus contact</label>
              <input id="notif-contact-input" class="input" type="text" value="${escapeHtml(remembered.contact)}" placeholder="e.g., diya@svyasa.edu.in" ${identityLock(remembered)} />
            </div>
            <button type="submit" class="btn btn-navy">Load inbox</button>
          </form>

          <div id="notif-list">${SkeletonRows(3)}</div>
        </div>
      </section>
    `);

    const contactInput = document.getElementById("notif-contact-input");
    const listEl = document.getElementById("notif-list");

    async function loadInbox() {
      const contact = contactInput.value.trim();
      if (!contact) {
        listEl.innerHTML = EmptyState({
          title: "No contact selected yet",
          body: "Enter your campus email or phone above (or submit a lost/found report) to check your notifications.",
          headingTag: "h2"
        });
        setBusy(listEl, false);
        return;
      }
      setRememberedUser(undefined, contact);
      setBusy(listEl, true);
      listEl.innerHTML = SkeletonRows(3);

      try {
        const items = await API.getNotifications(contact);
        refreshUnreadBadge(items);
        if (!items.length) {
          listEl.innerHTML = EmptyState({
            title: "Inbox is clear",
            body: `No notifications found for ${contact} yet.`,
            actionHref: "#/browse",
            actionLabel: "Browse Case Files",
            headingTag: "h2"
          });
          return;
        }
        const kindIcons = {
          match_found: "sparkle",
          claim_received: "VerifierAgent",
          verification_passed: "check",
          verification_failed: "lock",
          handoff_ready: "HandoffAgent",
          item_returned: "returned",
          flagged: "bell"
        };
        listEl.innerHTML = `
          <div class="notif-list">
            ${items
              .map(
                (n) => `
              <article class="notif-card ${n.read ? "" : "is-unread"}" data-notif-id="${n.id}">
                <span class="notif-icon" aria-hidden="true">${iconSvg(kindIcons[n.kind] || "bell")}</span>
                <div>
                  <div class="badge-group">
                    <span class="badge ${n.read ? "badge-category" : "badge-status-matched"}">${escapeHtml(n.kind.replace(/_/g, " "))}</span>
                    <span class="form-hint mono">${escapeHtml(formatDateTime(n.created_at))}</span>
                    ${n.read ? "" : `<span class="sr-only">Unread</span>`}
                  </div>
                  <h2>${escapeHtml(n.title)}</h2>
                  <p>${escapeHtml(n.body)}</p>
                  <div class="notif-actions">
                    <a href="#/items/${n.item_id}" class="btn btn-outline btn-sm">Open ${formatCaseId(n.item_id)}</a>
                  </div>
                </div>
                <div>
                  ${
                    n.read
                      ? `<span class="notif-read">Read</span>`
                      : `<button type="button" class="btn btn-amber btn-sm mark-read-btn" data-id="${n.id}">Mark read</button>`
                  }
                </div>
              </article>`
              )
              .join("")}
          </div>
        `;

        listEl.querySelectorAll(".mark-read-btn").forEach((btn) => {
          btn.addEventListener("click", async () => {
            const id = btn.getAttribute("data-id");
            btn.disabled = true;
            try {
              await API.markNotificationRead(id);
              Toast.show("Marked as read.", "success");
              loadInbox();
            } catch (err) {
              Toast.show(err.message, "error");
              btn.disabled = false;
            }
          });
        });
      } catch (err) {
        Toast.show(err.message, "error");
        listEl.innerHTML = EmptyState({ title: "Could not load notifications", body: err.message, headingTag: "h2" });
      } finally {
        setBusy(listEl, false);
      }
    }

    document.getElementById("notif-contact-form").addEventListener("submit", (e) => {
      e.preventDefault();
      loadInbox();
    });

    loadInbox();
  }

  global.Views = global.Views || {};
  global.Views.renderNotifications = renderNotifications;
})(window);
