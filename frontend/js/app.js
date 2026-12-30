import { apiRequest, escapeHtml, safeUrl } from "./api.js";
import { QrDeskScanner, downloadCanvasPng, drawQrStickerCanvas } from "./qr.js";

const state = {
  programmes: [],
  students: [],
  awarenessItems: [],
  openLibraryPreview: [],
  scanner: new QrDeskScanner(),
  session: null,
};

const PURPOSE_LABELS = {
  scholarships: "Scholarships & Schemes",
  books: "Library Books",
  elibrary: "Open E-Library",
  analytics: "Circulation & Analytics",
};

function drawLogoFallback(canvas) {
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  ctx.fillStyle = "#ffffff";
  ctx.fillRect(0, 0, w, h);
  ctx.fillStyle = "#14365d";
  ctx.font = `bold ${Math.round(w * 0.34)}px Segoe UI, sans-serif`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText("VS", w / 2, h / 2);
}

function paintLogoToCanvases(videoEl, canvases) {
  const vw = videoEl.videoWidth;
  const vh = videoEl.videoHeight;
  if (!vw || !vh) return false;
  try {
    canvases.forEach((canvas) => {
      const ctx = canvas.getContext("2d");
      ctx.clearRect(0, 0, canvas.width, canvas.height);
      ctx.fillStyle = "#ffffff";
      ctx.fillRect(0, 0, canvas.width, canvas.height);
      const drawH = canvas.height * 0.92;
      const drawW = drawH * (vw / vh);
      const dx = (canvas.width - drawW) / 2;
      const dy = (canvas.height - drawH) / 2;
      ctx.drawImage(videoEl, 0, 0, vw, vh, dx, dy, drawW, drawH);
    });
    return true;
  } catch {
    return false;
  }
}

function initLogoFromLandingVideo() {
  const canvases = ["landingLogoCanvas", "authLogoCanvas", "navLogoCanvas"]
    .map((id) => document.getElementById(id))
    .filter(Boolean);
  canvases.forEach(drawLogoFallback);

  const bgVideo = document.getElementById("landingVideoBg");
  let painted = false;

  if (bgVideo) {
    bgVideo.muted = true;
    bgVideo.playsInline = true;
    const ensurePlay = () => {
      bgVideo.play().catch(() => {});
    };
    ensurePlay();
    document.addEventListener("pointerdown", ensurePlay, { once: true });

    const tryFromBg = () => {
      if (!painted && bgVideo.readyState >= 2 && bgVideo.currentTime < 0.35) {
        painted = paintLogoToCanvases(bgVideo, canvases);
      }
    };
    bgVideo.addEventListener("loadeddata", tryFromBg);
    tryFromBg();
  }

  const probe = document.createElement("video");
  probe.src = "/assets/landing_video.mp4";
  probe.muted = true;
  probe.playsInline = true;
  probe.preload = "auto";

  probe.addEventListener("loadeddata", () => {
    try {
      probe.currentTime = 0.05;
    } catch {
      if (!painted) painted = paintLogoToCanvases(probe, canvases);
    }
  });

  probe.addEventListener("seeked", () => {
    if (!painted) painted = paintLogoToCanvases(probe, canvases);
  });
}

function initScrollEffects() {
  const backdrop = document.getElementById("landingScrollBackdrop");
  const topbar = document.getElementById("mainTopbar");

  const onScroll = () => {
    const y = window.scrollY || 0;
    if (backdrop) {
      const ratio = Math.min(1, y / Math.max(window.innerHeight * 0.8, 300));
      const alpha = (0.34 + ratio * 0.44).toFixed(2);
      const blur = (2 + ratio * 12).toFixed(1);
      backdrop.style.setProperty("--scroll-alpha", alpha);
      backdrop.style.setProperty("--scroll-blur", `${blur}px`);
    }
    if (topbar) {
      topbar.classList.toggle("scrolled", y > 24);
    }
  };

  window.addEventListener("scroll", onScroll, { passive: true });
  onScroll();
}

function applyRolePermissions(role) {
  const isLibrarian = role === "librarian";
  const isTeacher = role === "teacher";
  const isStaff = isLibrarian || isTeacher;

  // 1. Navbar tabs: Analytics tab is for Teachers & Librarians only
  const analyticsTabBtn = document.querySelector('.tab-btn[data-tab="analytics"]');
  if (analyticsTabBtn) analyticsTabBtn.classList.toggle("hidden", !isStaff);

  // 2. Technical DB / API status pills: Librarian/Admin only
  document.getElementById("dbStatusPill")?.classList.toggle("hidden", !isLibrarian);
  document.getElementById("apiKeysPill")?.classList.toggle("hidden", !isLibrarian);

  // 3. QR Circulation Desk: Librarian only (expand book catalog full-width for Students/Teachers)
  document.getElementById("qrDeskBox")?.classList.toggle("hidden", !isLibrarian);
  const libGrid = document.getElementById("libraryLayoutGrid");
  if (libGrid) {
    libGrid.style.gridTemplateColumns = isLibrarian ? "" : "1fr";
  }

  // 4. Analytics & Management forms: Role-exclusive visibility
  const adminForms = document.querySelector(".three-col-forms");
  if (adminForms) adminForms.classList.toggle("hidden", !isStaff);
  document.getElementById("addStudentForm")?.classList.toggle("hidden", !isStaff);
  document.getElementById("addBookCopyForm")?.classList.toggle("hidden", !isLibrarian);
  document.getElementById("addAwarenessForm")?.classList.toggle("hidden", !isStaff);

  // Re-render book lists so role-specific action buttons (Print QR, Import Copies) update
  if (state.openLibraryPreview.length) {
    renderOpenLibraryPreview(state.openLibraryPreview, "ok");
  }
}

function applySession(sessionData) {
  state.session = sessionData;
  if (sessionData.access_token) {
    sessionStorage.setItem("vidyasetu_token", sessionData.access_token);
  }
  sessionStorage.setItem("vidyasetu_session", JSON.stringify(sessionData));

  document.getElementById("landingGate").classList.add("hidden");
  document.getElementById("portalShell").classList.remove("hidden");
  window.scrollTo({ top: 0, behavior: "instant" });

  const roleCap = sessionData.role.charAt(0).toUpperCase() + sessionData.role.slice(1);
  const purposeText = PURPOSE_LABELS[sessionData.purpose] || sessionData.purpose;
  document.getElementById("userRolePill").textContent =
    `${roleCap}: ${sessionData.display_name} • ${purposeText}`;

  if (sessionData.usn) {
    const usnInput = document.getElementById("scanUsnInput");
    const usnSelect = document.getElementById("scanUsnSelect");
    if (usnInput) usnInput.value = sessionData.usn;
    if (usnSelect) usnSelect.value = sessionData.usn;
  }

  applyRolePermissions(sessionData.role);

  let targetTab = sessionData.recommended_tab || "awareness";
  if (sessionData.role === "student" && targetTab === "analytics") {
    targetTab = "awareness";
  }
  switchTab(targetTab);
}

function showLandingGate(showAuthPage = false) {
  sessionStorage.removeItem("vidyasetu_token");
  sessionStorage.removeItem("vidyasetu_session");
  state.session = null;
  document.getElementById("portalShell").classList.add("hidden");
  document.getElementById("landingGate").classList.remove("hidden");
  document.getElementById("landingHeroSection").classList.toggle("hidden", showAuthPage);
  document.getElementById("authSection").classList.toggle("hidden", !showAuthPage);
  window.scrollTo({ top: 0, behavior: "instant" });
}

