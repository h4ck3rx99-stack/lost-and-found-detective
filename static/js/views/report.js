/**
 * Backtrack: report lost / found view, with camera capture and client-side photo downscaling.
 */
(function (global) {
  "use strict";

  const { API } = global;
  const {
    escapeHtml,
    getRememberedUser,
    setRememberedUser,
    categoryLabel,
    formatCaseId,
    pct,
    iconSvg,
    ItemCard,
    StackedScoreBar,
    PipelineStepper,
    EmptyState,
    setBusy,
    setFieldError,
    clearFormErrors,
    Toast,
    Modal
  } = global.UI;
  const {
    toLocalDatetimeInputValue,
    loadLocationsCached,
    refreshUnreadBadge,
    setViewHtml,
    renderSignInGate,
    identityLock
  } = global.AppShared;

  /* ========================================================================
     2. Report Lost & Report Found Views
     ======================================================================== */
  async function renderReport(type) {
    const isFound = type === "found";
    if (
      renderSignInGate(
        isFound ? "Found Evidence Intake" : "Missing Property Report",
        `Sign in to report a ${isFound ? "found" : "lost"} item`,
        "Reports are tied to your verified Google account so match alerts reach you and nobody can file or claim in your name."
      )
    ) {
      return null;
    }
    const remembered = getRememberedUser();

    setViewHtml(`
      <section class="page-section">
        <div class="container">
          <div class="page-header">
            <div>
              <span class="eyebrow">${isFound ? "Found Evidence Intake" : "Missing Property Report"}</span>
              <h1 class="page-title">${isFound ? "Report a found item" : "Report a lost item"}</h1>
              <p class="page-lead">
                ${
                  isFound
                    ? "Upload a photo and mention any stickers, engravings, or unique marks. IntakeAgent will automatically blur the public photo and lock secret details for owner verification."
                    : "Share where and when you last saw your item. Our agents will scan campus found reports right away and notify you of strong matches."
                }
              </p>
            </div>
            <a href="#/browse" class="btn btn-outline btn-sm">Browse case files</a>
          </div>

          <div id="report-workspace">
            <form id="report-form" class="card card-pad" novalidate>
              <div class="report-type-tag">
                <span class="stamp stamp-${isFound ? "found" : "lost"}" style="margin-left:0">${isFound ? "Found" : "Lost"}</span>
                <span class="form-hint">Fields marked * are required</span>
              </div>
              <div class="form-grid">
                <div class="form-field full">
                  <label class="form-label" for="item-title">Item Title *</label>
                  <input id="item-title" name="title" class="input" type="text" required maxlength="200"
                    placeholder="${isFound ? "e.g., Blue Insulated Water Bottle" : "e.g., Blue Milton Steel Water Bottle"}" />
                </div>

                <div class="form-field full">
                  <label class="form-label" for="item-desc">Description &amp; Identifying Clues *</label>
                  <textarea id="item-desc" name="description" class="textarea" required
                    placeholder="${
                      isFound
                        ? "Describe brand, color, condition, and any stickers/initials/scratches (kept private for verification)..."
                        : "Describe color, brand, unique marks, stickers, or contents inside..."
                    }"></textarea>
                  <span class="form-hint">${
                    isFound
                      ? "Unique markings you describe are used by VerifierAgent to quiz claimants and are never shown publicly."
                      : "Rich descriptions improve text and semantic matching scores."
                  }</span>
                </div>

                <div class="form-field">
                  <label class="form-label" for="item-location">Campus Location *</label>
                  <select id="item-location" name="location_name" class="select" required>
                    <option value="">Loading campus spots...</option>
                  </select>
                </div>

                <div class="form-field">
                  <label class="form-label" for="item-occurred">When was it ${isFound ? "found" : "lost"}? *</label>
                  <input id="item-occurred" name="occurred_at" class="input" type="datetime-local" required />
                </div>

                <div class="form-field">
                  <label class="form-label" for="reporter-name">Your Name *</label>
                  <input id="reporter-name" name="reporter_name" class="input" type="text" required maxlength="120"
                    value="${escapeHtml(remembered.name)}" placeholder="e.g., Diya Nair" ${identityLock(remembered)} />
                </div>

                <div class="form-field">
                  <label class="form-label" for="reporter-contact">Campus Email or Phone *</label>
                  <input id="reporter-contact" name="reporter_contact" class="input" type="text" required maxlength="120"
                    value="${escapeHtml(remembered.contact)}" placeholder="e.g., diya@svyasa.edu.in" ${identityLock(remembered)} />
                  <span class="form-hint">${remembered.google ? "From your Google account. " : ""}Used for notifications; never shown publicly.</span>
                </div>

                <div class="form-field full">
                  <label class="form-label" for="item-image">Photo *${isFound ? " (blurred publicly)" : ""}</label>
                  <input id="item-image" name="image" class="sr-only" type="file" accept="image/jpeg,image/png,image/webp" tabindex="-1" required aria-required="true" />
                  <input id="item-camera-input" class="sr-only" type="file" accept="image/*" capture="environment" tabindex="-1" aria-hidden="true" />
                  <div id="dropzone" class="dropzone">
                    <span class="dropzone-icon" aria-hidden="true">${iconSvg("upload")}</span>
                    <strong>Drag &amp; drop a photo here</strong>
                    <div class="photo-actions">
                      <button type="button" id="dropzone-camera-btn" class="btn btn-amber btn-sm">Take photo</button>
                      <button type="button" id="dropzone-browse-btn" class="btn btn-outline btn-sm">Choose photo</button>
                    </div>
                    <span class="form-hint">A photo is required. JPEG, PNG or WEBP up to 8 MB.</span>
                  </div>
                  <div id="image-preview-wrap" class="preview-box" hidden>
                    <img id="image-preview-img" src="" alt="Selected item preview" />
                    <button type="button" id="image-clear-btn" class="btn btn-outline btn-sm" aria-label="Remove selected photo">Remove</button>
                  </div>
                </div>
              </div>

              <div class="form-actions">
                <span class="form-hint">Submitting runs IntakeAgent &rarr; MatcherAgent &rarr; NotifierAgent.</span>
                <button type="submit" id="report-submit-btn" class="btn btn-amber btn-lg">
                  Submit ${isFound ? "Found" : "Lost"} Report
                </button>
              </div>
            </form>
          </div>
        </div>
      </section>
    `);

    const occurredInput = document.getElementById("item-occurred");
    occurredInput.value = toLocalDatetimeInputValue();

    // Load 12 campus spots
    const locSelect = document.getElementById("item-location");
    try {
      const locs = await loadLocationsCached();
      locSelect.innerHTML =
        `<option value="">Select campus location...</option>` +
        locs.map((l) => `<option value="${escapeHtml(l.name)}">${escapeHtml(l.name)}</option>`).join("");
    } catch (err) {
      Toast.show(`Could not load campus locations: ${err.message}`, "error");
    }

    // Drag & drop photo preview
    const fileInput = document.getElementById("item-image");
    const dropzone = document.getElementById("dropzone");
    const browsePhotoBtn = document.getElementById("dropzone-browse-btn");
    const previewWrap = document.getElementById("image-preview-wrap");
    const previewImg = document.getElementById("image-preview-img");
    const clearBtn = document.getElementById("image-clear-btn");
    let selectedFile = null;

    async function handleFile(rawFile) {
      if (!rawFile) return;
      if (!["image/jpeg", "image/png", "image/webp"].includes(rawFile.type)) {
        setFieldError(fileInput, "Please upload a JPEG, PNG, or WEBP image.");
        Toast.show("Please upload a JPEG, PNG, or WEBP image.", "error");
        return;
      }
      const file = await downscaleImage(rawFile);
      if (file.size > 8 * 1024 * 1024) {
        setFieldError(fileInput, "Image exceeds the 8 MB limit.");
        Toast.show("Image exceeds the 8 MB limit.", "error");
        return;
      }
      setFieldError(fileInput, "");
      selectedFile = file;
      const reader = new FileReader();
      reader.onload = () => {
        previewImg.src = String(reader.result || "");
        previewWrap.hidden = false;
      };
      reader.readAsDataURL(file);
    }

    browsePhotoBtn.addEventListener("click", () => fileInput.click());
    fileInput.addEventListener("change", () => handleFile(fileInput.files[0]));

    // Camera: live viewfinder via getUserMedia, falling back to the OS camera picker.
    const cameraInput = document.getElementById("item-camera-input");
    cameraInput.addEventListener("change", () => handleFile(cameraInput.files[0]));
    document.getElementById("dropzone-camera-btn").addEventListener("click", () => {
      openCameraCapture(handleFile, () => cameraInput.click());
    });
    dropzone.addEventListener("dragover", (e) => {
      e.preventDefault();
      dropzone.classList.add("is-dragover");
    });
    dropzone.addEventListener("dragleave", () => dropzone.classList.remove("is-dragover"));
    dropzone.addEventListener("drop", (e) => {
      e.preventDefault();
      dropzone.classList.remove("is-dragover");
      const file = e.dataTransfer?.files?.[0];
      if (file) handleFile(file);
    });
    clearBtn.addEventListener("click", () => {
      selectedFile = null;
      fileInput.value = "";
      previewImg.src = "";
      previewWrap.hidden = true;
    });

    const form = document.getElementById("report-form");
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      clearFormErrors(form);
      const titleEl = document.getElementById("item-title");
      const descEl = document.getElementById("item-desc");
      const nameEl = document.getElementById("reporter-name");
      const contactEl = document.getElementById("reporter-contact");

      const title = titleEl.value.trim();
      const description = descEl.value.trim();
      const locationName = locSelect.value.trim();
      const occurredRaw = occurredInput.value;
      const reporterName = nameEl.value.trim();
      const reporterContact = contactEl.value.trim();

      let firstInvalid = null;
      if (!title) { setFieldError(titleEl, "Please enter an item title."); firstInvalid = firstInvalid || titleEl; }
      if (!description) { setFieldError(descEl, "Please describe the item and clues."); firstInvalid = firstInvalid || descEl; }
      if (!locationName) { setFieldError(locSelect, "Please choose a campus location."); firstInvalid = firstInvalid || locSelect; }
      if (!occurredRaw) { setFieldError(occurredInput, "Please select the date and time."); firstInvalid = firstInvalid || occurredInput; }
      if (!reporterName) { setFieldError(nameEl, "Please enter your name."); firstInvalid = firstInvalid || nameEl; }
      if (!reporterContact) { setFieldError(contactEl, "Please enter your email or phone."); firstInvalid = firstInvalid || contactEl; }
      if (!selectedFile) { setFieldError(fileInput, "Please add a photo of the item."); firstInvalid = firstInvalid || browsePhotoBtn; }

      if (firstInvalid) {
        firstInvalid.focus();
        Toast.show("Please complete the highlighted required fields.", "error");
        return;
      }

      setRememberedUser(reporterName, reporterContact);
      refreshUnreadBadge();

      const fd = new FormData();
      fd.append("type", type);
      fd.append("title", title);
      fd.append("description", description);
      fd.append("location_name", locationName);
      fd.append("occurred_at", new Date(occurredRaw).toISOString());
      fd.append("reporter_name", reporterName);
      fd.append("reporter_contact", reporterContact);
      fd.append("image", selectedFile);

      const workspace = document.getElementById("report-workspace");
      const steps = [
        { agent: "IntakeAgent", title: "IntakeAgent", state: "active", stateLabel: "Running", summary: "Analyzing image & extracting attributes...", durationMs: null },
        { agent: "MatcherAgent", title: "MatcherAgent", state: "pending", stateLabel: "Queued", summary: "Waiting for embeddings...", durationMs: null },
        { agent: "NotifierAgent", title: "NotifierAgent", state: "pending", stateLabel: "Queued", summary: "Standing by for high-confidence matches...", durationMs: null }
      ];
      workspace.innerHTML = `
        <div class="card card-pad" id="pipeline-card" aria-busy="true">
          <span class="eyebrow"><span class="live-dot" aria-hidden="true"></span> Autonomous pipeline active</span>
          <h2 id="pipeline-heading" style="margin:var(--s-2) 0 var(--s-1)">Processing your ${escapeHtml(type)} report...</h2>
          <p class="form-hint" style="margin:0">Tracking live events emitted by backend agents.</p>
          <div id="pipeline-mount">${PipelineStepper(steps)}</div>
          <div id="pipeline-results"></div>
        </div>
      `;

      try {
        const result = await API.createItem(fd);
        const item = result.item;
        const matches = result.matches || [];
        const itemEvents = await API.getEvents({ item_id: item.id, limit: 20 });

        const byAgent = (name) => itemEvents.find((ev) => ev.agent === name);
        const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

        const intakeEv = byAgent("IntakeAgent");
        steps[0].state = "done";
        steps[0].stateLabel = "Done";
        steps[0].durationMs = intakeEv?.duration_ms ?? null;
        steps[0].summary = `Categorized as ${categoryLabel(item.category)}${isFound ? " with blurred public preview" : ""}.`;
        steps[1].state = "active";
        steps[1].stateLabel = "Running";
        document.getElementById("pipeline-mount").innerHTML = PipelineStepper(steps);
        await sleep(360);

        const matchEv = byAgent("MatcherAgent");
        steps[1].state = "done";
        steps[1].stateLabel = "Done";
        steps[1].durationMs = matchEv?.duration_ms ?? null;
        steps[1].summary = `Found ${matches.length} candidate match${matches.length === 1 ? "" : "es"}.`;
        steps[2].state = "active";
        steps[2].stateLabel = "Running";
        document.getElementById("pipeline-mount").innerHTML = PipelineStepper(steps);
        await sleep(320);

        const notifEv = byAgent("NotifierAgent");
        steps[2].state = "done";
        steps[2].stateLabel = "Done";
        steps[2].durationMs = notifEv?.duration_ms ?? null;
        steps[2].summary = matches.some((m) => pct(m.total_score) >= 65)
          ? "Alerted both parties via campus inbox."
          : "No alerts needed yet (watching incoming reports).";
        document.getElementById("pipeline-mount").innerHTML = PipelineStepper(steps);
        const pipelineHeading = document.getElementById("pipeline-heading");
        if (pipelineHeading) {
          pipelineHeading.textContent = "Intake & Matching Complete";
        }
        setBusy(document.getElementById("pipeline-card"), false);

        refreshUnreadBadge();
        Toast.show(`Case ${formatCaseId(item.id)} logged!`, "success");

        const resultsMount = document.getElementById("pipeline-results");
        resultsMount.innerHTML = `
          <div class="divider-top">
            <div class="section-head">
              <h3 class="section-title">Case logged: <span class="mono">${formatCaseId(item.id)}</span></h3>
              <div class="btn-row">
                <a href="#/items/${item.id}" class="btn btn-navy btn-sm">Open case file</a>
                <a href="#/activity?item_id=${item.id}" class="btn btn-outline btn-sm">Inspect agent events</a>
              </div>
            </div>
            <div class="two-col">
              <div>${ItemCard(item)}</div>
              <div class="stack-sm">
                <h3 class="section-title" style="margin:0">Detected matches (${matches.length})</h3>
                ${
                  matches.length
                    ? matches.map((m) => StackedScoreBar(m, item.id)).join("")
                    : EmptyState({
                        title: "No matches above 50% yet",
                        body: "Your case is active. As soon as a matching item is reported, MatcherAgent will score and link it automatically.",
                        headingTag: "h3"
                      })
                }
              </div>
            </div>
          </div>
        `;
      } catch (err) {
        setBusy(document.getElementById("pipeline-card"), false);
        Toast.show(err.message, "error");
        workspace.innerHTML = EmptyState({
          title: "Report submission failed",
          body: err.message,
          actionHref: `#/report/${type}`,
          actionLabel: "Try again",
          headingTag: "h2"
        });
      }
    });
  }


  /**
   * Shrink large photos in the browser (max 1600px, JPEG q0.85) before upload. The server
   * resizes to 1024px anyway, so this only saves bandwidth and keeps uploads under proxy
   * body limits. Returns the original file if it is already small or decoding fails.
   */
  async function downscaleImage(file, maxDim = 1600) {
    if (file.size < 1.5 * 1024 * 1024 || typeof createImageBitmap !== "function") return file;
    try {
      const bitmap = await createImageBitmap(file);
      const scale = Math.min(1, maxDim / Math.max(bitmap.width, bitmap.height));
      const canvas = document.createElement("canvas");
      canvas.width = Math.round(bitmap.width * scale);
      canvas.height = Math.round(bitmap.height * scale);
      canvas.getContext("2d").drawImage(bitmap, 0, 0, canvas.width, canvas.height);
      bitmap.close();
      const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.85));
      return blob ? new File([blob], file.name.replace(/\.\w+$/, "") + ".jpg", { type: "image/jpeg" }) : file;
    } catch (_err) {
      return file;
    }
  }

  /**
   * Open a live camera viewfinder in a modal and hand the captured JPEG to `onPhoto`.
   * Calls `fallback` (the OS camera/file picker) when the camera API is unavailable or denied.
   */
  async function openCameraCapture(onPhoto, fallback) {
    if (!navigator.mediaDevices || typeof navigator.mediaDevices.getUserMedia !== "function") {
      fallback();
      return;
    }
    let stream;
    try {
      stream = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 }, height: { ideal: 960 } },
        audio: false
      });
    } catch (_err) {
      Toast.show("Camera unavailable or permission denied. Opening the photo picker instead.", "error");
      fallback();
      return;
    }
    const stopStream = () => stream.getTracks().forEach((track) => track.stop());
    Modal.open({
      title: "Take a photo",
      bodyHtml: `
        <div class="camera-box">
          <video id="camera-video" class="camera-video" autoplay playsinline muted aria-label="Live camera preview"></video>
          <p class="form-hint">Center the item in good light. Unique marks help matching.</p>
          <div class="photo-actions">
            <button type="button" id="camera-shoot-btn" class="btn btn-amber">Capture</button>
          </div>
        </div>`,
      onClose: stopStream,
      onMount: ({ close, body }) => {
        const video = body.querySelector("#camera-video");
        video.srcObject = stream;
        body.querySelector("#camera-shoot-btn").addEventListener("click", () => {
          const canvas = document.createElement("canvas");
          canvas.width = video.videoWidth || 1280;
          canvas.height = video.videoHeight || 960;
          canvas.getContext("2d").drawImage(video, 0, 0, canvas.width, canvas.height);
          canvas.toBlob(
            (blob) => {
              if (blob) onPhoto(new File([blob], `camera-${Date.now()}.jpg`, { type: "image/jpeg" }));
              close();
            },
            "image/jpeg",
            0.9
          );
        });
      }
    });
  }

  global.Views = global.Views || {};
  global.Views.renderReport = renderReport;
})(window);
