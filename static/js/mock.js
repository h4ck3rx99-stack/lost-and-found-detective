/**
 * Deterministic in-browser mock backend for Lost & Found Detective (?mock=1).
 * Mirrors docs/CONTRACT.md schemas, privacy rules, scoring formula, and workflows.
 */
(function (global) {
  "use strict";

  const STORAGE_KEY = "lfd_mock_state_v1";

  const LOCATIONS = [
    { name: "Main Gate", lat: 12.9792, lng: 77.6584 },
    { name: "Library", lat: 12.9804, lng: 77.6601 },
    { name: "Admin Block", lat: 12.9808, lng: 77.6592 },
    { name: "Tech Park Lab", lat: 12.9815, lng: 77.6608 },
    { name: "Main Canteen", lat: 12.9799, lng: 77.6596 },
    { name: "Hostel A", lat: 12.9786, lng: 77.6612 },
    { name: "Hostel B", lat: 12.9782, lng: 77.6619 },
    { name: "Auditorium", lat: 12.9811, lng: 77.6587 },
    { name: "Sports Ground", lat: 12.9779, lng: 77.6599 },
    { name: "Innovation Hub", lat: 12.9820, lng: 77.6603 },
    { name: "Seminar Hall", lat: 12.9806, lng: 77.6589 },
    { name: "Parking Area", lat: 12.9794, lng: 77.6579 }
  ];

  function makeSvgDataUrl(bg, accent, label, detailTag) {
    const safeLabel = String(label || "Item").replace(/[<>&"]/g, "");
    const safeTag = String(detailTag || "").replace(/[<>&"]/g, "");
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="640" height="400" viewBox="0 0 640 400">
      <defs>
        <linearGradient id="g" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stop-color="${bg}"/>
          <stop offset="100%" stop-color="#0f172a"/>
        </linearGradient>
      </defs>
      <rect width="640" height="400" fill="url(#g)"/>
      <circle cx="510" cy="95" r="76" fill="${accent}" fill-opacity="0.16"/>
      <rect x="64" y="64" width="512" height="272" rx="18" fill="rgba(255,255,255,0.08)" stroke="${accent}" stroke-opacity="0.55" stroke-width="2"/>
      <text x="96" y="175" fill="#f8fafc" font-family="system-ui, sans-serif" font-size="30" font-weight="700">${safeLabel}</text>
      <text x="96" y="218" fill="#cbd5e1" font-family="monospace" font-size="18">${safeTag}</text>
      <rect x="96" y="252" width="170" height="32" rx="16" fill="${accent}" fill-opacity="0.22" stroke="${accent}" stroke-width="1"/>
      <text x="114" y="273" fill="${accent}" font-family="monospace" font-size="14" font-weight="700">EVIDENCE PHOTO</text>
    </svg>`;
    return "data:image/svg+xml;charset=utf-8," + encodeURIComponent(svg);
  }

  function makeQrPngBase64(text) {
    // Generate a deterministic QR-like PNG via offscreen canvas so img src works with raw base64.
    const size = 180;
    const cells = 21;
    const pad = 16;
    const cellSize = Math.floor((size - pad * 2) / cells);
    try {
      const canvas = document.createElement("canvas");
      canvas.width = size;
      canvas.height = size;
      const ctx = canvas.getContext("2d");
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, size, size);
      ctx.fillStyle = "#0f172a";

      let hash = 2166136261;
      for (let i = 0; i < text.length; i += 1) {
        hash ^= text.charCodeAt(i);
        hash = Math.imul(hash, 16777619);
      }

      function drawFinder(ox, oy) {
        ctx.fillRect(pad + ox * cellSize, pad + oy * cellSize, 7 * cellSize, 7 * cellSize);
        ctx.fillStyle = "#ffffff";
        ctx.fillRect(pad + (ox + 1) * cellSize, pad + (oy + 1) * cellSize, 5 * cellSize, 5 * cellSize);
        ctx.fillStyle = "#0f172a";
        ctx.fillRect(pad + (ox + 2) * cellSize, pad + (oy + 2) * cellSize, 3 * cellSize, 3 * cellSize);
      }

      drawFinder(0, 0);
      drawFinder(cells - 7, 0);
      drawFinder(0, cells - 7);

      for (let r = 0; r < cells; r += 1) {
        for (let c = 0; c < cells; c += 1) {
          const inFinder =
            (r < 8 && c < 8) ||
            (r < 8 && c >= cells - 8) ||
            (r >= cells - 8 && c < 8);
          if (inFinder) continue;
          hash ^= (r * 31 + c * 17) & 0xff;
          hash = Math.imul(hash, 16777619);
          if ((hash >>> 0) % 2 === 0) {
            ctx.fillRect(pad + c * cellSize, pad + r * cellSize, cellSize, cellSize);
          }
        }
      }
      const dataUrl = canvas.toDataURL("image/png");
      return dataUrl.replace(/^data:image\/png;base64,/, "");
    } catch (_err) {
      return "";
    }
  }

  function isoHoursAgo(hours) {
    return new Date(Date.now() - hours * 3600 * 1000).toISOString();
  }

  function buildInitialState() {
    const items = [
      {
        id: 1,
        type: "lost",
        title: "Blue Milton Steel Water Bottle",
        description: "Left my 1L matte blue Milton bottle near reading room table 4.",
        category: "bottle",
        public_attrs: { color: "blue", brand: "Milton", material: "stainless steel", capacity: "1L" },
        private_attrs: {
          sticker: "Round NASA sticker near the base",
          engraving: "Initials D.K. scratched on the cap",
          mark: "Small dent on the bottom rim"
        },
        visual_caption: "A matte blue insulated stainless steel water bottle.",
        image_path: makeSvgDataUrl("#1e3a8a", "#f59e0b", "Blue Milton Bottle", "LOST · LIBRARY"),
        public_image_url: makeSvgDataUrl("#1e3a8a", "#f59e0b", "Blue Milton Bottle", "LOST · LIBRARY"),
        location_name: "Library",
        lat: 12.9804,
        lng: 77.6601,
        occurred_at: isoHoursAgo(9),
        reporter_name: "Diya Nair",
        reporter_contact: "diya@svyasa.edu.in",
        status: "matched",
        created_at: isoHoursAgo(8.5)
      },
      {
        id: 2,
        type: "found",
        title: "Blue Insulated Water Bottle (Found)",
        description: "Found on the 2nd floor reading table at Library around afternoon.",
        category: "bottle",
        public_attrs: { color: "blue", brand: "Milton", material: "stainless steel", size: "1L" },
        private_attrs: {
          sticker: "Round NASA sticker near the base",
          engraving: "Initials D.K. scratched on the cap",
          mark: "Small dent on the bottom rim"
        },
        visual_caption: "Blue 1L insulated stainless steel bottle photographed on a wooden study desk.",
        image_path: makeSvgDataUrl("#0f766e", "#f59e0b", "Blue Bottle · NASA Sticker", "CAP: D.K. · BOTTOM DENT"),
        public_image_url: makeSvgDataUrl("#0f766e", "#f59e0b", "Found Bottle", "BLURRED PUBLIC COPY"),
        location_name: "Library",
        lat: 12.9804,
        lng: 77.6601,
        occurred_at: isoHoursAgo(6),
        reporter_name: "Aarav Sharma",
        reporter_contact: "aarav@svyasa.edu.in",
        status: "matched",
        created_at: isoHoursAgo(5.8)
      },
      {
        id: 3,
        type: "found",
        title: "White Wireless Earbuds Case",
        description: "Found near the coffee counter after the 2 PM break.",
        category: "earphones",
        public_attrs: { color: "white", form_factor: "charging case", brand: "Apple AirPods" },
        private_attrs: {
          case_cover: "Translucent amber silicone sleeve with keyring",
          serial_hint: "Last 3 characters 9X4 inside lid",
          contents: "Only right earbud inside"
        },
        visual_caption: "White wireless charging case resting on canteen counter.",
        image_path: makeSvgDataUrl("#334155", "#f59e0b", "AirPods Case · Amber Sleeve", "LID: 9X4 · RIGHT BUD ONLY"),
        public_image_url: makeSvgDataUrl("#334155", "#f59e0b", "Found Earbuds", "BLURRED PUBLIC COPY"),
        location_name: "Main Canteen",
        lat: 12.9799,
        lng: 77.6596,
        occurred_at: isoHoursAgo(4.5),
        reporter_name: "Rohan Verma",
        reporter_contact: "rohan@svyasa.edu.in",
        status: "open",
        created_at: isoHoursAgo(4.2)
      },
      {
        id: 4,
        type: "lost",
        title: "Casio fx-991EX Scientific Calculator",
        description: "Misplaced after Signals & Systems lab in Tech Park.",
        category: "calculator",
        public_attrs: { brand: "Casio", model: "fx-991EX", color: "black" },
        private_attrs: {
          back_label: "Yellow sticky note with roll no 24BT019",
          crack: "Hairline scratch across solar panel"
        },
        visual_caption: "Black Casio ClassWiz scientific calculator.",
        image_path: makeSvgDataUrl("#1e293b", "#38bdf8", "Casio fx-991EX", "LOST · TECH PARK LAB"),
        public_image_url: makeSvgDataUrl("#1e293b", "#38bdf8", "Casio fx-991EX", "LOST · TECH PARK LAB"),
        location_name: "Tech Park Lab",
        lat: 12.9815,
        lng: 77.6608,
        occurred_at: isoHoursAgo(14),
        reporter_name: "Karthik Rao",
        reporter_contact: "karthik@svyasa.edu.in",
        status: "open",
        created_at: isoHoursAgo(13)
      },
      {
        id: 5,
        type: "found",
        title: "Black 65W USB-C Laptop Charger",
        description: "Left plugged into row 3 socket at Seminar Hall.",
        category: "charger",
        public_attrs: { color: "black", wattage: "65W", connector: "USB-C" },
        private_attrs: {
          velcro: "Neon green velcro cable strap",
          tape: "White masking tape near brick with 'M' written"
        },
        visual_caption: "Black 65W USB-C laptop power adapter with coiled cable.",
        image_path: makeSvgDataUrl("#1e293b", "#22c55e", "65W Charger · Neon Strap", "TAPE MARK: 'M'"),
        public_image_url: makeSvgDataUrl("#1e293b", "#22c55e", "Found Charger", "BLURRED PUBLIC COPY"),
        location_name: "Seminar Hall",
        lat: 12.9806,
        lng: 77.6589,
        occurred_at: isoHoursAgo(3),
        reporter_name: "Sneha Kulkarni",
        reporter_contact: "sneha@svyasa.edu.in",
        status: "open",
        created_at: isoHoursAgo(2.8)
      },
      {
        id: 6,
        type: "found",
        title: "Navy Blue Compact Umbrella",
        description: "Turned in at Admin Block reception after morning rain.",
        category: "umbrella",
        public_attrs: { color: "navy", type: "foldable", handle: "matte plastic" },
        private_attrs: {
          strap: "Red ribbon tied on wrist loop",
          rib: "One bent outer spoke"
        },
        visual_caption: "Folded navy umbrella with wrist strap.",
        image_path: makeSvgDataUrl("#0f172a", "#38bdf8", "Navy Umbrella · Red Ribbon", "RETURNED VIA DESK"),
        public_image_url: makeSvgDataUrl("#0f172a", "#38bdf8", "Found Umbrella", "BLURRED PUBLIC COPY"),
        location_name: "Admin Block",
        lat: 12.9808,
        lng: 77.6592,
        occurred_at: isoHoursAgo(26),
        reporter_name: "Security Desk",
        reporter_contact: "security@svyasa.edu.in",
        status: "returned",
        created_at: isoHoursAgo(25)
      }
    ];

    const matches = [
      {
        id: 1,
        lost_item_id: 1,
        found_item_id: 2,
        total_score: 0.87,
        image_score: 0.82,
        text_score: 0.88,
        location_score: 1.0,
        time_score: 0.96,
        category_gate: true,
        explanation: "High-confidence match: identical Library location, same 1L blue Milton steel bottle attributes, and found 3 hours after reported loss.",
        created_at: isoHoursAgo(5.7)
      }
    ];

    const claims = [];

    const notifications = [
      {
        id: 1,
        recipient_contact: "diya@svyasa.edu.in",
        item_id: 2,
        kind: "match_found",
        title: "Potential match found (87%)",
        body: "A Blue Insulated Water Bottle found at Library closely matches your lost bottle report.",
        read: false,
        created_at: isoHoursAgo(5.6)
      },
      {
        id: 2,
        recipient_contact: "aarav@svyasa.edu.in",
        item_id: 1,
        kind: "match_found",
        title: "Match linked to your found bottle (87%)",
        body: "Diya Nair reported a matching blue Milton bottle lost at Library.",
        read: false,
        created_at: isoHoursAgo(5.6)
      }
    ];

    const events = [
      {
        id: 1,
        item_id: 1,
        claim_id: null,
        agent: "IntakeAgent",
        action: "extract_and_embed",
        detail: { category: "bottle", public_attrs_count: 4, has_image: true },
        duration_ms: 412,
        created_at: isoHoursAgo(8.5)
      },
      {
        id: 2,
        item_id: 2,
        claim_id: null,
        agent: "IntakeAgent",
        action: "extract_and_blur",
        detail: { category: "bottle", blurred_public_copy: true, private_attrs_extracted: 3 },
        duration_ms: 538,
        created_at: isoHoursAgo(5.8)
      },
      {
        id: 3,
        item_id: 2,
        claim_id: null,
        agent: "MatcherAgent",
        action: "match_scored",
        detail: { lost_item_id: 1, found_item_id: 2, total_score: 0.87, threshold_met: true },
        duration_ms: 194,
        created_at: isoHoursAgo(5.75)
      },
      {
        id: 4,
        item_id: 2,
        claim_id: null,
        agent: "NotifierAgent",
        action: "notify_matches",
        detail: { recipients: 2, channel: "campus_inbox", match_score: 0.87 },
        duration_ms: 64,
        created_at: isoHoursAgo(5.7)
      },
      {
        id: 5,
        item_id: 3,
        claim_id: null,
        agent: "IntakeAgent",
        action: "extract_and_blur",
        detail: { category: "earphones", blurred_public_copy: true, private_attrs_extracted: 3 },
        duration_ms: 486,
        created_at: isoHoursAgo(4.2)
      },
      {
        id: 6,
        item_id: 5,
        claim_id: null,
        agent: "Orchestrator",
        action: "on_item_reported_complete",
        detail: { item_id: 5, matches_saved: 0, status: "open" },
        duration_ms: 615,
        created_at: isoHoursAgo(2.8)
      }
    ];

    return {
      nextIds: { item: 7, match: 2, claim: 1, notification: 3, event: 7 },
      items,
      matches,
      claims,
      notifications,
      events
    };
  }

  function loadState() {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY);
      if (raw) {
        const parsed = JSON.parse(raw);
        if (parsed && Array.isArray(parsed.items)) {
          return parsed;
        }
      }
    } catch (_err) {
      // ignore storage errors
    }
    const fresh = buildInitialState();
    saveState(fresh);
    return fresh;
  }

  function saveState(state) {
    try {
      sessionStorage.setItem(STORAGE_KEY, JSON.stringify(state));
    } catch (_err) {
      // ignore storage errors
    }
  }

  function toItemPublic(item) {
    return {
      id: item.id,
      type: item.type,
      title: item.title,
      description: item.description,
      category: item.category,
      public_attrs: item.public_attrs || {},
      visual_caption: item.visual_caption || "",
      public_image_url: item.public_image_url || null,
      location_name: item.location_name,
      lat: item.lat,
      lng: item.lng,
      occurred_at: item.occurred_at,
      reporter_name: item.reporter_name,
      status: item.status,
      created_at: item.created_at
    };
  }

  function hydrateMatch(state, m) {
    const lost = state.items.find((x) => x.id === m.lost_item_id);
    const found = state.items.find((x) => x.id === m.found_item_id);
    return {
      ...m,
      lost_item: lost ? toItemPublic(lost) : null,
      found_item: found ? toItemPublic(found) : null
    };
  }

  function inferCategory(title, desc) {
    const text = `${title} ${desc}`.toLowerCase();
    const map = [
      ["bottle", ["bottle", "flask", "milton", "cello", "thermos"]],
      ["id_card", ["id card", "identity", "lanyard", "badge"]],
      ["earphones", ["earphone", "earbud", "airpod", "buds", "headphone"]],
      ["charger", ["charger", "adapter", "cable", "power bank", "usb-c"]],
      ["calculator", ["calculator", "casio", "fx-"]],
      ["bag", ["bag", "backpack", "pouch", "tote"]],
      ["keys", ["key", "keychain", "keyring"]],
      ["umbrella", ["umbrella"]],
      ["phone", ["phone", "iphone", "pixel", "samsung", "oneplus"]],
      ["wallet", ["wallet", "purse", "cardholder"]],
      ["laptop", ["laptop", "macbook", "thinkpad"]],
      ["stationery", ["pen", "notebook", "diary", "pencil"]],
      ["clothing", ["jacket", "hoodie", "cap", "sweater", "scarf"]],
      ["jewellery", ["ring", "watch", "bracelet", "chain", "earring"]]
    ];
    for (const [cat, words] of map) {
      if (words.some((w) => text.includes(w))) return cat;
    }
    return "other";
  }

  function haversineKm(lat1, lng1, lat2, lng2) {
    const R = 6371;
    const dLat = ((lat2 - lat1) * Math.PI) / 180;
    const dLng = ((lng2 - lng1) * Math.PI) / 180;
    const a =
      Math.sin(dLat / 2) ** 2 +
      Math.cos((lat1 * Math.PI) / 180) *
        Math.cos((lat2 * Math.PI) / 180) *
        Math.sin(dLng / 2) ** 2;
    return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
  }

  function tokenOverlap(a, b) {
    const stop = new Set(["the", "and", "near", "with", "found", "lost", "item", "for", "from", "this", "that"]);
    const tok = (s) =>
      new Set(
        String(s || "")
          .toLowerCase()
          .replace(/[^a-z0-9\s]/g, " ")
          .split(/\s+/)
          .filter((w) => w.length > 2 && !stop.has(w))
      );
    const sa = tok(a);
    const sb = tok(b);
    if (!sa.size || !sb.size) return 0.35;
    let hit = 0;
    sa.forEach((w) => {
      if (sb.has(w)) hit += 1;
    });
    const union = new Set([...sa, ...sb]).size;
    return Math.min(1, 0.35 + (hit / Math.max(1, union)) * 1.4);
  }

  function addEvent(state, agent, action, detail, itemId = null, claimId = null, durationMs = 140) {
    const ev = {
      id: state.nextIds.event++,
      item_id: itemId,
      claim_id: claimId,
      agent,
      action,
      detail,
      duration_ms: durationMs,
      created_at: new Date().toISOString()
    };
    state.events.unshift(ev);
    return ev;
  }

  function addNotification(state, recipient_contact, item_id, kind, title, body) {
    const n = {
      id: state.nextIds.notification++,
      recipient_contact,
      item_id,
      kind,
      title,
      body,
      read: false,
      created_at: new Date().toISOString()
    };
    state.notifications.unshift(n);
    return n;
  }

  function httpError(status, detail) {
    const err = new Error(detail);
    err.status = status;
    err.detail = detail;
    return err;
  }

  function fileToDataUrl(file) {
    return new Promise((resolve) => {
      if (!file) {
        resolve(null);
        return;
      }
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result || ""));
      reader.onerror = () => resolve(null);
      reader.readAsDataURL(file);
    });
  }

  const MockAPI = {
    reset() {
      const fresh = buildInitialState();
      saveState(fresh);
      return fresh;
    },

    async health() {
      return {
        status: "ok",
        mock_mode: true,
        app_name: "Lost & Found Detective",
        version: "0.1.0-mock"
      };
    },

    async getLocations() {
      return LOCATIONS.slice();
    },

    async createItem(formData) {
      const state = loadState();
      const type = String(formData.get("type") || "").trim();
      const title = String(formData.get("title") || "").trim();
      const description = String(formData.get("description") || "").trim();
      const locationName = String(formData.get("location_name") || "").trim();
      const occurredAtRaw = String(formData.get("occurred_at") || new Date().toISOString());
      const reporterName = String(formData.get("reporter_name") || "").trim();
      const reporterContact = String(formData.get("reporter_contact") || "").trim();
      const imageFile = formData.get("image");

      if (!["lost", "found"].includes(type)) throw httpError(400, "Invalid item type.");
      if (!title || !description || !locationName || !reporterName || !reporterContact) {
        throw httpError(422, "Please fill all required report fields.");
      }

      const loc = LOCATIONS.find((l) => l.name.toLowerCase() === locationName.toLowerCase());
      const lat = formData.get("lat") ? Number(formData.get("lat")) : loc ? loc.lat : 12.98;
      const lng = formData.get("lng") ? Number(formData.get("lng")) : loc ? loc.lng : 77.66;
      const category = inferCategory(title, description);

      let uploadedDataUrl = null;
      if (imageFile && typeof imageFile === "object" && imageFile.size > 0) {
        uploadedDataUrl = await fileToDataUrl(imageFile);
      }

      const fallbackImg = makeSvgDataUrl(
        type === "found" ? "#0f766e" : "#1e3a8a",
        "#f59e0b",
        title.slice(0, 26),
        `${type.toUpperCase()} · ${locationName.toUpperCase()}`
      );
      const rawImg = uploadedDataUrl || fallbackImg;
      const publicImg =
        type === "found"
          ? uploadedDataUrl || makeSvgDataUrl("#0f766e", "#f59e0b", title.slice(0, 24), "BLURRED PUBLIC COPY")
          : rawImg;

      const publicAttrs = {
        category_guess: category,
        reported_at_spot: locationName
      };
      const colorHit = ["blue", "black", "white", "red", "navy", "silver", "green", "amber"].find((c) =>
        `${title} ${description}`.toLowerCase().includes(c)
      );
      if (colorHit) publicAttrs.color = colorHit;

      const privateAttrs = {
        distinguishing_mark: description.length > 24 ? description.slice(-45) : "Unique scratch or sticker reported at intake",
        unique_detail: "Specific sticker, initial, or wear mark noted during intake"
      };

      const item = {
        id: state.nextIds.item++,
        type,
        title,
        description,
        category,
        public_attrs: publicAttrs,
        private_attrs: privateAttrs,
        visual_caption: `Campus ${type} report image showing ${title} (${category}).`,
        image_path: rawImg,
        public_image_url: publicImg,
        location_name: loc ? loc.name : locationName,
        lat,
        lng,
        occurred_at: new Date(occurredAtRaw).toISOString(),
        reporter_name: reporterName,
        reporter_contact: reporterContact,
        status: "open",
        created_at: new Date().toISOString()
      };

      state.items.unshift(item);

      addEvent(
        state,
        "IntakeAgent",
        type === "found" ? "extract_and_blur" : "extract_and_embed",
        {
          category: item.category,
          blurred_public_copy: type === "found",
          has_image: Boolean(uploadedDataUrl),
          public_attrs: Object.keys(publicAttrs)
        },
        item.id,
        null,
        340
      );

      // Run matching against opposite type
      const oppositeType = type === "lost" ? "found" : "lost";
      const candidates = state.items.filter(
        (c) => c.type === oppositeType && c.status !== "returned"
      );

      const newMatches = [];
      for (const cand of candidates) {
        const lost = type === "lost" ? item : cand;
        const found = type === "found" ? item : cand;
        if (lost.category !== found.category) continue;

        const diffHours = (new Date(found.occurred_at) - new Date(lost.occurred_at)) / 3600000;
        if (diffHours < -2) continue;

        const daysBetween = Math.max(0, Math.abs(diffHours) / 24);
        const distKm = haversineKm(lost.lat, lost.lng, found.lat, found.lng);

        const textScore = Number(
          tokenOverlap(`${lost.title} ${lost.description}`, `${found.title} ${found.description}`).toFixed(2)
        );
        const imageScore = Number(Math.min(0.95, Math.max(0.45, textScore - 0.04)).toFixed(2));
        const locationScore = Number(
          (lost.location_name === found.location_name ? 1.0 : Math.exp(-distKm / 0.5)).toFixed(2)
        );
        const timeScore = Number(Math.exp(-daysBetween / 7).toFixed(2));
        const totalScore = Number(
          (0.35 * imageScore + 0.3 * textScore + 0.2 * locationScore + 0.15 * timeScore).toFixed(2)
        );

        if (totalScore >= 0.5) {
          const matchObj = {
            id: state.nextIds.match++,
            lost_item_id: lost.id,
            found_item_id: found.id,
            total_score: totalScore,
            image_score: imageScore,
            text_score: textScore,
            location_score: locationScore,
            time_score: timeScore,
            category_gate: true,
            explanation: `Strong ${Math.round(totalScore * 100)}% match driven by ${
              locationScore >= 0.85 ? "same campus zone" : "campus proximity"
            }, matching ${lost.category} attributes, and close timeframe.`,
            created_at: new Date().toISOString()
          };
          state.matches.unshift(matchObj);
          newMatches.push(matchObj);

          lost.status = "matched";
          found.status = "matched";

          if (totalScore >= 0.65) {
            addNotification(
              state,
              lost.reporter_contact,
              found.id,
              "match_found",
              `Potential match found (${Math.round(totalScore * 100)}%)`,
              `"${found.title}" at ${found.location_name} matches your lost report "${lost.title}".`
            );
            addNotification(
              state,
              found.reporter_contact,
              lost.id,
              "match_found",
              `Match found for your found item (${Math.round(totalScore * 100)}%)`,
              `"${lost.title}" reported at ${lost.location_name} matches the item you found.`
            );
          }
        }
      }

      addEvent(
        state,
        "MatcherAgent",
        "evaluate_candidates",
        {
          candidates_checked: candidates.length,
          matches_saved: newMatches.length,
          top_score: newMatches[0]?.total_score ?? null
        },
        item.id,
        null,
        215
      );

      addEvent(
        state,
        "NotifierAgent",
        "notify_matches",
        {
          notifications_dispatched: newMatches.filter((m) => m.total_score >= 0.65).length * 2,
          threshold: 0.65
        },
        item.id,
        null,
        78
      );

      saveState(state);
      return {
        item: toItemPublic(item),
        matches: newMatches.map((m) => hydrateMatch(state, m))
      };
    },

    async listItems(filters = {}) {
      const state = loadState();
      let list = state.items.slice();
      if (filters.type) list = list.filter((i) => i.type === filters.type);
      if (filters.category) list = list.filter((i) => i.category === filters.category);
      if (filters.status) list = list.filter((i) => i.status === filters.status);
      if (filters.location) {
        const loc = filters.location.toLowerCase();
        list = list.filter((i) => i.location_name.toLowerCase().includes(loc));
      }
      if (filters.q) {
        const q = filters.q.toLowerCase();
        list = list.filter((i) =>
          `${i.title} ${i.description} ${JSON.stringify(i.public_attrs)}`.toLowerCase().includes(q)
        );
      }
      return list
        .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
        .map(toItemPublic);
    },

    async getItem(id) {
      const state = loadState();
      const item = state.items.find((i) => i.id === Number(id));
      if (!item) throw httpError(404, "Item not found");
      return toItemPublic(item);
    },

    async getItemMatches(id) {
      const state = loadState();
      const numId = Number(id);
      const item = state.items.find((i) => i.id === numId);
      if (!item) throw httpError(404, "Item not found");
      return state.matches
        .filter((m) => m.lost_item_id === numId || m.found_item_id === numId)
        .sort((a, b) => b.total_score - a.total_score)
        .map((m) => hydrateMatch(state, m));
    },

    async getMyItems(contact) {
      if (!contact || !contact.trim()) throw httpError(400, "contact query parameter is required.");
      const state = loadState();
      const norm = contact.trim().toLowerCase();
      return state.items
        .filter((i) => i.reporter_contact.toLowerCase() === norm)
        .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
        .map(toItemPublic);
    },

    async createClaim(payload) {
      const state = loadState();
      const foundId = Number(payload.found_item_id);
      const found = state.items.find((i) => i.id === foundId);
      if (!found) throw httpError(404, "Found item not found");
      if (found.type !== "found") throw httpError(400, "Claims can only be filed against found items.");
      if (found.status === "returned") throw httpError(409, "This item has already been returned.");
      if (found.reporter_contact.toLowerCase() === String(payload.claimant_contact || "").trim().toLowerCase()) {
        throw httpError(403, "The reporter who logged this found item cannot claim it.");
      }

      const existingLocked = state.claims.find(
        (c) =>
          c.found_item_id === foundId &&
          c.claimant_contact.toLowerCase() === payload.claimant_contact.trim().toLowerCase() &&
          c.status === "locked"
      );
      if (existingLocked) {
        throw httpError(423, "Claim locked after 3 unsuccessful verification attempts. Please visit the Security Desk.");
      }

      const distinctClaimants = new Set(
        state.claims
          .filter((c) => c.found_item_id === foundId && ["pending", "approved"].includes(c.status))
          .map((c) => c.claimant_contact.toLowerCase())
      );
      distinctClaimants.add(payload.claimant_contact.trim().toLowerCase());

      let questions = [
        "What sticker, decal, or emblem is on the item (and where is it placed)?",
        "Are there any initials, roll number, or name written or engraved on it?",
        "Describe any specific scratches, dents, sleeves, or hidden marks."
      ];

      if (found.category === "earphones") {
        questions = [
          "What color or type of protective cover or accessory is attached to the case?",
          "What characters appear on the inside lid or serial hint?",
          "Which earbuds (left, right, or both) were inside the case?"
        ];
      } else if (found.category === "charger") {
        questions = [
          "What color strap or tie wraps the charger cable?",
          "Is there any tape, label, or letter written near the adapter brick?",
          "Mention any unique wear or mark on the plug or cable."
        ];
      }

      const claim = {
        id: state.nextIds.claim++,
        found_item_id: foundId,
        lost_item_id: payload.lost_item_id ? Number(payload.lost_item_id) : null,
        claimant_name: payload.claimant_name.trim(),
        claimant_contact: payload.claimant_contact.trim(),
        questions,
        answers: [],
        score: null,
        reasoning: "",
        status: "pending",
        attempts: 0,
        handoff_code: null,
        handoff_used: false,
        created_at: new Date().toISOString()
      };
      state.claims.push(claim);

      if (distinctClaimants.size >= 2) {
        found.status = "flagged";
        addNotification(
          state,
          found.reporter_contact,
          found.id,
          "flagged",
          "Multiple claims flagged for desk review",
          `More than one claimant applied for "${found.title}". Security Desk review is required.`
        );
      } else if (found.status !== "flagged") {
        found.status = "claim_pending";
      }

      addEvent(
        state,
        "VerifierAgent",
        "generate_questions",
        { found_item_id: foundId, questions_count: 3, flagged: found.status === "flagged" },
        foundId,
        claim.id,
        290
      );

      addNotification(
        state,
        found.reporter_contact,
        found.id,
        "claim_received",
        "New ownership claim submitted",
        `${claim.claimant_name} started verification for "${found.title}".`
      );
      addEvent(
        state,
        "NotifierAgent",
        "claim_received",
        { recipient: found.reporter_name, item_id: foundId },
        foundId,
        claim.id,
        54
      );

      saveState(state);
      return {
        claim_id: claim.id,
        found_item_id: foundId,
        status: claim.status,
        questions: claim.questions
      };
    },

    async submitClaimAnswers(claimId, answers) {
      const state = loadState();
      const claim = state.claims.find((c) => c.id === Number(claimId));
      if (!claim) throw httpError(404, "Claim not found");
      if (claim.status === "locked") throw httpError(423, "Claim is locked after 3 failed attempts.");
      if (claim.status === "approved") throw httpError(409, "Claim has already been approved.");
      if (!Array.isArray(answers) || answers.length !== 3) {
        throw httpError(422, "Exactly 3 answers are required.");
      }

      const found = state.items.find((i) => i.id === claim.found_item_id);
      claim.attempts += 1;
      claim.answers = answers.map((a) => String(a || "").trim());

      const secretBlob = Object.values(found?.private_attrs || {}).join(" ").toLowerCase();
      const answerBlob = claim.answers.join(" ").toLowerCase();

      const keywords = secretBlob
        .replace(/[^a-z0-9\s]/g, " ")
        .split(/\s+/)
        .filter((w) => w.length >= 3 && !["the", "and", "near", "with", "only", "small"].includes(w));

      let matchedCount = 0;
      keywords.forEach((kw) => {
        if (answerBlob.includes(kw)) matchedCount += 1;
      });

      const nonEmptyCount = claim.answers.filter((a) => a.length >= 3).length;
      const keywordRatio = keywords.length ? matchedCount / Math.min(keywords.length, 4) : 0.75;
      const rawScore = nonEmptyCount < 3 ? 0.25 : Math.min(0.96, 0.25 + keywordRatio * 0.71);
      const score = Number(rawScore.toFixed(2));
      const attemptsLeft = Math.max(0, 3 - claim.attempts);

      claim.score = score;

      if (score >= 0.7) {
        claim.status = "approved";
        claim.reasoning =
          "Provided details closely match the hidden identifying attributes recorded at intake.";
        claim.handoff_code = `LF-${String(100000 + claim.id * 4219).slice(0, 6)}`;
        const qrBase64 = makeQrPngBase64(claim.handoff_code);

        addEvent(
          state,
          "VerifierAgent",
          "grade_answers",
          { score, approved: true, attempt: claim.attempts },
          claim.found_item_id,
          claim.id,
          365
        );
        addEvent(
          state,
          "HandoffAgent",
          "issue_handoff_pass",
          { handoff_code: claim.handoff_code },
          claim.found_item_id,
          claim.id,
          95
        );
        addNotification(
          state,
          claim.claimant_contact,
          claim.found_item_id,
          "handoff_ready",
          `Claim approved! Code ${claim.handoff_code}`,
          `Show handoff code ${claim.handoff_code} at the Security Desk, Admin Block to collect "${found?.title}".`
        );
        if (found) {
          addNotification(
            state,
            found.reporter_contact,
            found.id,
            "handoff_ready",
            "Owner verified — handoff ready",
            `Verification passed for "${found.title}". Handoff pass ${claim.handoff_code} issued.`
          );
        }

        saveState(state);
        return {
          claim_id: claim.id,
          status: "approved",
          score,
          reasoning: claim.reasoning,
          attempts_left: attemptsLeft,
          handoff: {
            code: claim.handoff_code,
            qr_png_base64: qrBase64
          }
        };
      }

      if (claim.attempts >= 3) {
        claim.status = "locked";
        claim.reasoning =
          "Verification score remained below 70% after 3 attempts. Claim locked for Security Desk manual review.";
        addEvent(
          state,
          "VerifierAgent",
          "claim_locked",
          { score, attempts: claim.attempts },
          claim.found_item_id,
          claim.id,
          280
        );
        addNotification(
          state,
          claim.claimant_contact,
          claim.found_item_id,
          "verification_failed",
          "Verification locked after 3 attempts",
          `Your claim for "${found?.title}" has been locked. Please visit the Security Desk with proof of ownership.`
        );
      } else {
        claim.status = "rejected";
        claim.reasoning =
          "One or more identifying details did not match the private attributes on file. Tip: include exact stickers, initials, or marks.";
        addEvent(
          state,
          "VerifierAgent",
          "grade_answers",
          { score, approved: false, attempts_left: attemptsLeft },
          claim.found_item_id,
          claim.id,
          310
        );
        addNotification(
          state,
          claim.claimant_contact,
          claim.found_item_id,
          "verification_failed",
          `Verification attempt ${claim.attempts}/3 did not pass`,
          `You have ${attemptsLeft} attempt(s) remaining for "${found?.title}".`
        );
      }

      saveState(state);
      return {
        claim_id: claim.id,
        status: claim.status,
        score,
        reasoning: claim.reasoning,
        attempts_left: attemptsLeft,
        handoff: null
      };
    },

    async getClaimImageSrc(claimId) {
      const state = loadState();
      const claim = state.claims.find((c) => c.id === Number(claimId));
      if (!claim || claim.status !== "approved") {
        throw httpError(403, "Unblurred image is locked until claim is approved.");
      }
      const found = state.items.find((i) => i.id === claim.found_item_id);
      if (!found || !found.image_path) {
        throw httpError(404, "Original image not found.");
      }
      return found.image_path;
    },

    async getNotifications(contact) {
      if (!contact || !contact.trim()) return [];
      const state = loadState();
      const norm = contact.trim().toLowerCase();
      return state.notifications
        .filter((n) => n.recipient_contact.toLowerCase() === norm)
        .sort((a, b) => new Date(b.created_at) - new Date(a.created_at));
    },

    async markNotificationRead(id) {
      const state = loadState();
      const n = state.notifications.find((item) => item.id === Number(id));
      if (!n) throw httpError(404, "Notification not found");
      n.read = true;
      saveState(state);
      return { ok: true };
    },

    async verifyHandoff(code) {
      const state = loadState();
      const normalized = String(code || "").trim().toUpperCase();
      const claim = state.claims.find(
        (c) => (c.handoff_code || "").toUpperCase() === normalized
      );
      if (!claim) throw httpError(404, `Unknown handoff code "${normalized}".`);
      if (claim.status !== "approved") throw httpError(409, "Claim is not approved.");
      if (claim.handoff_used) throw httpError(409, "Handoff code has already been redeemed.");

      claim.handoff_used = true;
      const found = state.items.find((i) => i.id === claim.found_item_id);
      if (found) found.status = "returned";
      if (claim.lost_item_id) {
        const lost = state.items.find((i) => i.id === claim.lost_item_id);
        if (lost) lost.status = "returned";
      }

      addEvent(
        state,
        "HandoffAgent",
        "redeem_handoff",
        { code: normalized, found_item_id: found?.id, claimant: claim.claimant_name },
        found?.id ?? null,
        claim.id,
        88
      );

      if (found) {
        addNotification(
          state,
          claim.claimant_contact,
          found.id,
          "item_returned",
          "Item pickup confirmed",
          `Security Desk confirmed handoff of "${found.title}" (${normalized}).`
        );
        addNotification(
          state,
          found.reporter_contact,
          found.id,
          "item_returned",
          "Found item returned to owner",
          `"${found.title}" was successfully handed over at the Security Desk.`
        );
      }

      saveState(state);
      return {
        ok: true,
        item: toItemPublic(found),
        message: `Handoff verified for ${claim.claimant_name}. Item marked as returned.`
      };
    },

    async getEvents({ item_id, claim_id, limit = 50 } = {}) {
      const state = loadState();
      let list = state.events.slice();
      if (item_id) list = list.filter((e) => e.item_id === Number(item_id));
      if (claim_id) list = list.filter((e) => e.claim_id === Number(claim_id));
      return list
        .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
        .slice(0, limit);
    },

    async getRecentEvents(limit = 50) {
      const state = loadState();
      return state.events
        .slice()
        .sort((a, b) => new Date(b.created_at) - new Date(a.created_at))
        .slice(0, limit);
    },

    async getStats() {
      const state = loadState();
      const lostOpen = state.items.filter((i) => i.type === "lost" && i.status !== "returned").length;
      const foundOpen = state.items.filter((i) => i.type === "found" && i.status !== "returned").length;
      const returned = state.items.filter((i) => i.status === "returned").length;
      const total = state.items.length || 1;
      const avgMatch = state.matches.length
        ? state.matches.reduce((sum, m) => sum + m.total_score, 0) / state.matches.length
        : 0;
      return {
        lost_open: lostOpen,
        found_open: foundOpen,
        matches: state.matches.length,
        returned,
        avg_match_score: Number(avgMatch.toFixed(2)),
        recovery_rate: Number((returned / total).toFixed(2))
      };
    }
  };

  global.MockAPI = MockAPI;
})(window);