const CATEGORY_LABELS = {
  scholarship: "Scholarship & Aid",
  e_learning: "Free E-Learning",
  stem_innovation: "STEM & Innovation",
  digital_safety: "Digital Safety",
  career_exam: "Career & Exam Prep",
  health_welfare: "Health & Welfare",
};

const SOURCE_LABELS = {
  diksha: "DIKSHA",
  ncert: "NCERT ePathshala",
  ndli: "NDLI",
  swayam: "SWAYAM",
  nptel: "NPTEL",
  openalex: "OpenAlex Paper",
  doab: "DOAB Textbook",
  gutendex: "Gutendex Ebook",
};

function showToast(message, isError = false) {
  const box = document.getElementById("toastBox");
  const el = document.createElement("div");
  el.className = `toast ${isError ? "error" : ""}`;
  el.textContent = message;
  box.appendChild(el);
  setTimeout(() => el.remove(), 4200);
}

function openModal(html) {
  const overlay = document.getElementById("modalOverlay");
  document.getElementById("modalBody").innerHTML = html;
  overlay.classList.remove("hidden");
}

function closeModal() {
  document.getElementById("modalOverlay").classList.add("hidden");
  document.getElementById("modalBody").innerHTML = "";
}

function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.tab === tabName);
  });
  document.querySelectorAll(".tab-panel").forEach((panel) => {
    panel.classList.toggle("active", panel.id === `tab-${tabName}`);
  });
  if (tabName === "analytics") {
    loadAnalytics();
    loadLoans();
  }
}

// ===========================================================================
// Health & Reference Data
// ===========================================================================
async function loadHealth() {
  const dbPill = document.getElementById("dbStatusPill");
  const apiPill = document.getElementById("apiKeysPill");
  const banner = document.getElementById("setupBanner");

  try {
    const info = await apiRequest("/health");
    dbPill.textContent = info.db_label || info.db_mode;
    dbPill.className = `pill ${info.db_mode === "sqlite_demo" ? "pill-warn" : "pill-ok"}`;

    const keys = [];
    keys.push(info.openalex_key_configured ? "OpenAlex Key: Set" : "OpenAlex: Keyless");
    keys.push(info.google_books_key_configured ? "Google Books: Set" : "Google Books: Needs Key");
    apiPill.textContent = keys.join(" | ");
    apiPill.className = `pill ${info.google_books_key_configured ? "pill-ok" : "pill-neutral"}`;

    if (info.init_error) {
      banner.textContent = info.init_error;
      banner.classList.remove("hidden");
    } else if (info.db_mode === "sqlite_demo") {
      banner.innerHTML =
        "Running in <strong>Local SQLite Demo Mode</strong>. To connect to your live Supabase PostgreSQL database, add <code>DATABASE_URL</code> (or <code>SUPABASE_URL</code> + <code>SUPABASE_KEY</code>) in <code>.env</code> and restart the server.";
      banner.classList.remove("hidden");
    } else {
      banner.classList.add("hidden");
    }
  } catch (err) {
    dbPill.textContent = "Backend Offline";
    dbPill.className = "pill pill-warn";
    showToast(`Health check failed: ${err.message}`, true);
  }
}

async function loadProgrammes() {
  const data = await apiRequest("/api/analytics/programmes");
  state.programmes = data.items || [];

  const filterIds = [
    "awarenessProgrammeFilter",
    "bookProgrammeFilter",
    "awarenessFormProgramme",
  ];
  filterIds.forEach((id) => {
    const sel = document.getElementById(id);
    if (!sel) return;
    const firstOpt = sel.options[0]?.outerHTML || '<option value="">All Classes</option>';
    sel.innerHTML =
      firstOpt +
      state.programmes
        .map(
          (p) =>
            `<option value="${escapeHtml(p.code)}">${escapeHtml(p.code)} — ${escapeHtml(p.programme_name)}</option>`
        )
        .join("");
  });

  ["studentFormProgramme", "bookFormProgramme"].forEach((id) => {
    const sel = document.getElementById(id);
    if (!sel) return;
    sel.innerHTML = state.programmes
      .map(
        (p) =>
          `<option value="${escapeHtml(p.code)}">${escapeHtml(p.code)} — ${escapeHtml(p.programme_name)}</option>`
      )
      .join("");
  });
}

async function loadStudents() {
  const data = await apiRequest("/api/lending/students");
  state.students = data.items || [];
  const select = document.getElementById("scanUsnSelect");
  select.innerHTML =
    '<option value="">-- Choose Registered Student --</option>' +
    state.students
      .map(
        (s) =>
          `<option value="${escapeHtml(s.usn)}">${escapeHtml(s.usn)} — ${escapeHtml(s.full_name)} (${escapeHtml(s.branch_code || "")})</option>`
      )
      .join("");
  if (state.students.length > 0 && !document.getElementById("scanUsnInput").value) {
    select.value = state.students[0].usn;
    document.getElementById("scanUsnInput").value = state.students[0].usn;
  }
}

// ===========================================================================
// Tab 1: Student Awareness Hub
// ===========================================================================
async function loadAwareness() {
  const q = document.getElementById("awarenessSearchInput").value.trim();
  const category = document.getElementById("awarenessCategoryFilter").value;
  const programme = document.getElementById("awarenessProgrammeFilter").value;

  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (category) params.set("category", category);
  if (programme) params.set("programme", programme);

  const data = await apiRequest(`/api/awareness?${params.toString()}`);
  state.awarenessItems = data.items || [];
  renderAwareness(state.awarenessItems);
  return state.awarenessItems.length;
}

function renderAwareness(items) {
  const grid = document.getElementById("awarenessGrid");
  if (!items.length) {
    grid.innerHTML = '<div class="panel-box">No awareness programs matched your search.</div>';
    return;
  }

  grid.innerHTML = items
    .map(
      (item, idx) => `
      <article class="card">
        <div class="card-meta-row">
          <span class="badge badge-teal">${escapeHtml(CATEGORY_LABELS[item.category] || item.category)}</span>
          ${
            item.target_branch_code
              ? `<span class="badge">${escapeHtml(item.target_branch_code)}</span>`
              : '<span class="badge">All Classes</span>'
          }
        </div>
        <h3>${escapeHtml(item.title)}</h3>
        <p>${escapeHtml(item.summary)}</p>
        <p class="small"><strong>Benefits:</strong> ${escapeHtml(item.benefits)}</p>
        <div class="card-footer">
          <button type="button" class="btn btn-primary btn-sm" data-awareness-idx="${idx}">View Eligibility &amp; Steps</button>
          <a class="btn btn-outline btn-sm" href="${safeUrl(item.official_url)}" target="_blank" rel="noopener">Official Portal &rarr;</a>
        </div>
      </article>
    `
    )
    .join("");
}

