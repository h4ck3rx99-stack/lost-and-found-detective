/**
 * Backtrack: security desk view (QR / code handoff redemption).
 */
(function (global) {
  "use strict";

  const { API } = global;
  const {
    escapeHtml,
    formatCaseId,
    ItemCard,
    setBusy,
    setFieldError,
    Toast
  } = global.UI;
  const {
    setViewHtml
  } = global.AppShared;

  let jsqrPromise = null;

  /* ========================================================================
     7. Security Desk View
     ======================================================================== */
  function loadJsQR() {
    if (global.jsQR) return Promise.resolve(global.jsQR);
    if (jsqrPromise) return jsqrPromise;
    jsqrPromise = new Promise((resolve, reject) => {
      const s = document.createElement("script");
      s.src = "https://cdn.jsdelivr.net/npm/jsqr@1.4.0/dist/jsQR.min.js";
      s.async = true;
      s.onload = () => resolve(global.jsQR);
      s.onerror = () => reject(new Error("Could not load QR scanner library from cdn.jsdelivr.net."));
      document.head.appendChild(s);
    });
    return jsqrPromise;
  }

  async function renderSecurityDesk() {
    setViewHtml(`
      <section class="page-section">
        <div class="container" style="max-width:780px">
          <div class="page-header">
            <div>
              <span class="eyebrow">Admin Block Ground Floor</span>
              <h1 class="page-title">Security Desk handoff</h1>
              <p class="page-lead">Verify a claimant's handoff code or scan their QR pass to release the item and mark the case as returned.</p>
            </div>
          </div>

          <div class="card card-pad stack">
            <form id="desk-verify-form" class="desk-form" novalidate>
              <div class="form-field">
                <label class="form-label" for="desk-code-input">Handoff code</label>
                <input id="desk-code-input" class="input desk-code-input" type="text" required placeholder="e.g., LF-849201" autocomplete="off" />
              </div>
              <button type="submit" id="desk-submit-btn" class="btn btn-amber btn-lg">Confirm Handoff</button>
              <button type="button" id="desk-scan-btn" class="btn btn-outline btn-lg">Scan QR with camera</button>
            </form>

            <div id="desk-scanner-wrap" class="scanner-box" hidden>
              <video id="desk-video" playsinline muted></video>
              <canvas id="desk-canvas" hidden></canvas>
              <div class="scanner-bar">
                <span>Point camera at claimant's QR pass</span>
                <button type="button" id="desk-stop-scan" class="btn-link-light">Stop Camera</button>
              </div>
            </div>

            <div id="desk-result"></div>
          </div>
        </div>
      </section>
    `);

    const codeInput = document.getElementById("desk-code-input");
    const resultEl = document.getElementById("desk-result");
    const scanBtn = document.getElementById("desk-scan-btn");
    const stopBtn = document.getElementById("desk-stop-scan");
    const scannerWrap = document.getElementById("desk-scanner-wrap");
    const video = document.getElementById("desk-video");
    const canvas = document.getElementById("desk-canvas");

    let stream = null;
    let rafId = null;

    function stopScanner() {
      if (rafId) {
        cancelAnimationFrame(rafId);
        rafId = null;
      }
      if (stream) {
        stream.getTracks().forEach((t) => t.stop());
        stream = null;
      }
      scannerWrap.hidden = true;
    }

    async function redeemCode(rawCode) {
      setFieldError(codeInput, "");
      const code = String(rawCode || "").trim().toUpperCase();
      if (!code) {
        setFieldError(codeInput, "Please enter a handoff code.");
        codeInput.focus();
        return;
      }
      const btn = document.getElementById("desk-submit-btn");
      btn.disabled = true;
      btn.textContent = "Verifying...";
      setBusy(resultEl, true);

      try {
        const res = await API.verifyHandoff(code);
        Toast.show(res.message, "success");
        resultEl.innerHTML = `
          <div role="status" aria-live="polite" class="result-success">
            <div class="section-head" style="margin:0">
              <span class="desk-stamp">HANDOFF CONFIRMED &middot; RETURNED</span>
              <span class="case-id">${formatCaseId(res.item.id)}</span>
            </div>
            <p>${escapeHtml(res.message)}</p>
            <div>${ItemCard(res.item)}</div>
          </div>
        `;
      } catch (err) {
        setFieldError(codeInput, err.message);
        Toast.show(err.message, "error");
        resultEl.innerHTML = `
          <div role="alert" class="result-error">
            <strong>Verification failed:</strong> ${escapeHtml(err.message)}
          </div>
        `;
      } finally {
        setBusy(resultEl, false);
        btn.disabled = false;
        btn.textContent = "Confirm Handoff";
      }
    }

    document.getElementById("desk-verify-form").addEventListener("submit", (e) => {
      e.preventDefault();
      redeemCode(codeInput.value);
    });

    scanBtn.addEventListener("click", async () => {
      if (!navigator.mediaDevices?.getUserMedia) {
        Toast.show("Camera access is not supported in this browser.", "error");
        return;
      }
      try {
        scanBtn.disabled = true;
        const jsQR = await loadJsQR();
        stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
        video.srcObject = stream;
        await video.play();
        scannerWrap.hidden = false;

        const ctx = canvas.getContext("2d", { willReadFrequently: true });
        const tick = () => {
          if (!stream) return;
          if (video.readyState === video.HAVE_ENOUGH_DATA) {
            canvas.width = video.videoWidth;
            canvas.height = video.videoHeight;
            ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
            const imageData = ctx.getImageData(0, 0, canvas.width, canvas.height);
            const qr = jsQR(imageData.data, imageData.width, imageData.height);
            if (qr && qr.data) {
              codeInput.value = qr.data.trim().toUpperCase();
              stopScanner();
              redeemCode(qr.data);
              return;
            }
          }
          rafId = requestAnimationFrame(tick);
        };
        rafId = requestAnimationFrame(tick);
      } catch (err) {
        Toast.show(err.message || "Could not start camera scanner.", "error");
        stopScanner();
      } finally {
        scanBtn.disabled = false;
      }
    });

    stopBtn.addEventListener("click", stopScanner);
    return stopScanner;
  }

  global.Views = global.Views || {};
  global.Views.renderSecurityDesk = renderSecurityDesk;
})(window);
