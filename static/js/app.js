/**
 * Backtrack — Hash Router & 8 Interactive Views
 */
(function (global) {
  "use strict";

  const { API, UI } = global;
  const {
    CATEGORIES,
    escapeHtml,
    getRememberedUser,
    setRememberedUser,
    categoryLabel,
    statusLabel,
    formatCaseId,
    formatDateTime,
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
  } = UI;

  let activeCleanup = null;
  let cachedLocations = null;
  let locationsPromise = null;
  let jsqrPromise = null;

  function toLocalDatetimeInputValue(date = new Date()) {
    const pad = (n) => String(n).padStart(2, "0");
    return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
  }

  async function loadLocationsCached() {
    if (cachedLocations) return cachedLocations;
    if (!locationsPromise) {
      locationsPromise = API.getLocations()
        .then((locs) => {
          cachedLocations = locs;
          return locs;
        })
        .catch((err) => {
          locationsPromise = null;
          throw err;
        });
    }
    return locationsPromise;
  }

  async function refreshUnreadBadge(prefetchedList = null) {
    const badge = document.getElementById("nav-unread-badge");
    if (!badge) return;
    const { contact } = getRememberedUser();
    if (!contact) {
      badge.hidden = true;
      return;
    }
    try {
      const list = Array.isArray(prefetchedList)
        ? prefetchedList
        : await API.getNotifications(contact);
      const unread = list.filter((n) => !n.read).length;
      if (unread > 0) {
        badge.textContent = unread > 99 ? "99+" : String(unread);
        badge.hidden = false;
      } else {
        badge.hidden = true;
      }
    } catch (_err) {
      badge.hidden = true;
    }
  }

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

  function setViewHtml(html) {
    const appEl = document.getElementById("app");
    appEl.innerHTML = html;
  }

  /**
   * When Google sign-in is required and the user is signed out, replace the view with a
   * sign-in prompt and return true; the view re-renders automatically after sign-in.
   */
  function renderSignInGate(eyebrow, title, body) {
    const Auth = global.Auth;
    if (!Auth || !Auth.isRequired() || Auth.user()) return false;
    setViewHtml(`
      <section class="page-section">
        <div class="container" style="max-width:640px">
          <div class="card card-pad signin-gate">
            <span class="eyebrow">${escapeHtml(eyebrow)}</span>
            <h1 class="page-title">${escapeHtml(title)}</h1>
            <p class="page-lead">${escapeHtml(body)}</p>
            <div id="signin-gate-btn" class="signin-gate-btn"></div>
            <p class="form-hint">We only use your verified Google name and email to file reports and send you match alerts. Browsing case files never needs an account.</p>
            <a href="#/browse" class="btn btn-outline btn-sm">Browse case files instead</a>
          </div>
        </div>
      </section>
    `);
    Auth.renderButton(document.getElementById("signin-gate-btn"));
    return true;
  }

  /** Readonly attribute for identity inputs that come from the signed-in Google account. */
  function identityLock(remembered) {
    return remembered.google ? 'readonly aria-readonly="true"' : "";
  }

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

  /* ========================================================================
     3. Browse Case Files View
     ======================================================================== */
  async function renderBrowse() {
    setViewHtml(`
      <section class="page-section">
        <div class="container">
          <div class="page-header">
            <div>
              <span class="eyebrow">Public Case Archive</span>
              <h1 class="page-title">Browse lost &amp; found cases</h1>
              <p class="page-lead">Found item photos remain blurred with private details locked until ownership is verified.</p>
            </div>
            <div class="header-actions">
              <a href="#/report/lost" class="btn btn-amber btn-sm">+ Lost report</a>
              <a href="#/report/found" class="btn btn-navy btn-sm">+ Found report</a>
            </div>
          </div>

          <form id="browse-filters" class="card filter-bar" role="search" aria-label="Filter items">
            <div>
              <label class="form-hint" for="filter-q">Search</label>
              <input id="filter-q" class="input" type="search" placeholder="Search title, color, brand..." />
            </div>
            <div>
              <label class="form-hint" for="filter-type">Type</label>
              <select id="filter-type" class="select">
                <option value="">All Types</option>
                <option value="lost">Lost</option>
                <option value="found">Found</option>
              </select>
            </div>
            <div>
              <label class="form-hint" for="filter-category">Category</label>
              <select id="filter-category" class="select">
                <option value="">All Categories</option>
                ${CATEGORIES.map((c) => `<option value="${c.value}">${escapeHtml(c.label)}</option>`).join("")}
              </select>
            </div>
            <div>
              <label class="form-hint" for="filter-location">Location</label>
              <select id="filter-location" class="select">
                <option value="">All Locations</option>
              </select>
            </div>
            <div>
              <label class="form-hint" for="filter-status">Status</label>
              <select id="filter-status" class="select">
                <option value="">All Statuses</option>
                <option value="open">Open</option>
                <option value="matched">Matched</option>
                <option value="claim_pending">Claim Pending</option>
                <option value="returned">Returned</option>
                <option value="flagged">Flagged</option>
              </select>
            </div>
          </form>

          <div id="browse-results">${SkeletonCards(6)}</div>
        </div>
      </section>
    `);

    const qInput = document.getElementById("filter-q");
    const typeSelect = document.getElementById("filter-type");
    const catSelect = document.getElementById("filter-category");
    const locSelect = document.getElementById("filter-location");
    const statusSelect = document.getElementById("filter-status");
    const resultsEl = document.getElementById("browse-results");

    try {
      const locs = await loadLocationsCached();
      locSelect.innerHTML =
        `<option value="">All Locations</option>` +
        locs.map((l) => `<option value="${escapeHtml(l.name)}">${escapeHtml(l.name)}</option>`).join("");
    } catch (_err) {
      // ignore location failure here
    }

    let debounceTimer = null;

    async function loadItems() {
      setBusy(resultsEl, true);
      resultsEl.innerHTML = SkeletonCards(6);
      try {
        const items = await API.listItems({
          q: qInput.value,
          type: typeSelect.value,
          category: catSelect.value,
          location: locSelect.value,
          status: statusSelect.value
        });
        if (!items.length) {
          resultsEl.innerHTML = EmptyState({
            title: "No matching case files",
            body: "Try clearing one of your filters or search terms to view all active campus reports.",
            actionId: "reset-browse-filters",
            actionLabel: "Reset all filters",
            headingTag: "h2"
          });
          document.getElementById("reset-browse-filters")?.addEventListener("click", () => {
            qInput.value = "";
            typeSelect.value = "";
            catSelect.value = "";
            locSelect.value = "";
            statusSelect.value = "";
            loadItems();
          });
          return;
        }
        resultsEl.innerHTML = `<div class="cards-grid">${items.map(ItemCard).join("")}</div>`;
      } catch (err) {
        Toast.show(err.message, "error");
        resultsEl.innerHTML = EmptyState({ title: "Could not load case files", body: err.message, headingTag: "h2" });
      } finally {
        setBusy(resultsEl, false);
      }
    }

    [typeSelect, catSelect, locSelect, statusSelect].forEach((sel) => sel.addEventListener("change", loadItems));
    qInput.addEventListener("input", () => {
      clearTimeout(debounceTimer);
      debounceTimer = setTimeout(loadItems, 240);
    });
    document.getElementById("browse-filters").addEventListener("submit", (e) => {
      e.preventDefault();
      loadItems();
    });

    loadItems();
    return () => clearTimeout(debounceTimer);
  }

  /* ========================================================================
     4. Item Detail View
     ======================================================================== */
  async function renderItemDetail(itemId) {
    setViewHtml(`
      <section class="page-section">
        <div class="container" id="detail-root">${SkeletonCards(2)}</div>
      </section>
    `);

    const root = document.getElementById("detail-root");
    setBusy(root, true);
    try {
      const [item, matches, events] = await Promise.all([
        API.getItem(itemId),
        API.getItemMatches(itemId),
        API.getEvents({ item_id: itemId, limit: 20 })
      ]);

      const isFound = item.type === "found";
      const imgSrc = toPublicImageSrc(item.public_image_url);
      const attrsEntries = Object.entries(item.public_attrs || {});
      const canClaim = isFound && item.status !== "returned";
      const hasCoords = Number.isFinite(Number(item.lat)) && Number.isFinite(Number(item.lng));
      const mapLat = Number(item.lat).toFixed(6);
      const mapLng = Number(item.lng).toFixed(6);

      root.innerHTML = `
        <div class="page-header">
          <div>
            <span class="eyebrow">${formatCaseId(item.id)} &middot; ${isFound ? "Found Evidence" : "Lost Report"}</span>
            <h1 class="page-title">${escapeHtml(item.title)}</h1>
            <p class="page-lead">Reported by ${escapeHtml(item.reporter_name)} &middot; ${escapeHtml(item.location_name)} &middot; ${escapeHtml(formatDateTime(item.occurred_at))}</p>
          </div>
          <div class="header-actions">
            <a href="#/browse" class="btn btn-outline btn-sm">&larr; Back to cases</a>
            ${canClaim ? `<a href="#/claim/${item.id}" class="btn btn-amber btn-sm">This is mine — claim it</a>` : ""}
          </div>
        </div>

        <div class="detail-grid">
          <div class="case-card evidence-card">
            <div class="case-card-strip">
              <span class="tag-hole" aria-hidden="true"></span>
              <span class="case-id">${formatCaseId(item.id)}</span>
              <span class="stamp stamp-${isFound ? "found" : "lost"}">${isFound ? "Found" : "Lost"}</span>
            </div>
            <div class="case-media ${isFound && imgSrc ? "is-blurred" : ""}">
              ${
                imgSrc
                  ? `<img src="${escapeHtml(imgSrc)}" alt="${isFound ? `Blurred preview of found item: ${escapeHtml(item.title)}` : escapeHtml(item.title)}" />`
                  : `<div class="case-media-empty">${iconSvg("camera")}<span>No photo uploaded</span></div>`
              }
              ${
                isFound && imgSrc
                  ? `<div class="lock-overlay"><span class="lock-badge">${iconSvg("lock")} Verify to view unblurred photo</span></div>`
                  : ""
              }
            </div>
            <div class="card-pad stack">
              <div class="badge-group">
                <span class="badge badge-${escapeHtml(item.type)}">${isFound ? "Found" : "Lost"}</span>
                <span class="badge badge-status-${escapeHtml(item.status)}">${escapeHtml(statusLabel(item.status))}</span>
                <span class="badge badge-category">${escapeHtml(categoryLabel(item.category))}</span>
              </div>

              <div class="evidence-section">
                <h2>Case summary</h2>
                <p class="evidence-desc">${escapeHtml(item.description)}</p>
              </div>

              ${
                item.visual_caption
                  ? `<div class="evidence-section">
                      <h3>AI visual observation</h3>
                      <p style="font-size:0.9rem">${escapeHtml(item.visual_caption)}</p>
                    </div>`
                  : ""
              }

              <div class="evidence-section">
                <h3>Public attributes</h3>
                ${
                  attrsEntries.length
                    ? `<div class="attr-chips">${attrsEntries
                        .map(
                          ([k, v]) =>
                            `<span class="attr-chip"><span class="attr-key">${escapeHtml(k.replace(/_/g, " "))}:</span> <span class="attr-val">${escapeHtml(String(v))}</span></span>`
                        )
                        .join("")}</div>`
                    : `<p class="form-hint" style="margin:0">No structured public attributes extracted.</p>`
                }
              </div>

              ${
                hasCoords
                  ? `<div class="evidence-section">
                      <h3>Campus location &middot; ${escapeHtml(item.location_name)}</h3>
                      <iframe
                        class="map-embed"
                        src="https://www.google.com/maps?q=${mapLat},${mapLng}&output=embed"
                        title="Google Map showing ${escapeHtml(item.location_name)} (${mapLat}, ${mapLng})"
                        loading="lazy"
                        referrerpolicy="no-referrer-when-downgrade"
                      ></iframe>
                    </div>`
                  : ""
              }

              ${
                canClaim
                  ? `<div class="claim-callout">
                      <a href="#/claim/${item.id}" class="btn btn-amber btn-lg btn-block">This is mine — claim it</a>
                      <p>Answer 3 quick ownership questions to unlock the photo &amp; Security Desk QR pass.</p>
                    </div>`
                  : ""
              }
            </div>
          </div>

          <div class="detail-side">
            <section>
              <h2 class="section-title">AI match analysis (${matches.length})</h2>
              <div class="stack-sm">
                ${
                  matches.length
                    ? matches.map((m) => StackedScoreBar(m, item.id)).join("")
                    : EmptyState({
                        title: "No matches linked yet",
                        body: "MatcherAgent filters candidates by matching category and a 2-hour temporal grace window before scoring items above 50%.",
                        headingTag: "h3"
                      })
                }
              </div>
            </section>

            <section>
              <div class="section-head">
                <h2 class="section-title">Case agent trail (${events.length})</h2>
                <a href="#/activity?item_id=${item.id}" class="btn btn-outline btn-sm">Filter in activity</a>
              </div>
              ${
                events.length
                  ? `<div class="timeline-list">${events.map((ev) => AgentEventRow(ev, false)).join("")}</div>`
                  : `<p class="form-hint">No agent events logged for this item yet.</p>`
              }
            </section>
          </div>
        </div>
      `;
    } catch (err) {
      Toast.show(err.message, "error");
      root.innerHTML = EmptyState({
        title: "Case file unavailable",
        body: err.message,
        actionHref: "#/browse",
        actionLabel: "Back to Browse",
        headingTag: "h2"
      });
    } finally {
      setBusy(root, false);
    }
  }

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

  /* ========================================================================
     Router & Bootstrap
     ======================================================================== */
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
      cleanup = await renderHome();
    } else if (path === "/report/lost") {
      cleanup = await renderReport("lost");
    } else if (path === "/report/found") {
      cleanup = await renderReport("found");
    } else if (path === "/browse") {
      cleanup = await renderBrowse();
    } else if (/^\/items\/\d+$/.test(path)) {
      cleanup = await renderItemDetail(path.split("/")[2]);
    } else if (/^\/claim\/\d+$/.test(path)) {
      cleanup = await renderClaim(path.split("/")[2]);
    } else if (path === "/notifications") {
      cleanup = await renderNotifications();
    } else if (path === "/desk") {
      cleanup = await renderSecurityDesk();
    } else if (path === "/activity") {
      cleanup = await renderActivity(query);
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