function showAwarenessModal(idx) {
  const item = state.awarenessItems[idx];
  if (!item) return;
  openModal(`
    <span class="badge badge-teal">${escapeHtml(CATEGORY_LABELS[item.category] || item.category)}</span>
    <h2 style="margin-top:0.5rem;color:var(--primary)">${escapeHtml(item.title)}</h2>
    <p>${escapeHtml(item.summary)}</p>
    <h4>Who is Eligible?</h4>
    <p>${escapeHtml(item.eligibility)}</p>
    <h4>Benefits / Support</h4>
    <p>${escapeHtml(item.benefits)}</p>
    <h4>Step-by-Step Action Checklist</h4>
    <p>${escapeHtml(item.action_steps)}</p>
    <div style="margin-top:1.1rem;display:flex;gap:0.6rem;flex-wrap:wrap;">
      <a class="btn btn-accent" href="${safeUrl(item.official_url)}" target="_blank" rel="noopener">Visit Official Government Portal &rarr;</a>
      <button type="button" class="btn btn-outline" id="jumpLibraryFromAwareness">Find Prep Books in Main Library</button>
    </div>
  `);
  document.getElementById("jumpLibraryFromAwareness")?.addEventListener("click", () => {
    closeModal();
    switchTab("library");
  });
}

// ===========================================================================
// Tab 2: Main Library Catalog & QR Desk
// ===========================================================================
async function loadBooks() {
  const q = document.getElementById("bookSearchInput").value.trim();
  const programme = document.getElementById("bookProgrammeFilter").value;
  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (programme) params.set("programme", programme);

  const data = await apiRequest(`/api/books/search?${params.toString()}`);
  const physical = data.physical_copies || [];
  const openLib = data.open_library_preview || [];
  state.openLibraryPreview = openLib;

  document.getElementById("physicalCount").textContent = String(physical.length);

  const filterStrip = document.getElementById("bookDetectedFilters");
  const detected = data.detected_filters || [];
  if (filterStrip) {
    if (detected.length) {
      filterStrip.innerHTML =
        '<span class="small muted">Smart Filters Detected:</span>' +
        detected
          .map((f) => `<span class="badge badge-teal">${escapeHtml(f.label)}: ${escapeHtml(f.value)}</span>`)
          .join("");
      filterStrip.classList.remove("hidden");
    } else {
      filterStrip.innerHTML = "";
      filterStrip.classList.add("hidden");
    }
  }

  const physSection = document.getElementById("physicalBooksSection");
  if (q && physical.length === 0 && openLib.length > 0) {
    physSection.classList.add("hidden");
  } else {
    physSection.classList.remove("hidden");
    renderPhysicalBooks(physical);
  }
  renderOpenLibraryPreview(openLib, data.open_library_status);
  return physical.length + openLib.length;
}

function getBookWebsiteUrl(book) {
  const pub = String(book.publisher_name || "").toLowerCase();
  const title = String(book.title || "").toLowerCase();
  if (pub.includes("karnataka") || pub.includes("ktbs") || title.includes("karnataka") || title.includes("sslc")) {
    return "https://ktbs.kar.nic.in/";
  }
  if (pub.includes("ncert")) {
    return "https://epathshala.nic.in/";
  }
  if (book.open_library_url) {
    return book.open_library_url;
  }
  if (book.isbn_13) {
    return `https://openlibrary.org/isbn/${encodeURIComponent(book.isbn_13)}`;
  }
  return `https://openlibrary.org/search?q=${encodeURIComponent(book.title || "")}`;
}

function renderPhysicalBooks(items) {
  const container = document.getElementById("physicalBooksList");
  if (!items.length) {
    container.innerHTML =
      '<div class="small muted">No physical copies matched in Main Library. Try another search or check web results above.</div>';
    return;
  }

  container.innerHTML = items
    .map((b) => {
      const avail = Number(b.available_copies || 0);
      const total = Number(b.total_copies || 0);
      const availBadge =
        avail > 0
          ? `<span class="badge badge-teal">${avail} / ${total} Available</span>`
          : `<span class="badge badge-red">0 / ${total} Checked Out</span>`;
      const cover = b.cover_url
        ? `<img class="book-cover" src="${safeUrl(b.cover_url)}" alt="Cover" loading="lazy" />`
        : `<div class="book-cover-placeholder">${escapeHtml(b.branch_code || "BOOK")}</div>`;
      const websiteUrl = getBookWebsiteUrl(b);

      return `
        <div class="book-row">
          ${cover}
          <div class="book-info">
            <div class="card-meta-row">
              <span class="badge">${escapeHtml(b.branch_code)}</span>
              ${availBadge}
              <span class="small muted">QR: <code>${escapeHtml(b.qr_code_token)}</code></span>
            </div>
            <h4>${escapeHtml(b.title)}</h4>
            <div class="small muted">
              ${escapeHtml(b.authors)} &bull; ${escapeHtml(b.publisher_name || "Library Press")}
              ${b.isbn_13 ? ` &bull; ISBN ${escapeHtml(b.isbn_13)}` : ""}
            </div>
            <div class="book-actions">
              <a class="btn btn-teal btn-sm" href="${safeUrl(websiteUrl)}" target="_blank" rel="noopener">Open Book Website &rarr;</a>
              <button type="button" class="btn btn-primary btn-sm" data-book-detail="${b.book_id}">Details &amp; Google Preview</button>
              ${
                state.session?.role === "librarian"
                  ? `<button type="button" class="btn btn-outline btn-sm"
                      data-qr-token="${escapeHtml(b.qr_code_token)}"
                      data-qr-title="${escapeHtml(b.title)}"
                      data-qr-branch="${escapeHtml(b.branch_code)}">
                      Print / Download QR
                    </button>
                    <button type="button" class="btn btn-accent btn-sm" data-quick-scan="${escapeHtml(b.qr_code_token)}">
                      Use in QR Desk
                    </button>`
                  : ""
              }
            </div>
          </div>
        </div>
      `;
    })
    .join("");
}

function renderOpenLibraryPreview(items, statusMsg) {
  const section = document.getElementById("openLibrarySection");
  const container = document.getElementById("openLibraryList");
  if (!items.length) {
    section.classList.add("hidden");
    container.innerHTML = "";
    return;
  }

  section.classList.remove("hidden");
  container.innerHTML =
    `<p class="small muted">Web search status: ${escapeHtml(statusMsg)}</p>` +
    items
      .map((item, idx) => {
        const isGoogle = item.source_provider === "google_books";
        const sourceLabel = isGoogle ? "Google Books" : "Open Library";
        const cover = item.cover_url
          ? `<img class="book-cover" src="${safeUrl(item.cover_url)}" alt="Cover" loading="lazy" />`
          : `<div class="book-cover-placeholder">${isGoogle ? "GOOGLE" : "OPEN LIB"}</div>`;
        return `
          <div class="book-row">
            ${cover}
            <div class="book-info">
              <span class="badge badge-amber">${sourceLabel}</span>
              <h4>${escapeHtml(item.title)}</h4>
              <div class="small muted">
                ${escapeHtml(item.authors_text || "")}
                ${item.publisher_name ? ` &bull; ${escapeHtml(item.publisher_name)}` : ""}
                ${item.pub_year ? ` (${escapeHtml(item.pub_year)})` : ""}
                ${item.isbn_13 ? ` &bull; ISBN ${escapeHtml(item.isbn_13)}` : ""}
              </div>
              <div class="book-actions">
                <a class="btn btn-teal btn-sm" href="${safeUrl(getBookWebsiteUrl(item))}" target="_blank" rel="noopener">Open Book Website &rarr;</a>
                ${
                  state.session?.role === "librarian"
                    ? `<button type="button" class="btn btn-outline btn-sm" data-import-ol="${idx}">+ Add 3 Copies to Main Library</button>`
                    : ""
                }
              </div>
            </div>
          </div>
        `;
      })
      .join("");
}

