/**
 * Backtrack: claim and ownership-verification view (questions, grading, QR handoff).
 */
(function (global) {
  "use strict";

  const { API } = global;
  const {
    escapeHtml,
    getRememberedUser,
    setRememberedUser,
    statusLabel,
    formatCaseId,
    formatDateTime,
    pct,
    iconSvg,
    SkeletonRows,
    EmptyState,
    setBusy,
    setFieldError,
    clearFormErrors,
    Toast,
    Modal
  } = global.UI;
  const {
    refreshUnreadBadge,
    setViewHtml,
    renderSignInGate,
    identityLock
  } = global.AppShared;

  /* ========================================================================
     5. Claim & Verify View
     ======================================================================== */
  async function renderClaim(foundItemId) {
    if (
      renderSignInGate(
        "Ownership Verification",
        `Sign in to claim ${formatCaseId(foundItemId)}`,
        "Claims are tied to your verified Google account, so only you can answer the verification questions and collect the handoff pass."
      )
    ) {
      return null;
    }
    const remembered = getRememberedUser();
    setViewHtml(`
      <section class="page-section">
        <div class="container" style="max-width:780px">
          <div class="page-header">
            <div>
              <span class="eyebrow">Ownership Verification</span>
              <h1 class="page-title">Claim ${formatCaseId(foundItemId)}</h1>
              <p class="page-lead">VerifierAgent generates 3 private questions based on hidden details. Score &ge; 70% to unlock the unblurred photo and QR handoff pass.</p>
            </div>
            <a href="#/items/${foundItemId}" class="btn btn-outline btn-sm">&larr; Back to case</a>
          </div>
          <ol id="claim-steps" class="stepper" aria-label="Claim progress"></ol>
          <div id="claim-stage">${SkeletonRows(3)}</div>
        </div>
      </section>
    `);

    const stage = document.getElementById("claim-stage");
    const stepsEl = document.getElementById("claim-steps");

    /** Render the Questions → Verification → Handoff indicator; `failedAt` marks a locked step. */
    function setClaimStep(current, failedAt = 0) {
      const labels = ["Questions", "Verification", "Handoff"];
      stepsEl.innerHTML = labels
        .map((label, idx) => {
          const n = idx + 1;
          const state = n === failedAt ? "failed" : n < current || (current === 4 && n <= 3) ? "done" : n === current ? "current" : "todo";
          const stateText = { failed: "Locked", done: "Done", current: "In progress", todo: "Next" }[state];
          return `<li class="is-${state}" ${state === "current" ? 'aria-current="step"' : ""}>
            <span class="step-dot" aria-hidden="true">${state === "done" ? iconSvg("check") : n}</span>
            <span>${label}</span>
            <span class="step-state">${stateText}</span>
          </li>`;
        })
        .join("");
    }
    setClaimStep(1);
    setBusy(stage, true);
    let foundItem = null;
    try {
      foundItem = await API.getItem(foundItemId);
    } catch (err) {
      stepsEl.hidden = true;
      stage.innerHTML = EmptyState({ title: "Found item not found", body: err.message, actionHref: "#/browse", actionLabel: "Browse Cases", headingTag: "h2" });
      setBusy(stage, false);
      return;
    }
    setBusy(stage, false);
    // The user may have navigated away while the item was loading.
    if (!stage.isConnected) return null;

    if (foundItem.type !== "found") {
      stepsEl.hidden = true;
      stage.innerHTML = EmptyState({
        title: "Claims apply to found items only",
        body: "This record is a lost report. Browse found items to file an ownership claim.",
        actionHref: "#/browse",
        actionLabel: "Browse Found Items"
      });
      return;
    }

    if (foundItem.status === "returned") {
      stepsEl.hidden = true;
      stage.innerHTML = EmptyState({
        title: "Item already returned",
        body: "This item has already been redeemed at the Security Desk.",
        actionHref: "#/browse",
        actionLabel: "Browse Cases"
      });
      return;
    }

    // Step 1: Identify claimant
    stage.innerHTML = `
      <form id="claim-start-form" class="card card-pad stack" novalidate>
        <div class="form-intro">
          <div>
            <span class="eyebrow">Target found item</span>
            <div><strong>${escapeHtml(foundItem.title)}</strong></div>
            <div class="form-hint">${escapeHtml(foundItem.location_name)} &middot; ${escapeHtml(formatDateTime(foundItem.occurred_at))}</div>
          </div>
          <span class="badge badge-status-${escapeHtml(foundItem.status)}">${escapeHtml(statusLabel(foundItem.status))}</span>
        </div>

        <div class="form-grid">
          <div class="form-field">
            <label class="form-label" for="claimant-name">Your Full Name *</label>
            <input id="claimant-name" class="input" type="text" required value="${escapeHtml(remembered.name)}" placeholder="e.g., Diya Nair" ${identityLock(remembered)} />
          </div>
          <div class="form-field">
            <label class="form-label" for="claimant-contact">Your Email or Phone *</label>
            <input id="claimant-contact" class="input" type="text" required value="${escapeHtml(remembered.contact)}" placeholder="e.g., diya@svyasa.edu.in" ${identityLock(remembered)} />
          </div>
          <div class="form-field full">
            <label class="form-label" for="claim-lost-link">Link one of your lost reports (Optional)</label>
            <select id="claim-lost-link" class="select">
              <option value="">None / filing direct claim</option>
            </select>
          </div>
        </div>

        <div class="form-actions end" style="margin-top:0">
          <button type="submit" id="start-claim-btn" class="btn btn-amber btn-lg">Start Verification (3 Questions)</button>
        </div>
      </form>
    `;

    const contactInput = document.getElementById("claimant-contact");
    const lostSelect = document.getElementById("claim-lost-link");

    async function loadMyLostItems() {
      const c = contactInput.value.trim();
      if (!c) return;
      try {
        const mine = await API.getMyItems(c);
        const lostOnes = mine.filter((i) => i.type === "lost" && i.status !== "returned");
        lostSelect.innerHTML =
          `<option value="">None / filing direct claim</option>` +
          lostOnes.map((i) => `<option value="${i.id}">${formatCaseId(i.id)} — ${escapeHtml(i.title)}</option>`).join("");
      } catch (_err) {
        // ignore lookup failures
      }
    }
    loadMyLostItems();
    contactInput.addEventListener("blur", loadMyLostItems);

    document.getElementById("claim-start-form").addEventListener("submit", async (e) => {
      e.preventDefault();
      const startForm = e.currentTarget;
      clearFormErrors(startForm);
      const nameEl = document.getElementById("claimant-name");
      const name = nameEl.value.trim();
      const contact = contactInput.value.trim();
      const lostId = lostSelect.value ? Number(lostSelect.value) : null;
      if (!name || !contact) {
        if (!name) setFieldError(nameEl, "Please enter your full name.");
        if (!contact) setFieldError(contactInput, "Please enter your email or phone.");
        (!name ? nameEl : contactInput).focus();
        Toast.show("Please enter your name and contact.", "error");
        return;
      }

      setRememberedUser(name, contact);
      refreshUnreadBadge();
      const btn = document.getElementById("start-claim-btn");
      btn.disabled = true;
      btn.textContent = "Generating questions...";
      setBusy(stage, true);

      try {
        const created = await API.createClaim({
          found_item_id: Number(foundItemId),
          lost_item_id: lostId,
          claimant_name: name,
          claimant_contact: contact
        });
        renderQuestionStep(created.claim_id, created.questions);
      } catch (err) {
        Toast.show(err.message, "error");
        btn.disabled = false;
        btn.textContent = "Start Verification (3 Questions)";
      } finally {
        setBusy(stage, false);
      }
    });

    function renderQuestionStep(claimId, questions, lastFeedback = null) {
      setClaimStep(1);
      const feedbackBanner = lastFeedback
        ? `<div class="feedback-banner" role="status" aria-live="polite">
             <strong>Attempt scored <span class="mono">${pct(lastFeedback.score)}%</span> (needs 70%)</strong>
             <p>${escapeHtml(lastFeedback.reasoning)}</p>
             <p><strong>Attempts remaining: <span class="mono">${lastFeedback.attempts_left}</span></strong></p>
           </div>`
        : "";

      stage.innerHTML = `
        ${feedbackBanner}
        <form id="claim-answers-form" class="card card-pad stack" novalidate>
          <div>
            <span class="eyebrow">Claim #${claimId} &middot; VerifierAgent</span>
            <h2 style="margin:var(--s-2) 0 var(--s-1);font-size:1.3rem">Answer these 3 ownership questions</h2>
            <p class="form-hint" style="margin:0">Be specific about hidden stickers, initials, wear, or contents.</p>
          </div>
          ${questions
            .map(
              (q, idx) => `
            <div class="form-field question-card">
              <label class="form-label" for="ans-${idx}"><span class="q-num">Q${idx + 1}</span><span>${escapeHtml(q)}</span></label>
              <textarea id="ans-${idx}" class="textarea" style="min-height:84px" required placeholder="Enter your specific answer..."></textarea>
            </div>`
            )
            .join("")}
          <div class="form-actions end" style="margin-top:0">
            <button type="submit" id="submit-answers-btn" class="btn btn-amber btn-lg">Submit Answers for AI Grading</button>
          </div>
        </form>
      `;

      document.getElementById("claim-answers-form").addEventListener("submit", async (e) => {
        e.preventDefault();
        const ansForm = e.currentTarget;
        clearFormErrors(ansForm);
        const inputs = questions.map((_, idx) => document.getElementById(`ans-${idx}`));
        const answers = inputs.map((el) => el.value.trim());
        const missingIdx = answers.findIndex((a) => !a);
        if (missingIdx !== -1) {
          inputs.forEach((el, idx) => {
            if (!answers[idx]) setFieldError(el, "Please provide an answer to this question.");
          });
          inputs[missingIdx].focus();
          Toast.show("Please answer all 3 questions.", "error");
          return;
        }
        const btn = document.getElementById("submit-answers-btn");
        btn.disabled = true;
        btn.textContent = "VerifierAgent grading...";
        setBusy(stage, true);
        setClaimStep(2);

        try {
          const res = await API.submitClaimAnswers(claimId, answers);
          refreshUnreadBadge();
          if (res.status === "approved") {
            renderApproved(claimId, res);
          } else if (res.status === "locked" || res.attempts_left <= 0) {
            renderLocked(res);
          } else {
            renderQuestionStep(claimId, questions, res);
          }
        } catch (err) {
          Toast.show(err.message, "error");
          setClaimStep(1);
          btn.disabled = false;
          btn.textContent = "Submit Answers for AI Grading";
        } finally {
          setBusy(stage, false);
        }
      });
    }

    async function renderApproved(claimId, res) {
      let unblurredUrl = "";
      if (foundItem && foundItem.public_image_url) {
        try {
          unblurredUrl = await API.getClaimImageSrc(claimId);
        } catch (_err) {
          unblurredUrl = "";
        }
      }

      const rawQr = res.handoff?.qr_png_base64 || "";
      const qrSrc = rawQr
        ? rawQr.startsWith("data:")
          ? rawQr
          : `data:image/png;base64,${rawQr}`
        : "";

      const handoffCode = escapeHtml(res.handoff?.code || "");
      setClaimStep(3);
      stage.innerHTML = `
        <div class="handoff-pass">
          <div class="handoff-pass-head">
            <div>
              <span class="eyebrow eyebrow-dark">${iconSvg("check")} Ownership verified &middot; <span class="mono">${pct(res.score)}%</span></span>
              <h2>Recovery handoff pass</h2>
            </div>
            <div class="handoff-code-box">${handoffCode}</div>
          </div>
          <div class="handoff-body">
            <div class="pickup-note">
              ${iconSvg("building")}
              <span><strong>Pickup:</strong> Show this at the Security Desk, Admin Block</span>
            </div>

            <div class="handoff-grid">
              <div class="qr-panel">
                <span class="qr-caption">Scan at the desk</span>
                ${
                  qrSrc
                    ? `<img src="${escapeHtml(qrSrc)}" alt="QR code for handoff code ${handoffCode}" class="qr-frame" />`
                    : `<div class="qr-frame" style="display:grid;place-items:center;font-family:var(--font-mono)">${handoffCode}</div>`
                }
                <span class="qr-caption">Handoff code</span>
                <span class="qr-code-big">${handoffCode}</span>
                <div class="btn-row" style="justify-content:center">
                  ${qrSrc ? `<button type="button" id="enlarge-qr-btn" class="btn btn-outline btn-sm">Enlarge QR</button>` : ""}
                  <a href="#/desk" class="btn btn-navy btn-sm">Open Security Desk simulator</a>
                </div>
              </div>
              <div class="stack">
                <div class="evidence-section">
                  <h3>Unblurred evidence photo</h3>
                  ${
                    unblurredUrl
                      ? `<div class="reveal-photo">
                          <img src="${escapeHtml(unblurredUrl)}" alt="Unblurred verified photo of ${escapeHtml(foundItem.title)}" />
                          <span class="stamp stamp-found">Verified</span>
                        </div>`
                      : `<p class="form-hint">No original photo was uploaded for this item.</p>`
                  }
                </div>
                <div class="evidence-section">
                  <h3>VerifierAgent reasoning</h3>
                  <p style="color:#374151">${escapeHtml(res.reasoning)}</p>
                </div>
              </div>
            </div>
          </div>
        </div>
      `;
      document.getElementById("enlarge-qr-btn")?.addEventListener("click", () => {
        Modal.open({
          title: `Security Desk Pass · ${res.handoff?.code || ""}`,
          bodyHtml: `
            <div class="modal-qr">
              <img src="${escapeHtml(qrSrc)}" alt="Enlarged QR pass" />
              <div class="handoff-code-box">${handoffCode}</div>
              <p class="form-hint" style="margin:0">Show this at the Security Desk, Admin Block</p>
            </div>
          `
        });
      });
      Toast.show("Verification passed! Handoff pass issued.", "success");
    }

    function renderLocked(res) {
      setClaimStep(2, 2);
      stage.innerHTML = `
        <div class="card card-pad locked-card">
          <span class="stamp stamp-lost" style="margin-left:0">Claim locked</span>
          <h2>Maximum verification attempts reached</h2>
          <p style="color:#374151">${escapeHtml(res.reasoning || "This claim has been locked after 3 unsuccessful attempts.")}</p>
          <p style="margin-bottom:1.25rem">Please visit the <strong>Security Desk, Admin Block</strong> with physical ID or purchase proof for manual verification.</p>
          <a href="#/browse" class="btn btn-outline">Return to Case Files</a>
        </div>
      `;
      Toast.show("Claim locked after 3 failed attempts.", "error");
    }
  }

  global.Views = global.Views || {};
  global.Views.renderClaim = renderClaim;
})(window);
