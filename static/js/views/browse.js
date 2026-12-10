/**
 * Backtrack: browse case files view.
 */
(function (global) {
  "use strict";

  const { API } = global;
  const {
    CATEGORIES,
    escapeHtml,
    ItemCard,
    SkeletonCards,
    EmptyState,
    setBusy,
    Toast
  } = global.UI;
  const {
    loadLocationsCached,
    setViewHtml
  } = global.AppShared;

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

  global.Views = global.Views || {};
  global.Views.renderBrowse = renderBrowse;
})(window);