async function importOpenLibraryBook(idx) {
  const item = state.openLibraryPreview[idx];
  if (!item) return;
  const selectedProg = document.getElementById("bookProgrammeFilter").value || "CLS10";
  try {
    await apiRequest("/api/books/import", {
      method: "POST",
      body: JSON.stringify({
        title: item.title,
        authors: item.authors || ["Unknown Author"],
        isbn_13: item.isbn_13 || null,
        publisher_name: item.publisher_name || "Open Library",
        pub_year: item.pub_year || null,
        cover_url: item.cover_url || null,
        source_provider: "openlibrary",
        programme_code: selectedProg,
        add_physical_copies: 3,
      }),
    });
    showToast(`Added "${item.title}" to Main Library (${selectedProg})!`);
    await loadBooks();
  } catch (err) {
    showToast(`Import failed: ${err.message}`, true);
  }
}

async function showBookDetailModal(bookId) {
  openModal('<p class="muted">Loading book details and live Google Books preview...</p>');
  try {
    const data = await apiRequest(`/api/books/${bookId}/detail`);
    const b = data.book;
    const gp = data.google_books_preview || {};
    const copiesHtml = (b.copies || [])
      .map(
        (c) =>
          `<li><code>${escapeHtml(c.qr_code_token)}</code> (${escapeHtml(c.branch_code)}): <strong>${c.available_copies}/${c.total_copies} available</strong></li>`
      )
      .join("");

    let googleHtml = "";
    if (gp.available) {
      googleHtml = `
        <div style="margin-top:1rem;padding:0.85rem;background:#f8fafc;border:1px solid var(--border);border-radius:10px;">
          <span class="badge badge-amber">Live Google Books Preview (Not Stored in DB)</span>
          <p style="margin-top:0.5rem;">${escapeHtml(gp.description || "")}</p>
          <p class="small muted">Pages: ${escapeHtml(gp.page_count || "N/A")} &bull; Viewability: ${escapeHtml(gp.viewability || "N/A")}</p>
          ${
            gp.preview_link
              ? `<a class="btn btn-accent btn-sm" style="margin-top:0.5rem;" href="${safeUrl(gp.preview_link)}" target="_blank" rel="noopener">Open Google Books Preview &rarr;</a>`
              : ""
          }
        </div>
      `;
    } else {
      googleHtml = `<p class="small muted" style="margin-top:0.9rem;">${escapeHtml(gp.message || "No Google Books preview available.")}</p>`;
    }

    openModal(`
      <div style="display:flex;gap:1rem;align-items:flex-start;">
        ${
          b.cover_url
            ? `<img class="book-cover" style="width:86px;height:122px;" src="${safeUrl(b.cover_url)}" alt="Cover" />`
            : ""
        }
        <div>
          <h2 style="margin:0 0 0.3rem;color:var(--primary);">${escapeHtml(b.title)}</h2>
          <p class="muted">${escapeHtml(b.authors || "")} &bull; ${escapeHtml(b.publisher_name || "")}</p>
          <p class="small muted">ISBN-13: ${escapeHtml(b.isbn_13 || "N/A")} &bull; Source: ${escapeHtml(b.source_provider)}</p>
        </div>
      </div>
      <h4 style="margin-bottom:0.35rem;">Physical Shelf Copies</h4>
      <ul>${copiesHtml || "<li>Catalog-only entry (no physical shelf copies added yet).</li>"}</ul>
      ${googleHtml}
    `);
  } catch (err) {
    openModal(`<p style="color:var(--danger);">${escapeHtml(err.message)}</p>`);
  }
}

function showQrStickerModal(token, title, branch) {
  openModal(`
    <h3 style="margin-top:0;color:var(--primary);">Printable Library QR Sticker</h3>
    <div class="qr-sticker-preview">
      <canvas id="qrStickerCanvas"></canvas>
    </div>
    <div style="display:flex;gap:0.6rem;justify-content:center;margin-top:1rem;flex-wrap:wrap;">
      <button type="button" class="btn btn-primary" id="downloadQrPngBtn">Download PNG Sticker</button>
      <button type="button" class="btn btn-outline" id="printQrStickerBtn">Print Label</button>
    </div>
    <p class="small muted" style="text-align:center;margin-top:0.7rem;">
      Tip: Click "Download PNG Sticker" and test it immediately with "Scan QR Image File" on the Circulation Desk!
    </p>
  `);

  const canvas = document.getElementById("qrStickerCanvas");
  drawQrStickerCanvas(canvas, token, title, branch);
  document.getElementById("downloadQrPngBtn").addEventListener("click", () => {
    downloadCanvasPng(canvas, `${token}.png`);
  });
  document.getElementById("printQrStickerBtn").addEventListener("click", () => window.print());
}

async function processQrScan(token) {
  const usn =
    document.getElementById("scanUsnInput").value.trim() ||
    document.getElementById("scanUsnSelect").value;
  const resultBox = document.getElementById("scanResultBox");

  if (!usn) {
    showToast("Select or enter a Student ID / USN before scanning.", true);
    return;
  }

  try {
    const res = await apiRequest("/api/lending/scan", {
      method: "POST",
      body: JSON.stringify({ qr_code_token: token, usn }),
    });
    const verb = res.action === "returned" ? "RETURNED (Checked In)" : "CHECKED OUT";
    resultBox.className = "scan-result";
    resultBox.innerHTML = `
      <strong>${verb}</strong><br/>
      Book: <strong>${escapeHtml(res.book_title)}</strong><br/>
      Student: <code>${escapeHtml(res.usn)}</code> &bull; Token: <code>${escapeHtml(res.qr_code_token)}</code><br/>
      Live Stock: <strong>${res.available_copies} / ${res.total_copies} available</strong>
    `;
    resultBox.classList.remove("hidden");
    showToast(`${verb}: ${res.book_title}`);
    await loadBooks();
  } catch (err) {
    resultBox.className = "scan-result error";
    resultBox.textContent = err.message;
    resultBox.classList.remove("hidden");
    showToast(err.message, true);
  }
}

// ===========================================================================
// Tab 3: Open-Access E-Library
// ===========================================================================
async function loadResources() {
  const q = document.getElementById("resourceSearchInput").value.trim();
  const source = document.getElementById("resourceSourceFilter").value;
  const refresh = document.getElementById("resourceRefreshCheck").checked;

  const params = new URLSearchParams();
  if (q) params.set("q", q);
  if (source) params.set("source", source);
  if (refresh) params.set("refresh", "true");

  const data = await apiRequest(`/api/resources/search?${params.toString()}`);
  renderIndianPortalStrip(data.indian_portal_links || []);
  renderExternalFetchStatus(data.external_status || {}, data.cache_hit_count);
  renderResources(data.items || []);
  return (data.items || []).length;
}

function renderIndianPortalStrip(links) {
  const strip = document.getElementById("indianPortalStrip");
  strip.innerHTML = links
    .map(
      (l) => `
      <a class="portal-link-card" href="${safeUrl(l.url)}" target="_blank" rel="noopener">
        <span class="badge badge-amber" style="align-self:flex-start;">${escapeHtml(l.badge)}</span>
        <strong>${escapeHtml(l.portal)} &rarr;</strong>
        <span>${escapeHtml(l.description)}</span>
      </a>
    `
    )
    .join("");
}

