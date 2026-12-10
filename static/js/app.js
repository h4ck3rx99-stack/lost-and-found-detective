/**
 * Lost & Found Detective — Hash Router & 8 Interactive Views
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
    const links = document.querySelectorAll(".primary-nav .nav-link");
    links.forEach((link) => {
      const route = link.getAttribute("data-route");
      const match =
        route === "/"
          ? path === "/"
          : path === route || path.startsWith(route + "/");
      link.classList.toggle("active", match);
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

  /* ========================================================================
     1. Home / Dashboard View
     ======================================================================== */
  async function renderHome() {
    setViewHtml(`
      <section class="hero">
        <div class="container hero-grid">
          <div>
            <span class="eyebrow eyebrow-dark">S-VYASA / NIAT Campus AI Bureau</span>
            <h1 class="hero-title">Lost something on campus? Our AI detectives are on it.</h1>
            <p class="hero-desc">
              Submit a lost or found report in seconds. Autonomous agents inspect photos, match spatio-temporal clues across 12 campus spots, verify ownership privately, and issue a secure QR handoff pass.
            </p>
            <div class="hero-ctas">
              <a href="#/report/lost" class="btn btn-amber btn-lg">I lost something</a>
              <a href="#/report/found" class="btn btn-hero-outline btn-lg">I found something</a>
            </div>
          </div>
          <aside class="hero-dossier" aria-label="How the AI agent workflow works">
            <div class="dossier-head">
              <span>AUTONOMOUS RECOVERY PROTOCOL</span>
              <span>LIVE PIPELINE</span>
            </div>
            <ol class="dossier-steps">
              <li><span class="step-num">01</span><span><strong>IntakeAgent</strong> extracts safe public clues &amp; hides sensitive details on found items behind a blur lock.</span></li>
              <li><span class="step-num">02</span><span><strong>MatcherAgent</strong> scores visual, text, campus proximity &amp; time window matches automatically.</span></li>
              <li><span class="step-num">03</span><span><strong>VerifierAgent</strong> asks 3 ownership questions before revealing the raw photo &amp; Security Desk QR pass.</span></li>
            </ol>
          </aside>
        </div>
      </section>

      <div class="container">
        <section id="home-stats" class="stats-grid" aria-label="Platform statistics">
          ${Array.from({ length: 6 })
            .map(
              () => `<div class="stat-card"><div class="skeleton" style="height:12px;width:65%"></div><div class="skeleton" style="height:26px;width:45%;margin-top:0.5rem"></div></div>`
            )
            .join("")}
        </section>

        <section class="page-section" style="padding-top:0.5rem">
          <div class="page-header" style="margin-bottom:1rem">
            <div>
              <span class="eyebrow"><span class="live-dot" aria-hidden="true"></span> Live Telemetry (3s poll)</span>
              <h2 class="page-title" style="font-size:1.45rem">Agents at work</h2>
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
        statsEl.innerHTML = `
          <div class="stat-card"><div class="stat-label">Lost Open</div><div class="stat-value">${s.lost_open}</div></div>
          <div class="stat-card"><div class="stat-label">Found Open</div><div class="stat-value">${s.found_open}</div></div>
          <div class="stat-card"><div class="stat-label">AI Matches</div><div class="stat-value accent">${s.matches}</div></div>
          <div class="stat-card"><div class="stat-label">Returned</div><div class="stat-value">${s.returned}</div></div>
          <div class="stat-card"><div class="stat-label">Avg Match Score</div><div class="stat-value accent">${pct(s.avg_match_score)}%</div></div>
          <div class="stat-card"><div class="stat-label">Recovery Rate</div><div class="stat-value">${pct(s.recovery_rate)}%</div></div>
        `;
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
    const remembered = getRememberedUser();

    setViewHtml(`
      <section class="page-section">
        <div class="container">
          <div class="page-header">
            <div>
              <span class="eyebrow">${isFound ? "Found Evidence Intake" : "Missing Property Report"}</span>
              <h1 class="page-title">${isFound ? "Report a Found Item" : "Report a Lost Item"}</h1>
              <p class="page-lead">
                ${
                  isFound
                    ? "Upload a photo and mention any stickers, engravings, or unique marks. IntakeAgent will automatically blur the public photo and lock secret details for owner verification."
                    : "Share where and when you last saw your item. Our AI detectives will immediately scan campus found logs and notify you on strong matches."
                }
              </p>
            </div>
            <a href="#/browse" class="btn btn-outline btn-sm">Browse Case Files</a>
          </div>

          <div id="report-workspace">
            <form id="report-form" class="card card-pad" novalidate>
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
                    value="${escapeHtml(remembered.name)}" placeholder="e.g., Diya Nair" />
                </div>

                <div class="form-field">
                  <label class="form-label" for="reporter-contact">Campus Email or Phone *</label>
                  <input id="reporter-contact" name="reporter_contact" class="input" type="text" required maxlength="120"
                    value="${escapeHtml(remembered.contact)}" placeholder="e.g., diya@svyasa.edu.in" />
                  <span class="form-hint">Remembered locally for notifications and quick claims. Never shown publicly.</span>
                </div>

                <div class="form-field full">
                  <label class="form-label" for="item-image">Photo (${isFound ? "Recommended — blurred publicly" : "Optional"})</label>
                  <input id="item-image" name="image" class="sr-only" type="file" accept="image/jpeg,image/png,image/webp" tabindex="-1" />
                  <div id="dropzone" class="dropzone">
                    <strong style="display:block;color:var(--navy-900);margin-bottom:0.35rem">Drag &amp; drop an image here</strong>
                    <button type="button" id="dropzone-browse-btn" class="btn btn-outline btn-sm">Choose photo</button>
                    <span class="form-hint" style="display:block;margin-top:0.35rem">JPEG, PNG, or WEBP up to 8 MB</span>
                  </div>
                  <div id="image-preview-wrap" class="preview-box" hidden>
                    <img id="image-preview-img" src="" alt="Selected item preview" />
                    <button type="button" id="image-clear-btn" class="btn btn-outline btn-sm" aria-label="Remove selected photo" style="position:absolute;top:0.5rem;right:0.5rem;background:rgba(255,255,255,0.94)">Remove</button>
                  </div>
                </div>
              </div>

              <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:1rem;margin-top:1.35rem;padding-top:1rem;border-top:1px solid var(--border)">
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

    function handleFile(file) {
      if (!file) return;
      if (!["image/jpeg", "image/png", "image/webp"].includes(file.type)) {
        setFieldError(fileInput, "Please upload a JPEG, PNG, or WEBP image.");
        Toast.show("Please upload a JPEG, PNG, or WEBP image.", "error");
        return;
      }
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
      if (selectedFile) fd.append("image", selectedFile);

      const workspace = document.getElementById("report-workspace");
      const steps = [
        { agent: "IntakeAgent", title: "IntakeAgent", state: "active", stateLabel: "Running", summary: "Analyzing image & extracting attributes...", durationMs: null },
        { agent: "MatcherAgent", title: "MatcherAgent", state: "pending", stateLabel: "Queued", summary: "Waiting for embeddings...", durationMs: null },
        { agent: "NotifierAgent", title: "NotifierAgent", state: "pending", stateLabel: "Queued", summary: "Standing by for high-confidence matches...", durationMs: null }
      ];
      workspace.innerHTML = `
        <div class="card card-pad" id="pipeline-card" aria-busy="true">
          <span class="eyebrow">Autonomous Pipeline Active</span>
          <h2 id="pipeline-heading" style="margin:0.4rem 0 0.25rem">Processing your ${escapeHtml(type)} report...</h2>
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
          <div style="margin-top:1.5rem;padding-top:1.25rem;border-top:1px solid var(--border)">
            <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.75rem;margin-bottom:1rem">
              <h3 style="margin:0">Case Logged: ${formatCaseId(item.id)}</h3>
              <div style="display:flex;flex-wrap:wrap;gap:0.5rem">
                <a href="#/items/${item.id}" class="btn btn-navy btn-sm">Open Case File</a>
                <a href="#/activity?item_id=${item.id}" class="btn btn-outline btn-sm">Inspect Agent Events</a>
              </div>
            </div>
            <div class="two-col">
              <div>${ItemCard(item)}</div>
              <div style="display:grid;gap:0.85rem">
                <h3 style="margin:0;font-size:1.05rem">Detected Matches (${matches.length})</h3>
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
              <h1 class="page-title">Browse Lost &amp; Found Cases</h1>
              <p class="page-lead">Found item photos remain blurred with private details locked until ownership is verified.</p>
            </div>
            <div style="display:flex;gap:0.5rem;flex-wrap:wrap">
              <a href="#/report/lost" class="btn btn-amber btn-sm">+ Lost Report</a>
              <a href="#/report/found" class="btn btn-navy btn-sm">+ Found Report</a>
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
          <div style="display:flex;gap:0.6rem;flex-wrap:wrap">
            <a href="#/browse" class="btn btn-outline btn-sm">&larr; Back to Cases</a>
            ${canClaim ? `<a href="#/claim/${item.id}" class="btn btn-amber">This is mine — claim it</a>` : ""}
          </div>
        </div>

        <div class="two-col">
          <div class="card" style="overflow:hidden">
            <div class="case-media ${isFound && imgSrc ? "is-blurred" : ""}" style="aspect-ratio:16/10">
              ${
                imgSrc
                  ? `<img src="${escapeHtml(imgSrc)}" alt="${isFound ? `Blurred preview of found item: ${escapeHtml(item.title)}` : escapeHtml(item.title)}" />`
                  : `<div class="case-media-empty"><span>No photo uploaded</span></div>`
              }
              ${
                isFound
                  ? `<div class="lock-overlay"><span class="lock-badge">${iconSvg("lock")} Verify to view unblurred photo</span></div>`
                  : ""
              }
            </div>
            <div class="card-pad" style="display:grid;gap:1rem">
              <div class="badge-group">
                <span class="badge badge-${escapeHtml(item.type)}">${isFound ? "Found" : "Lost"}</span>
                <span class="badge badge-status-${escapeHtml(item.status)}">${escapeHtml(statusLabel(item.status))}</span>
                <span class="badge badge-category">${escapeHtml(categoryLabel(item.category))}</span>
              </div>

              <div>
                <h2 style="margin:0 0 0.35rem;font-size:1rem">Case Summary</h2>
                <p style="margin:0;color:var(--text-secondary)">${escapeHtml(item.description)}</p>
              </div>

              ${
                item.visual_caption
                  ? `<div>
                      <h3 style="margin:0 0 0.3rem;font-size:0.9rem;color:var(--text-muted)">AI Visual Observation</h3>
                      <p style="margin:0;font-size:0.9rem">${escapeHtml(item.visual_caption)}</p>
                    </div>`
                  : ""
              }

              <div>
                <h3 style="margin:0 0 0.45rem;font-size:0.9rem;color:var(--text-muted)">Public Attributes</h3>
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
                  ? `<div>
                      <h3 style="margin:0 0 0.45rem;font-size:0.9rem;color:var(--text-muted)">Campus Location Map (${escapeHtml(item.location_name)})</h3>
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
                  ? `<div style="padding-top:0.5rem;border-top:1px solid var(--border)">
                      <a href="#/claim/${item.id}" class="btn btn-amber btn-lg" style="width:100%">This is mine — claim it</a>
                      <p class="form-hint" style="margin:0.45rem 0 0;text-align:center">Answer 3 quick ownership questions to unlock the photo &amp; Security Desk QR pass.</p>
                    </div>`
                  : ""
              }
            </div>
          </div>

          <div style="display:grid;gap:1.25rem">
            <section>
              <h2 style="margin:0 0 0.75rem;font-size:1.2rem">AI Match Analysis (${matches.length})</h2>
              <div style="display:grid;gap:0.85rem">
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
              <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:0.75rem">
                <h2 style="margin:0;font-size:1.2rem">Case Agent Trail (${events.length})</h2>
                <a href="#/activity?item_id=${item.id}" class="btn btn-outline btn-sm">Filter in Activity</a>
              </div>
              <div class="timeline-list">
                ${
                  events.length
                    ? events.map((ev) => AgentEventRow(ev, false)).join("")
                    : `<p class="form-hint">No agent events logged for this item yet.</p>`
                }
              </div>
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
            <a href="#/items/${foundItemId}" class="btn btn-outline btn-sm">&larr; Back to Case</a>
          </div>
          <div id="claim-stage">${SkeletonRows(3)}</div>
        </div>
      </section>
    `);

    const stage = document.getElementById("claim-stage");
    setBusy(stage, true);
    let foundItem = null;
    try {
      foundItem = await API.getItem(foundItemId);
    } catch (err) {
      stage.innerHTML = EmptyState({ title: "Found item not found", body: err.message, actionHref: "#/browse", actionLabel: "Browse Cases", headingTag: "h2" });
      setBusy(stage, false);
      return;
    }
    setBusy(stage, false);

    if (foundItem.type !== "found") {
      stage.innerHTML = EmptyState({
        title: "Claims apply to found items only",
        body: "This record is a lost report. Browse found items to file an ownership claim.",
        actionHref: "#/browse",
        actionLabel: "Browse Found Items"
      });
      return;
    }

    if (foundItem.status === "returned") {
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
      <form id="claim-start-form" class="card card-pad" style="display:grid;gap:1rem" novalidate>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:1rem;padding-bottom:0.85rem;border-bottom:1px solid var(--border)">
          <div>
            <strong>Target Found Item:</strong> ${escapeHtml(foundItem.title)}
            <div class="form-hint">${escapeHtml(foundItem.location_name)} &middot; ${escapeHtml(formatDateTime(foundItem.occurred_at))}</div>
          </div>
          <span class="badge badge-status-${escapeHtml(foundItem.status)}">${escapeHtml(statusLabel(foundItem.status))}</span>
        </div>

        <div class="form-grid">
          <div class="form-field">
            <label class="form-label" for="claimant-name">Your Full Name *</label>
            <input id="claimant-name" class="input" type="text" required value="${escapeHtml(remembered.name)}" placeholder="e.g., Diya Nair" />
          </div>
          <div class="form-field">
            <label class="form-label" for="claimant-contact">Your Email or Phone *</label>
            <input id="claimant-contact" class="input" type="text" required value="${escapeHtml(remembered.contact)}" placeholder="e.g., diya@svyasa.edu.in" />
          </div>
          <div class="form-field full">
            <label class="form-label" for="claim-lost-link">Link one of your lost reports (Optional)</label>
            <select id="claim-lost-link" class="select">
              <option value="">None / filing direct claim</option>
            </select>
          </div>
        </div>

        <div style="display:flex;justify-content:flex-end;gap:0.75rem">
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
      const feedbackBanner = lastFeedback
        ? `<div class="card card-pad" role="status" aria-live="polite" style="border-left:4px solid var(--red-700);background:var(--red-100);color:var(--red-700);margin-bottom:1rem">
             <strong>Attempt scored ${pct(lastFeedback.score)}% (needs 70%)</strong>
             <p style="margin:0.3rem 0 0">${escapeHtml(lastFeedback.reasoning)}</p>
             <p style="margin:0.35rem 0 0;font-weight:700">Attempts remaining: ${lastFeedback.attempts_left}</p>
           </div>`
        : "";

      stage.innerHTML = `
        ${feedbackBanner}
        <form id="claim-answers-form" class="card card-pad" style="display:grid;gap:1.1rem" novalidate>
          <div>
            <span class="eyebrow">Claim #${claimId} &middot; VerifierAgent</span>
            <h2 style="margin:0.4rem 0 0.2rem;font-size:1.25rem">Answer these 3 ownership questions</h2>
            <p class="form-hint" style="margin:0">Be specific about hidden stickers, initials, wear, or contents.</p>
          </div>
          ${questions
            .map(
              (q, idx) => `
            <div class="form-field">
              <label class="form-label" for="ans-${idx}">Q${idx + 1}. ${escapeHtml(q)}</label>
              <textarea id="ans-${idx}" class="textarea" style="min-height:76px" required placeholder="Enter your specific answer..."></textarea>
            </div>`
            )
            .join("")}
          <div style="display:flex;justify-content:flex-end">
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

      stage.innerHTML = `
        <div class="handoff-pass">
          <div class="handoff-pass-head">
            <div>
              <span class="eyebrow eyebrow-dark">Ownership Verified (${pct(res.score)}%)</span>
              <h2 style="margin:0.35rem 0 0;font-size:1.3rem">Official Recovery Handoff Pass</h2>
            </div>
            <div class="handoff-code-box">${escapeHtml(res.handoff?.code || "")}</div>
          </div>
          <div class="card-pad" style="display:grid;gap:1.25rem">
            <div style="padding:0.85rem 1rem;border-radius:var(--radius-sm);background:var(--amber-50);border:1px solid var(--amber-500);color:var(--navy-900)">
              <strong>Pickup Instructions:</strong> Show this at the Security Desk, Admin Block
            </div>

            <p style="margin:0;color:var(--text-secondary)"><strong>VerifierAgent:</strong> ${escapeHtml(res.reasoning)}</p>

            <div class="two-col">
              <div>
                <h3 style="margin:0 0 0.5rem;font-size:0.95rem">Unblurred Evidence Photo</h3>
                ${
                  unblurredUrl
                    ? `<img src="${escapeHtml(unblurredUrl)}" alt="Unblurred verified photo of ${escapeHtml(foundItem.title)}" style="border-radius:var(--radius-sm);border:1px solid var(--border);max-height:260px;width:100%;object-fit:cover" />`
                    : `<p class="form-hint">No original photo was uploaded for this item.</p>`
                }
              </div>
              <div style="display:flex;flex-direction:column;align-items:center;justify-content:center;gap:0.65rem;padding:1rem;background:var(--bg-subtle);border-radius:var(--radius)">
                ${
                  qrSrc
                    ? `<img src="${escapeHtml(qrSrc)}" alt="QR code for handoff code ${escapeHtml(res.handoff?.code || "")}" class="qr-frame" />`
                    : `<div class="qr-frame" style="display:grid;place-items:center;font-family:var(--font-mono)">${escapeHtml(res.handoff?.code || "")}</div>`
                }
                <span class="form-hint">Handoff Code: <strong>${escapeHtml(res.handoff?.code || "")}</strong></span>
                <div style="display:flex;gap:0.5rem;flex-wrap:wrap;justify-content:center">
                  ${qrSrc ? `<button type="button" id="enlarge-qr-btn" class="btn btn-outline btn-sm">Enlarge QR</button>` : ""}
                  <a href="#/desk" class="btn btn-navy btn-sm">Open Security Desk Simulator</a>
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
            <div style="display:grid;place-items:center;gap:0.85rem;text-align:center">
              <img src="${escapeHtml(qrSrc)}" alt="Enlarged QR pass" style="width:260px;height:260px;border:1px solid var(--border);border-radius:var(--radius-sm);padding:0.5rem;background:#fff" />
              <div class="handoff-code-box" style="color:var(--navy-900)">${escapeHtml(res.handoff?.code || "")}</div>
              <p class="form-hint" style="margin:0">Show this at the Security Desk, Admin Block</p>
            </div>
          `
        });
      });
      Toast.show("Verification passed! Handoff pass issued.", "success");
    }

    function renderLocked(res) {
      stage.innerHTML = `
        <div class="card card-pad" style="border-left:5px solid var(--red-700)">
          <span class="badge badge-status-flagged">CLAIM LOCKED</span>
          <h2 style="margin:0.65rem 0 0.35rem">Maximum Verification Attempts Reached</h2>
          <p style="color:var(--text-secondary)">${escapeHtml(res.reasoning || "This claim has been locked after 3 unsuccessful attempts.")}</p>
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

          <form id="notif-contact-form" class="card card-pad" style="display:flex;flex-wrap:wrap;gap:0.75rem;align-items:flex-end;margin-bottom:1.25rem">
            <div class="form-field" style="flex:1;min-width:220px">
              <label class="form-label" for="notif-contact-input">Active Campus Contact</label>
              <input id="notif-contact-input" class="input" type="text" value="${escapeHtml(remembered.contact)}" placeholder="e.g., diya@svyasa.edu.in" />
            </div>
            <button type="submit" class="btn btn-navy">Load Inbox</button>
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
        listEl.innerHTML = `
          <div style="display:grid;gap:0.75rem">
            ${items
              .map(
                (n) => `
              <article class="notif-card ${n.read ? "" : "is-unread"}" data-notif-id="${n.id}">
                <div>
                  <div class="badge-group" style="margin-bottom:0.35rem">
                    <span class="badge ${n.read ? "badge-category" : "badge-status-matched"}">${escapeHtml(n.kind.replace(/_/g, " "))}</span>
                    <span class="form-hint">${escapeHtml(formatDateTime(n.created_at))}</span>
                  </div>
                  <h2 style="margin:0 0 0.25rem;font-size:1rem">${escapeHtml(n.title)}</h2>
                  <p style="margin:0;color:var(--text-secondary);font-size:0.9rem">${escapeHtml(n.body)}</p>
                  <div style="margin-top:0.65rem">
                    <a href="#/items/${n.item_id}" class="btn btn-outline btn-sm">Open ${formatCaseId(n.item_id)}</a>
                  </div>
                </div>
                <div>
                  ${
                    n.read
                      ? `<span class="form-hint">Read</span>`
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
              <h1 class="page-title">Security Desk Handoff</h1>
              <p class="page-lead">Verify a claimant's handoff code or scan their QR pass to release the item and mark the case as returned.</p>
            </div>
          </div>

          <div class="card card-pad" style="display:grid;gap:1.15rem">
            <form id="desk-verify-form" style="display:flex;flex-wrap:wrap;gap:0.75rem;align-items:flex-end" novalidate>
              <div class="form-field" style="flex:1;min-width:220px">
                <label class="form-label" for="desk-code-input">Handoff Code</label>
                <input id="desk-code-input" class="input" type="text" required placeholder="e.g., LF-849201" style="font-family:var(--font-mono);text-transform:uppercase" />
              </div>
              <button type="submit" id="desk-submit-btn" class="btn btn-amber btn-lg">Confirm Handoff</button>
              <button type="button" id="desk-scan-btn" class="btn btn-outline btn-lg">Scan QR with Camera</button>
            </form>

            <div id="desk-scanner-wrap" class="scanner-box" hidden>
              <video id="desk-video" playsinline muted></video>
              <canvas id="desk-canvas" hidden></canvas>
              <div style="display:flex;align-items:center;justify-content:space-between;padding:0.55rem 0.85rem;color:#f8fafc;font-size:0.82rem">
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
          <div role="status" aria-live="polite" style="padding:1.1rem;border-radius:var(--radius);background:#f6fef9;border:1px solid #86efac;display:grid;gap:0.85rem">
            <div style="display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:0.75rem">
              <span class="desk-stamp">HANDOFF CONFIRMED &middot; RETURNED</span>
              <span class="case-id">${formatCaseId(res.item.id)}</span>
            </div>
            <p style="margin:0;font-weight:600">${escapeHtml(res.message)}</p>
            <div>${ItemCard(res.item)}</div>
          </div>
        `;
      } catch (err) {
        setFieldError(codeInput, err.message);
        Toast.show(err.message, "error");
        resultEl.innerHTML = `
          <div role="alert" style="padding:0.9rem 1rem;border-radius:var(--radius-sm);background:var(--red-100);color:var(--red-700)">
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
              <span class="eyebrow"><span class="live-dot" aria-hidden="true"></span> Autonomous Audit Log</span>
              <h1 class="page-title">Agent Activity Timeline</h1>
              <p class="page-lead">Every Intake, Matcher, Verifier, Notifier, and Handoff step recorded with execution timings.</p>
            </div>
            <label for="activity-live-toggle" style="display:inline-flex;align-items:center;gap:0.5rem;min-height:44px;font-weight:650;font-size:0.9rem;cursor:pointer">
              <input id="activity-live-toggle" type="checkbox" checked style="width:18px;height:18px" />
              Auto-refresh (3s)
            </label>
          </div>

          <form id="activity-filters" class="card filter-bar" style="grid-template-columns:repeat(4,minmax(0,1fr))">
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
            <div style="display:flex;align-items:flex-end;gap:0.5rem">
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
    if (parseHash().path !== "/notifications") {
      refreshUnreadBadge();
    }
    navigate();
  }

  document.addEventListener("DOMContentLoaded", init);
})(window);
