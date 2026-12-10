/**
 * Backtrack: item detail view (matches, map, agent timeline).
 */
(function (global) {
  "use strict";

  const { API } = global;
  const {
    escapeHtml,
    categoryLabel,
    statusLabel,
    formatCaseId,
    formatDateTime,
    toPublicImageSrc,
    iconSvg,
    StackedScoreBar,
    AgentEventRow,
    SkeletonCards,
    EmptyState,
    setBusy,
    Toast
  } = global.UI;
  const {
    setViewHtml
  } = global.AppShared;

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

  global.Views = global.Views || {};
  global.Views.renderItemDetail = renderItemDetail;
})(window);