function renderExternalFetchStatus(statusObj, count) {
  const box = document.getElementById("externalFetchStatus");
  const entries = Object.entries(statusObj);
  if (!entries.length) {
    box.classList.add("hidden");
    return;
  }
  box.innerHTML =
    `<strong>Cache-First Result (${count} items):</strong> ` +
    entries.map(([k, v]) => `<code>${escapeHtml(k)}: ${escapeHtml(v)}</code>`).join(" ");
  box.classList.remove("hidden");
}

function renderResources(items) {
  const grid = document.getElementById("resourcesGrid");
  if (!items.length) {
    grid.innerHTML =
      '<div class="panel-box">No e-library resources found. Enter a search query (e.g., "physics", "database", "sherlock") to query OpenAlex, DOAB &amp; Gutendex!</div>';
    return;
  }

  grid.innerHTML = items
    .map((item) => {
      const canProxyRead =
        item.pdf_or_epub_url &&
        (item.pdf_or_epub_url.includes("gutenberg.org") || item.source_type === "gutendex");
      const label = SOURCE_LABELS[item.source_type] || item.source_type;

      return `
        <article class="card">
          <div class="card-meta-row">
            <span class="badge badge-teal">${escapeHtml(label)}</span>
            ${item.pub_year ? `<span class="badge">${escapeHtml(item.pub_year)}</span>` : ""}
          </div>
          <h4>${escapeHtml(item.title)}</h4>
          <p class="small"><strong>By:</strong> ${escapeHtml(item.authors_summary || "Open Contributor")}</p>
          <p>${escapeHtml((item.abstract_text || "").slice(0, 220))}${item.abstract_text && item.abstract_text.length > 220 ? "..." : ""}</p>
          <div class="card-footer">
            <a class="btn btn-primary btn-sm" href="${safeUrl(item.access_url)}" target="_blank" rel="noopener">Open Resource &rarr;</a>
            ${
              item.pdf_or_epub_url
                ? `<a class="btn btn-outline btn-sm" href="${safeUrl(item.pdf_or_epub_url)}" target="_blank" rel="noopener">PDF / File</a>`
                : ""
            }
            ${
              canProxyRead
                ? `<button type="button" class="btn btn-accent btn-sm" data-read-url="${escapeHtml(item.pdf_or_epub_url)}" data-read-title="${escapeHtml(item.title)}">Read In-Browser</button>`
                : ""
            }
          </div>
        </article>
      `;
    })
    .join("");
}

async function openReaderModal(url, title) {
  openModal(`<h3 style="margin-top:0;">${escapeHtml(title)}</h3><p class="muted">Loading text via reader proxy...</p>`);
  try {
    const data = await apiRequest(`/api/resources/reader-proxy?url=${encodeURIComponent(url)}`);
    openModal(`
      <h3 style="margin-top:0;color:var(--primary);">${escapeHtml(title)}</h3>
      <p class="small muted">Source: <a href="${safeUrl(data.url)}" target="_blank" rel="noopener">${escapeHtml(data.url)}</a>${data.truncated ? " (Showing first 65,000 characters)" : ""}</p>
      <div class="reader-pre">${escapeHtml(data.content)}</div>
    `);
  } catch (err) {
    openModal(`<p style="color:var(--danger);">${escapeHtml(err.message)}</p>`);
  }
}

// ===========================================================================
// Tab 4: Dashboard & SQL Analytics
// ===========================================================================
async function loadAnalytics() {
  const minLoans = Number(document.getElementById("minLoansInput").value || 1);
  const data = await apiRequest(`/api/analytics/summary?min_loans=${minLoans}`);
  const k = data.kpis || {};

  const kpiCards = [
    ["Library Titles", k.total_titles ?? 0],
    ["Physical Copies", k.total_copies ?? 0],
    ["Available Copies", k.available_copies ?? 0],
    ["Active Loans", k.active_loans ?? 0],
    ["Overdue Loans", k.overdue_loans ?? 0],
    ["Cached E-Resources", k.digital_resources ?? 0],
    ["Awareness Guides", k.awareness_programs ?? 0],
    ["Registered Students", k.registered_students ?? 0],
  ];

  document.getElementById("kpiGrid").innerHTML = kpiCards
    .map(
      ([label, val]) => `
      <div class="kpi-card">
        <div class="kpi-label">${escapeHtml(label)}</div>
        <div class="kpi-value">${escapeHtml(val)}</div>
      </div>
    `
    )
    .join("");

  const branchBody = document.querySelector("#branchInventoryTable tbody");
  branchBody.innerHTML = (data.branch_inventory || [])
    .map(
      (r) => `
      <tr>
        <td><code>${escapeHtml(r.branch_code)}</code></td>
        <td>${escapeHtml(r.programme_name)}</td>
        <td>${escapeHtml(r.distinct_titles)}</td>
        <td><strong>${escapeHtml(r.available_copies)} / ${escapeHtml(r.total_copies)}</strong></td>
        <td>${escapeHtml(r.checked_out_copies)}</td>
      </tr>
    `
    )
    .join("");

  const heavyBody = document.querySelector("#heavyBorrowersTable tbody");
  const borrowers = data.heavy_borrowers || [];
  heavyBody.innerHTML = borrowers.length
    ? borrowers
        .map(
          (b) => `
        <tr>
          <td><code>${escapeHtml(b.usn)}</code></td>
          <td>${escapeHtml(b.full_name)}</td>
          <td>${escapeHtml(b.branch_code)}</td>
          <td>${escapeHtml(b.total_loans)}</td>
          <td>${escapeHtml(b.active_loans)}</td>
          <td>${Number(b.overdue_loans) > 0 ? `<span class="badge badge-red">${b.overdue_loans}</span>` : "0"}</td>
        </tr>
      `
        )
        .join("")
    : '<tr><td colspan="6" class="muted">No borrowers match this threshold.</td></tr>';
}

async function loadLoans() {
  const activeOnly = document.getElementById("activeLoansOnlyCheck").checked;
  const overdueOnly = document.getElementById("overdueOnlyCheck").checked;
  const data = await apiRequest(`/api/lending/loans?active_only=${activeOnly}&overdue_only=${overdueOnly}`);
  const tbody = document.querySelector("#loansTable tbody");
  const items = data.items || [];

  tbody.innerHTML = items.length
    ? items
        .map((l) => {
          const returned = Boolean(l.returned_at);
          let statusBadge = '<span class="badge badge-teal">Returned</span>';
          if (!returned) {
            statusBadge = l.is_overdue
              ? `<span class="badge badge-red">Overdue (${l.days_overdue}d)</span>`
              : '<span class="badge badge-amber">Active Loan</span>';
          }
          const dueShort = String(l.due_date || "").slice(0, 10);
          return `
            <tr>
              <td><code>${escapeHtml(l.qr_code_token)}</code></td>
              <td>${escapeHtml(l.book_title)}</td>
              <td>${escapeHtml(l.student_name)} (<code>${escapeHtml(l.usn)}</code>)</td>
              <td>${escapeHtml(dueShort)}</td>
              <td>${statusBadge}</td>
              <td>
                ${
                  !returned && state.session?.role === "librarian"
                    ? `<button type="button" class="btn btn-outline btn-sm" data-return-token="${escapeHtml(l.qr_code_token)}" data-return-usn="${escapeHtml(l.usn)}">Mark Returned</button>`
                    : "&mdash;"
                }
              </td>
            </tr>
          `;
        })
        .join("")
    : '<tr><td colspan="6" class="muted">No matching lending records.</td></tr>';
}

// ===========================================================================
// Global Search, Autocomplete Dropdown & Recent Searches
// ===========================================================================
const RECENT_SEARCHES_KEY = "vidyasetu_recent_searches";

function getRecentSearches() {
  try {
    return JSON.parse(localStorage.getItem(RECENT_SEARCHES_KEY) || "[]");
  } catch {
    return [];
  }
}

function saveRecentSearch(query) {
  const q = query.trim();
  if (!q) return;
  const next = [q, ...getRecentSearches().filter((x) => x.toLowerCase() !== q.toLowerCase())].slice(0, 5);
  localStorage.setItem(RECENT_SEARCHES_KEY, JSON.stringify(next));
}

function hideSuggestDropdown() {
  const dd = document.getElementById("globalSearchDropdown");
  if (dd) dd.classList.add("hidden");
}

function renderSuggestDropdown(data) {
  const dd = document.getElementById("globalSearchDropdown");
  if (!dd) return;

  const q = (data.query || "").trim();
  const parts = [];

  if (!q) {
    const recent = getRecentSearches();
    if (recent.length) {
      parts.push('<div class="suggest-group-title">Recent Searches</div>');
      recent.forEach((term) => {
        parts.push(
          `<button type="button" class="suggest-item" data-suggest-query="${escapeHtml(term)}">
            <span class="suggest-item-main"><strong>${escapeHtml(term)}</strong><small>Search again</small></span>
            <span class="badge">Recent</span>
          </button>`
        );
      });
    }
    const quick = data.quick_queries || [];
    if (quick.length) {
      parts.push('<div class="suggest-group-title">Popular Searches</div>');
      quick.forEach((term) => {
        parts.push(
          `<button type="button" class="suggest-item" data-suggest-query="${escapeHtml(term)}">
            <span class="suggest-item-main"><strong>${escapeHtml(term)}</strong></span>
            <span class="badge badge-amber">Try</span>
          </button>`
        );
      });
    }
  } else {
    const books = data.books || [];
    const awareness = data.awareness || [];
    const resources = data.resources || [];

    if (books.length) {
      parts.push('<div class="suggest-group-title">Main Library &amp; School Textbooks</div>');
      books.forEach((b) => {
        parts.push(
          `<button type="button" class="suggest-item" data-suggest-book="${b.book_id}">
            <span class="suggest-item-main"><strong>${escapeHtml(b.title)}</strong><small>${escapeHtml(b.subtitle)}</small></span>
            <span class="badge badge-teal">${b.available_copies}/${b.total_copies} avail</span>
          </button>`
        );
      });
    }

    if (awareness.length) {
      parts.push('<div class="suggest-group-title">Scholarships &amp; Awareness</div>');
      awareness.forEach((a) => {
        parts.push(
          `<button type="button" class="suggest-item" data-suggest-query="${escapeHtml(a.title)}" data-suggest-tab="awareness">
            <span class="suggest-item-main"><strong>${escapeHtml(a.title)}</strong><small>${escapeHtml(a.category)}</small></span>
            <span class="badge">Awareness</span>
          </button>`
        );
      });
    }

    if (resources.length) {
      parts.push('<div class="suggest-group-title">Open-Access E-Library</div>');
      resources.forEach((r) => {
        parts.push(
          `<button type="button" class="suggest-item" data-suggest-query="${escapeHtml(q)}" data-suggest-tab="elibrary">
            <span class="suggest-item-main"><strong>${escapeHtml(r.title)}</strong><small>${escapeHtml(r.source_type)}</small></span>
            <span class="badge badge-amber">E-Library</span>
          </button>`
        );
      });
    }

    parts.push(
      `<button type="button" class="suggest-item" data-suggest-query="${escapeHtml(q)}">
        <span class="suggest-item-main"><strong>Search entire web &amp; all portals for "${escapeHtml(q)}"</strong><small>Includes Open Library, Google Books, OpenAlex &amp; Gutendex</small></span>
        <span class="badge badge-teal">Enter &crarr;</span>
      </button>`
    );
  }

  dd.innerHTML = parts.join("");
  dd.classList.toggle("hidden", parts.length === 0);
}

async function runGlobalSearch(query) {
  hideSuggestDropdown();
  const qClean = query.trim();
  if (qClean) saveRecentSearch(qClean);

  document.getElementById("globalSearchInput").value = query;
  document.getElementById("globalClearBtn")?.classList.toggle("hidden", !qClean);
  document.getElementById("awarenessSearchInput").value = query;
  document.getElementById("bookSearchInput").value = query;
  document.getElementById("resourceSearchInput").value = query;

  const [awCount, bkCount, resCount] = await Promise.all([
    loadAwareness(),
    loadBooks(),
    loadResources(),
  ]);

  const banner = document.getElementById("globalSearchBanner");
  if (!qClean) {
    banner.classList.add("hidden");
    return;
  }

  // Smartly switch to the tab with the best matches if current tab has 0 hits
  const activeTab = document.querySelector(".tab-btn.active")?.dataset.tab;
  const counts = { awareness: awCount, library: bkCount, elibrary: resCount };
  if (activeTab && counts[activeTab] === 0) {
    if (bkCount > 0) switchTab("library");
    else if (awCount > 0) switchTab("awareness");
    else if (resCount > 0) switchTab("elibrary");
  }

  banner.innerHTML = `
    <span>
      Cross-portal results for <strong>"${escapeHtml(qClean)}"</strong>:
      <strong>${awCount}</strong> Awareness Guides &bull;
      <strong>${bkCount}</strong> Library &amp; Web Books &bull;
      <strong>${resCount}</strong> E-Library Resources
    </span>
    <span style="display:flex;gap:0.4rem;flex-wrap:wrap;">
      <button type="button" class="chip-btn" data-jump-tab="awareness">Awareness (${awCount})</button>
      <button type="button" class="chip-btn" data-jump-tab="library">Main Library (${bkCount})</button>
      <button type="button" class="chip-btn" data-jump-tab="elibrary">E-Library (${resCount})</button>
    </span>
  `;
  banner.classList.remove("hidden");
}

function bindEvents() {
  // Tabs & Jump buttons
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => switchTab(btn.dataset.tab));
  });
  document.body.addEventListener("click", (e) => {
    const jump = e.target.closest("[data-jump-tab]");
    if (jump) {
      switchTab(jump.dataset.jumpTab);
    }
  });

  // Modal close
  document.getElementById("modalCloseBtn").addEventListener("click", closeModal);
  document.getElementById("modalOverlay").addEventListener("click", (e) => {
    if (e.target.id === "modalOverlay") closeModal();
  });

  // Global search, live autocomplete, keyboard navigation & `/` shortcut
  const globalInput = document.getElementById("globalSearchInput");
  const globalClearBtn = document.getElementById("globalClearBtn");
  const dropdown = document.getElementById("globalSearchDropdown");
  let suggestTimer = null;
  let activeSuggestIdx = -1;

  const triggerSuggest = async () => {
    try {
      const data = await apiRequest(`/api/search/suggest?q=${encodeURIComponent(globalInput.value.trim())}`);
      activeSuggestIdx = -1;
      renderSuggestDropdown(data);
    } catch {
      hideSuggestDropdown();
    }
  };

  globalInput.addEventListener("focus", triggerSuggest);
  globalInput.addEventListener("input", () => {
    globalClearBtn?.classList.toggle("hidden", !globalInput.value.trim());
    clearTimeout(suggestTimer);
    suggestTimer = setTimeout(triggerSuggest, 220);
  });

  globalInput.addEventListener("keydown", (e) => {
    const items = dropdown.querySelectorAll(".suggest-item");
    if (!items.length || dropdown.classList.contains("hidden")) return;
    if (e.key === "ArrowDown") {
      e.preventDefault();
      activeSuggestIdx = (activeSuggestIdx + 1) % items.length;
      items.forEach((el, idx) => el.classList.toggle("active", idx === activeSuggestIdx));
    } else if (e.key === "ArrowUp") {
      e.preventDefault();
      activeSuggestIdx = (activeSuggestIdx - 1 + items.length) % items.length;
      items.forEach((el, idx) => el.classList.toggle("active", idx === activeSuggestIdx));
    } else if (e.key === "Enter" && activeSuggestIdx >= 0) {
      e.preventDefault();
      items[activeSuggestIdx].click();
    } else if (e.key === "Escape") {
      hideSuggestDropdown();
    }
  });

  dropdown.addEventListener("click", async (e) => {
    const btn = e.target.closest(".suggest-item");
    if (!btn) return;
    if (btn.dataset.suggestBook) {
      hideSuggestDropdown();
      switchTab("library");
      await showBookDetailModal(Number(btn.dataset.suggestBook));
      return;
    }
    if (btn.dataset.suggestQuery !== undefined) {
      await runGlobalSearch(btn.dataset.suggestQuery);
      if (btn.dataset.suggestTab) switchTab(btn.dataset.suggestTab);
    }
  });

  globalClearBtn?.addEventListener("click", () => {
    globalInput.value = "";
    runGlobalSearch("");
    globalInput.focus();
  });

  document.addEventListener("click", (e) => {
    if (!e.target.closest(".search-input-shell")) hideSuggestDropdown();
  });

  document.addEventListener("keydown", (e) => {
    if (
      e.key === "/" &&
      !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName || "") &&
      !document.getElementById("portalShell").classList.contains("hidden")
    ) {
      e.preventDefault();
      globalInput.focus();
    }
  });

  document.getElementById("globalSearchForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    await runGlobalSearch(globalInput.value);
  });

  // Awareness filter & modal
  document.getElementById("awarenessSearchBtn").addEventListener("click", loadAwareness);
  document.getElementById("awarenessSearchInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      loadAwareness();
    }
  });
  document.getElementById("awarenessCategoryFilter").addEventListener("change", loadAwareness);
  document.getElementById("awarenessProgrammeFilter").addEventListener("change", loadAwareness);
  document.getElementById("awarenessGrid").addEventListener("click", (e) => {
    const btn = e.target.closest("[data-awareness-idx]");
    if (btn) showAwarenessModal(Number(btn.dataset.awarenessIdx));
  });

  // Main Library search & actions
  document.getElementById("bookSearchBtn").addEventListener("click", loadBooks);
  document.getElementById("bookSearchInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      loadBooks();
    }
  });
  document.querySelectorAll("[data-book-query]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("bookSearchInput").value = btn.dataset.bookQuery;
      loadBooks();
    });
  });
  document.getElementById("bookProgrammeFilter").addEventListener("change", loadBooks);
  document.getElementById("physicalBooksList").addEventListener("click", (e) => {
    const detailBtn = e.target.closest("[data-book-detail]");
    if (detailBtn) showBookDetailModal(Number(detailBtn.dataset.bookDetail));

    const qrBtn = e.target.closest("[data-qr-token]");
    if (qrBtn) {
      showQrStickerModal(qrBtn.dataset.qrToken, qrBtn.dataset.qrTitle, qrBtn.dataset.qrBranch);
    }

    const scanBtn = e.target.closest("[data-quick-scan]");
    if (scanBtn) {
      document.getElementById("scanTokenInput").value = scanBtn.dataset.quickScan;
      showToast(`Token ${scanBtn.dataset.quickScan} loaded into QR Desk`);
    }
  });

  document.getElementById("openLibraryList").addEventListener("click", (e) => {
    const impBtn = e.target.closest("[data-import-ol]");
    if (impBtn) importOpenLibraryBook(Number(impBtn.dataset.importOl));
  });

  // QR Desk
  document.getElementById("scanUsnSelect").addEventListener("change", (e) => {
    if (e.target.value) document.getElementById("scanUsnInput").value = e.target.value;
  });
  document.querySelectorAll("[data-token]").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.getElementById("scanTokenInput").value = btn.dataset.token;
    });
  });
  document.getElementById("manualScanForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const token = document.getElementById("scanTokenInput").value.trim();
    if (token) await processQrScan(token);
  });

  const readerBox = document.getElementById("qrReaderBox");
  const startCamBtn = document.getElementById("startCameraBtn");
  const stopCamBtn = document.getElementById("stopCameraBtn");

  startCamBtn.addEventListener("click", async () => {
    readerBox.classList.remove("hidden");
    stopCamBtn.classList.remove("hidden");
    startCamBtn.classList.add("hidden");
    await state.scanner.startCamera(
      "qrReaderBox",
      async (decoded) => {
        document.getElementById("scanTokenInput").value = decoded;
        await state.scanner.stopCamera();
        readerBox.classList.add("hidden");
        stopCamBtn.classList.add("hidden");
        startCamBtn.classList.remove("hidden");
        await processQrScan(decoded);
      },
      (errMsg) => {
        readerBox.classList.add("hidden");
        stopCamBtn.classList.add("hidden");
        startCamBtn.classList.remove("hidden");
        showToast(errMsg, true);
      }
    );
  });

  stopCamBtn.addEventListener("click", async () => {
    await state.scanner.stopCamera();
    readerBox.classList.add("hidden");
    stopCamBtn.classList.add("hidden");
    startCamBtn.classList.remove("hidden");
  });

  document.getElementById("qrFileInput").addEventListener("change", async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    readerBox.classList.remove("hidden");
    await state.scanner.scanImageFile(
      file,
      "qrReaderBox",
      async (decoded) => {
        readerBox.classList.add("hidden");
        document.getElementById("scanTokenInput").value = decoded;
        await processQrScan(decoded);
      },
      (errMsg) => {
        readerBox.classList.add("hidden");
        showToast(errMsg, true);
      }
    );
    e.target.value = "";
  });

  // E-Library
  document.getElementById("resourceSearchBtn").addEventListener("click", loadResources);
  document.getElementById("resourceSearchInput").addEventListener("keydown", (e) => {
    if (e.key === "Enter") {
      e.preventDefault();
      loadResources();
    }
  });
  document.getElementById("resourceSourceFilter").addEventListener("change", loadResources);
  document.getElementById("resourcesGrid").addEventListener("click", (e) => {
    const readBtn = e.target.closest("[data-read-url]");
    if (readBtn) openReaderModal(readBtn.dataset.readUrl, readBtn.dataset.readTitle);
  });

  // Analytics & Lending Table
  document.getElementById("refreshAnalyticsBtn").addEventListener("click", () => {
    loadAnalytics();
    loadLoans();
  });
  document.getElementById("minLoansInput").addEventListener("change", loadAnalytics);
  document.getElementById("activeLoansOnlyCheck").addEventListener("change", loadLoans);
  document.getElementById("overdueOnlyCheck").addEventListener("change", loadLoans);
  document.querySelector("#loansTable tbody").addEventListener("click", async (e) => {
    const retBtn = e.target.closest("[data-return-token]");
    if (!retBtn) return;
    try {
      const res = await apiRequest("/api/lending/scan", {
        method: "POST",
        body: JSON.stringify({
          qr_code_token: retBtn.dataset.returnToken,
          usn: retBtn.dataset.returnUsn,
        }),
      });
      showToast(`Returned "${res.book_title}" (${res.available_copies}/${res.total_copies} available)`);
      await Promise.all([loadLoans(), loadAnalytics(), loadBooks()]);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  // Admin Create Forms
  document.getElementById("addStudentForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await apiRequest("/api/lending/students", {
        method: "POST",
        body: JSON.stringify({
          usn: fd.get("usn"),
          full_name: fd.get("full_name"),
          email: fd.get("email"),
          programme_code: fd.get("programme_code"),
          semester: Number(fd.get("semester")),
        }),
      });
      showToast("Student registered!");
      e.target.reset();
      await Promise.all([loadStudents(), loadAnalytics()]);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("addBookCopyForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const authors = String(fd.get("authors") || "")
      .split(",")
      .map((a) => a.trim())
      .filter(Boolean);
    try {
      await apiRequest("/api/books/copies", {
        method: "POST",
        body: JSON.stringify({
          title: fd.get("title"),
          authors,
          isbn_13: fd.get("isbn_13") || null,
          publisher_name: fd.get("publisher_name") || "NCERT",
          programme_code: fd.get("programme_code"),
          total_copies: Number(fd.get("total_copies")),
          qr_code_token: fd.get("qr_code_token") || null,
        }),
      });
      showToast("Book & physical copies saved to Main Library!");
      e.target.reset();
      await Promise.all([loadBooks(), loadAnalytics()]);
    } catch (err) {
      showToast(err.message, true);
    }
  });

  document.getElementById("addAwarenessForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await apiRequest("/api/awareness", {
        method: "POST",
        body: JSON.stringify({
          title: fd.get("title"),
          category: fd.get("category"),
          programme_code: fd.get("programme_code") || null,
          summary: fd.get("summary"),
          eligibility: fd.get("eligibility"),
          benefits: fd.get("benefits"),
          action_steps: fd.get("action_steps"),
          official_url: fd.get("official_url"),
          is_featured: true,
        }),
      });
      showToast("Awareness notice published!");
      e.target.reset();
      await Promise.all([loadAwareness(), loadAnalytics()]);
    } catch (err) {
      showToast(err.message, true);
    }
  });
}

function bindAuthGateEvents() {
  let authMode = "login";
  const modeLoginBtn = document.getElementById("modeLoginBtn");
  const modeRegisterBtn = document.getElementById("modeRegisterBtn");
  const registerOnlyFields = document.getElementById("registerOnlyFields");
  const authSubmitBtn = document.getElementById("authSubmitBtn");
  const authNameInput = document.getElementById("authNameInput");
  const roleInputs = document.querySelectorAll('#authGateForm input[name="role"]');
  const usnInput = document.getElementById("authUsnInput");
  const pinInput = document.getElementById("authPinInput");
  const errBox = document.getElementById("authErrorBox");

  const setAuthMode = (mode) => {
    authMode = mode;
    const isReg = mode === "register";
    registerOnlyFields.classList.toggle("hidden", !isReg);
    authNameInput.required = isReg;
    modeLoginBtn.className = `btn btn-sm ${isReg ? "btn-outline" : "btn-primary"}`;
    modeRegisterBtn.className = `btn btn-sm ${isReg ? "btn-primary" : "btn-outline"}`;
    authSubmitBtn.textContent = isReg ? "Create Account & Enter Portal →" : "Sign In & Enter Portal →";
    errBox.classList.add("hidden");
  };

  modeLoginBtn.addEventListener("click", () => setAuthMode("login"));
  modeRegisterBtn.addEventListener("click", () => setAuthMode("register"));

  const syncRoleFields = () => {
    const role = document.querySelector('#authGateForm input[name="role"]:checked')?.value || "student";
    usnInput.classList.toggle("hidden", role !== "student");
    pinInput.classList.toggle("hidden", role !== "librarian");
  };
  roleInputs.forEach((r) => r.addEventListener("change", syncRoleFields));
  syncRoleFields();

  document.querySelectorAll("[data-demo-email]").forEach((btn) => {
    btn.addEventListener("click", () => {
      setAuthMode("login");
      document.getElementById("authEmailInput").value = btn.dataset.demoEmail;
      document.getElementById("authPasswordInput").value = btn.dataset.demoPass;
    });
  });

  document.getElementById("authGateForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    errBox.classList.add("hidden");
    const fd = new FormData(e.target);
    try {
      const endpoint = authMode === "register" ? "/api/auth/register" : "/api/auth/login";
      const body =
        authMode === "register"
          ? {
              email: fd.get("email"),
              password: fd.get("password"),
              full_name: fd.get("full_name"),
              role: fd.get("role"),
              purpose: fd.get("purpose"),
              usn: fd.get("usn") || null,
              librarian_pin: fd.get("librarian_pin") || null,
              custom_note: fd.get("custom_note") || null,
            }
          : {
              email: fd.get("email"),
              password: fd.get("password"),
              purpose: fd.get("purpose"),
              custom_note: fd.get("custom_note") || null,
            };

      const res = await apiRequest(endpoint, {
        method: "POST",
        body: JSON.stringify(body),
      });
      applySession(res);
      showToast(`Signed in as ${res.display_name} (${res.role})!`);
    } catch (err) {
      errBox.textContent = err.message;
      errBox.classList.remove("hidden");
    }
  });

  document.getElementById("scrollToAuthBtn").addEventListener("click", () => {
    document.getElementById("landingHeroSection").classList.add("hidden");
    document.getElementById("authSection").classList.remove("hidden");
    window.scrollTo({ top: 0, behavior: "instant" });
  });

  document.getElementById("backToLandingBtn").addEventListener("click", () => {
    document.getElementById("authSection").classList.add("hidden");
    document.getElementById("landingHeroSection").classList.remove("hidden");
    window.scrollTo({ top: 0, behavior: "instant" });
  });

  document.getElementById("switchRoleBtn").addEventListener("click", () => showLandingGate(true));
}

async function init() {
  initLogoFromLandingVideo();
  initScrollEffects();
  bindAuthGateEvents();
  bindEvents();

  const savedToken = sessionStorage.getItem("vidyasetu_token");
  const saved = sessionStorage.getItem("vidyasetu_session");
  if (savedToken && saved) {
    try {
      await apiRequest("/api/auth/me");
      applySession(JSON.parse(saved));
    } catch {
      sessionStorage.removeItem("vidyasetu_token");
      sessionStorage.removeItem("vidyasetu_session");
    }
  }

  await loadHealth();
  await Promise.all([loadProgrammes(), loadStudents()]);
  await Promise.all([loadAwareness(), loadBooks(), loadResources()]);
}

init().catch((err) => {
  showToast(`Startup error: ${err.message}`, true);
});
