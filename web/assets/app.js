(() => {
  "use strict";

  const app = document.getElementById("main");
  const toastEl = document.getElementById("toast");
  const state = {
    config: null,
    upload: null,
    jobs: [],
    pollTimer: null,
    lang: localStorage.getItem("lecture-lang") || "en",
    currentJob: null,
    jobFilter: "",
    authMode: "local",
    user: null,
    csrf: null,
    authResolved: false,
    registrationEnabled: false,
  };

  const STAGES = [
    ["Ingestion & lesson plan", ["prepar", "plann", "ingest"]],
    ["Script & diagram planning", ["generat", "script", "whiteboard"]],
    ["Rendering & narration", ["render", "narrat", "validat"]],
    ["Final assembly", ["assembl"]],
    ["Quality review", ["quality", "completed"]],
  ];

  function esc(value) {
    return String(value ?? "")
      .replaceAll("&", "&amp;")
      .replaceAll("<", "&lt;")
      .replaceAll(">", "&gt;")
      .replaceAll('"', "&quot;")
      .replaceAll("'", "&#039;");
  }

  const textOriginals = new WeakMap();
  const attributeOriginals = new WeakMap();

  function translatedText(value) {
    if (state.lang !== "ar") return value;
    const match = /^(\s*)([\s\S]*?)(\s*)$/.exec(value);
    if (!match) return value;
    const translated = window.LECTURE_AR?.[match[2]];
    return translated ? `${match[1]}${translated}${match[3]}` : value;
  }

  function applyTranslations(root = document.body) {
    if (!root) return;
    const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const nodes = [];
    while (walker.nextNode()) nodes.push(walker.currentNode);
    for (const node of nodes) {
      const parent = node.parentElement;
      if (!parent || ["SCRIPT", "STYLE"].includes(parent.tagName)) continue;
      if (!textOriginals.has(node)) textOriginals.set(node, node.nodeValue);
      const original = textOriginals.get(node);
      node.nodeValue = state.lang === "ar" ? translatedText(original) : original;
    }
    for (const el of root.querySelectorAll("[placeholder], [aria-label], [title]")) {
      let originals = attributeOriginals.get(el);
      if (!originals) {
        originals = {};
        attributeOriginals.set(el, originals);
      }
      for (const attr of ["placeholder", "aria-label", "title"]) {
        const value = el.getAttribute(attr);
        if (!value) continue;
        if (!(attr in originals)) originals[attr] = value;
        el.setAttribute(attr, state.lang === "ar" ? translatedText(originals[attr]) : originals[attr]);
      }
    }
  }

  function toast(message) {
    toastEl.textContent = message;
    toastEl.hidden = false;
    clearTimeout(toast._timer);
    toast._timer = setTimeout(() => (toastEl.hidden = true), 4200);
  }

  async function api(path, options = {}) {
    const init = { credentials: "same-origin", ...options };
    const method = String(init.method || "GET").toUpperCase();
    if (!["GET", "HEAD", "OPTIONS"].includes(method) && state.csrf) {
      init.headers = { ...(init.headers || {}), "x-csrf-token": state.csrf };
    }
    const response = await fetch(path, init);
    const text = await response.text();
    let payload = null;
    try { payload = text ? JSON.parse(text) : null; } catch (_) { payload = text; }
    if (!response.ok) {
      if (response.status === 401 && state.authMode === "accounts" && !path.startsWith("/api/auth/")) {
        state.user = null;
        state.csrf = null;
        renderAccountNav();
        if (!["#/login", "#/register"].includes(location.hash)) {
          location.hash = "#/login?expired=1";
        }
      }
      const message = payload && typeof payload === "object"
        ? payload.error || payload.detail || JSON.stringify(payload)
        : payload || response.statusText;
      throw new Error(message);
    }
    return payload;
  }

  async function loadAuth() {
    if (!state.config) {
      try { state.config = await api("/api/config"); } catch (_) { state.config = {}; }
    }
    state.authMode = state.config?.auth_mode || "local";
    state.registrationEnabled = Boolean(state.config?.registration_enabled);
    try {
      const me = await api("/api/auth/me");
      state.user = me?.authenticated ? me.user : null;
      state.csrf = me?.csrf_token || null;
    } catch (_) {
      state.user = null;
      state.csrf = null;
    }
    state.authResolved = true;
    renderAccountNav();
    return state.user;
  }

  function renderAccountNav() {
    const nav = document.getElementById("account-nav");
    if (!nav) return;
    if (state.authMode !== "accounts") {
      nav.innerHTML = "";
      return;
    }
    if (state.user) {
      nav.innerHTML = `<span class="account-email">${esc(state.user.email || state.user.user_id)}</span><button class="btn btn-ghost" id="logout-btn" type="button">Log out</button>`;
      document.getElementById("logout-btn")?.addEventListener("click", logout);
    } else {
      nav.innerHTML = `<a class="account-link" href="#/login">Log in</a>${state.registrationEnabled ? `<a class="account-link" href="#/register">Register</a>` : ""}`;
    }
    applyTranslations(nav);
  }

  async function logout() {
    try {
      await api("/api/auth/logout", { method: "POST" });
    } catch (_) {
      // The local session is cleared client-side even if the server already expired it.
    }
    state.user = null;
    state.csrf = null;
    renderAccountNav();
    location.hash = "#/login";
  }

  function fmtDate(value) {
    if (!value) return "—";
    const date = new Date(value);
    if (Number.isNaN(date.getTime())) return String(value);
    return date.toLocaleString(state.lang === "ar" ? "ar-EG" : undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
  }

  function fmtDuration(seconds) {
    if (seconds == null || Number.isNaN(Number(seconds))) return "—";
    const total = Math.round(Number(seconds));
    return `${Math.floor(total / 60)}:${String(total % 60).padStart(2, "0")}`;
  }

  function fmtBytes(bytes) {
    if (bytes == null) return "—";
    if (bytes < 1024) return `${bytes} B`;
    if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
    return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
  }

  function statusClass(status) {
    return ["completed", "running", "queued", "starting", "cancelling", "cancelled", "failed", "interrupted"].includes(status) ? status : "";
  }

  function statusLabel(status) {
    return ({ queued: "Queued", starting: "Starting", running: "In progress", cancelling: "Cancelling", cancelled: "Cancelled", completed: "Completed", failed: "Needs attention", interrupted: "Interrupted" })[status] || status || "Unknown";
  }

  function pageHead(eyebrow, title, lede, actions = "") {
    return `<div class="page-head"><div><p class="eyebrow">${esc(eyebrow)}</p><h1 style="font-size:clamp(38px,5vw,64px)">${esc(title)}</h1>${lede ? `<p>${esc(lede)}</p>` : ""}</div><div class="actions">${actions}</div></div>`;
  }

  function authView(mode = "login", expired = false) {
    const accounts = state.authMode === "accounts";
    const register = mode === "register";
    if (!accounts) {
      app.innerHTML = pageHead("Account", "Accounts are not enabled", "This deployment runs in local single-user mode. No login is required.", `<a class="btn btn-primary" href="#/workspace">Open the studio</a>`);
      applyTranslations(app);
      return;
    }
    if (register && !state.registrationEnabled) {
      app.innerHTML = pageHead("Account", "Registration is closed", "Ask the operator to create an account with the local account tool.", `<a class="btn btn-secondary" href="#/login">Back to login</a>`);
      applyTranslations(app);
      return;
    }
    app.innerHTML = `
      <section class="auth-shell">
        <div class="auth-card">
          <p class="eyebrow">${register ? "New account" : "Welcome back"}</p>
          <h1>${register ? "Create your studio" : "Log in to Lecture"}</h1>
          <p class="muted small">${register ? "Accounts keep each project, PDF, job, and generated video private." : "Your projects and source documents are visible only to your account."}</p>
          ${expired ? `<div class="notice" style="margin:16px 0">Your session expired. Log in again to continue.</div>` : ""}
          <form id="auth-form" autocomplete="on">
            <div class="field"><label for="auth-email">Email</label><input id="auth-email" name="email" type="email" autocomplete="username" required></div>
            <div class="field"><label for="auth-password">Password</label><input id="auth-password" name="password" type="password" autocomplete="${register ? "new-password" : "current-password"}" minlength="${register ? 10 : 1}" required></div>
            ${register ? `<div class="field"><label for="auth-confirm">Confirm password</label><input id="auth-confirm" name="confirm" type="password" autocomplete="new-password" minlength="10" required></div>` : ""}
            <div id="auth-error"></div>
            <div class="actions"><button class="btn btn-primary" id="auth-submit" type="submit">${register ? "Create account" : "Log in"}</button><a class="btn btn-secondary" href="#/${register ? "login" : "register"}">${register ? "I already have an account" : "Create an account"}</a></div>
          </form>
          <p class="auth-note">${register ? "Passwords are hashed with PBKDF2-SHA256; plaintext is never stored." : "Login errors are intentionally generic to avoid revealing whether an account exists."}</p>
        </div>
      </section>`;
    applyTranslations(app);
    document.getElementById("auth-form").addEventListener("submit", async (event) => {
      event.preventDefault();
      const email = document.getElementById("auth-email").value.trim();
      const password = document.getElementById("auth-password").value;
      const errorBox = document.getElementById("auth-error");
      const button = document.getElementById("auth-submit");
      errorBox.innerHTML = "";
      if (register) {
        const confirm = document.getElementById("auth-confirm").value;
        if (password !== confirm) {
          errorBox.innerHTML = `<div class="error-box">Passwords do not match.</div>`;
          return;
        }
      }
      button.disabled = true;
      button.textContent = register ? "Creating…" : "Logging in…";
      try {
        if (register) {
          await api("/api/auth/register", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email, password }) });
        }
        const session = await api("/api/auth/login", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ email, password }) });
        state.user = session.user;
        state.csrf = session.csrf_token;
        renderAccountNav();
        location.hash = "#/workspace";
      } catch (error) {
        errorBox.innerHTML = `<div class="error-box">${esc(error.message)}</div>`;
        button.disabled = false;
        button.textContent = register ? "Create account" : "Log in";
      }
    });
  }

  function landing() {
    const demo = state.config?.demo_available;
    app.innerHTML = `
      <section class="hero">
        <div class="hero-copy">
          <p class="eyebrow">Document → lesson → film</p>
          <h1>Turn a document into a lesson <em>worth watching.</em></h1>
          <p class="hero-lede">Lecture reads selected PDF pages, plans a coherent lesson, directs a whiteboard, narrates it, and assembles a finished educational video. The engine is local-first; planning is source-grounded.</p>
          <div class="hero-actions">
            <a class="btn btn-primary" href="#/new">Create a video</a>
            ${demo ? `<button class="btn btn-secondary" id="demo-btn" type="button">Run the cached demo</button>` : `<span class="btn btn-secondary" aria-disabled="true" style="opacity:.55">Demo unavailable</span>`}
          </div>
          <div class="hero-notes">
            <span>Real backend pipeline</span><span>Resumable jobs</span><span>Quality report included</span>
          </div>
        </div>
        <div class="board-card" aria-label="Whiteboard illustration">
          <div class="board-top"><span>Fractions, clearly</span><small>Lesson 01</small></div>
          <div class="board-body">
            <div class="sector-art"><span class="wash"></span></div>
            <div class="board-lines"><div class="line"></div><div class="line"></div><div class="line"></div><div class="fraction-art"><span class="on"></span><span class="on"></span><span></span><span></span><span></span></div></div>
          </div>
          <div class="board-caption">two fifths · one whole · equal parts</div>
        </div>
      </section>

      <section class="section" id="workflow">
        <div class="section-head"><div><p class="eyebrow">The workflow</p><h2>From pages to a finished lesson.</h2></div><p>No slideshow assembly line. Each stage has a contract, validation boundary, and persisted artifact.</p></div>
        <div class="steps">
          <article class="step-card"><h3>Read the source</h3><p>PDF text, page provenance, headings, and explicit OCR warnings.</p></article>
          <article class="step-card"><h3>Plan the teaching</h3><p>A validated lesson plan with objectives, scenes, durations, and source references.</p></article>
          <article class="step-card"><h3>Direct the board</h3><p>Semantic diagrams, safe layout, labels, highlights, and progressive drawing.</p></article>
          <article class="step-card"><h3>Film the lesson</h3><p>Local narration, deterministic frames, FFmpeg assembly, and a quality report.</p></article>
        </div>
      </section>

      <section class="section">
        <div class="section-head"><div><p class="eyebrow">Built for explanation</p><h2>Teaching, not decoration.</h2></div></div>
        <div class="feature-grid">
          <article class="feature-card"><h3>Source fidelity</h3><p>Every scene cites selected excerpts. Provenance survives into the quality report.</p></article>
          <article class="feature-card"><h3>Diagram intent</h3><p>Circles, fraction bars, flowcharts, graphs, and geometry can carry explicit semantic structure.</p></article>
          <article class="feature-card"><h3>Reliable media</h3><p>SHA/size-verified scene reuse, resumable jobs, and safe cache invalidation.</p></article>
          <article class="feature-card"><h3>Safe layout</h3><p>Reserved assembly bands, collision-aware labels, and a title band that respects geometry.</p></article>
          <article class="feature-card"><h3>Measured output</h3><p>FFprobe metadata, actual audio duration, non-silence checks, and clean-decode validation.</p></article>
          <article class="feature-card"><h3>Operator control</h3><p>Planning-only mode, reuse, resume, rebuild, cache inspection, and JSON diagnostics.</p></article>
        </div>
      </section>

      <section class="section">
        <div class="section-head"><div><p class="eyebrow">Diagram vocabulary</p><h2>Concepts with structure.</h2></div></div>
        <div class="diagram-list">
          <span class="tag">Four-sector circle</span><span class="tag">Fraction bar</span><span class="tag">Flowchart</span><span class="tag">Coordinate graph</span><span class="tag">Geometry</span><span class="tag">Equations</span><span class="tag">Text-only scenes</span>
        </div>
        <div class="spacer"></div>
        <div class="notice">Scanned PDFs need OCR; the interface tells you when a page has no extractable text. Generated visuals are planned from source content—not arbitrary decoration.</div>
      </section>
    `;
    const demoButton = document.getElementById("demo-btn");
    if (demoButton) demoButton.addEventListener("click", createDemo);
    applyTranslations(app);
  }

  async function workspace() {
    app.innerHTML = pageHead("Studio", "Your projects", "Every job below is a real generation run, with its source, status, and quality evidence.", `<a class="btn btn-primary" href="#/new">New video</a><button class="btn btn-secondary" id="workspace-demo" type="button" ${state.config?.demo_available ? "" : "disabled"}>Cached demo</button>`);
    app.insertAdjacentHTML("beforeend", `<div class="actions" style="margin-bottom:16px"><input id="job-search" type="search" placeholder="Search projects, sources, or status" aria-label="Search projects" style="max-width:380px;width:100%;border:1px solid var(--line);border-radius:999px;padding:10px 16px;background:var(--paper)"></div><div id="jobs-region"><div class="empty-state"><p>Loading projects…</p></div></div>`);
    document.getElementById("workspace-demo")?.addEventListener("click", createDemo);
    document.getElementById("job-search").addEventListener("input", (event) => {
      state.jobFilter = event.target.value.trim().toLowerCase();
      renderJobs();
    });
    applyTranslations(app);
    try {
      const data = await api("/api/jobs");
      state.jobs = data.jobs || [];
      renderJobs();
    } catch (error) {
      const region = document.getElementById("jobs-region");
      if (region) region.innerHTML = `<div class="error-box">${esc(error.message)}</div>`;
    }
  }

  function renderJobs() {
    const region = document.getElementById("jobs-region");
    if (!region) return;
    const filtered = state.jobs.filter((job) => {
      if (!state.jobFilter) return true;
      const haystack = `${job.title || ""} ${job.source?.filename || ""} ${job.status || ""} ${job.quality_status || ""}`.toLowerCase();
      return haystack.includes(state.jobFilter);
    });
    if (!state.jobs.length) {
      region.innerHTML = `<div class="empty-state"><h3>No projects yet</h3><p>Begin with a PDF, or run the cached demonstration lesson to see the full pipeline without spending provider tokens.</p><div class="actions" style="justify-content:center"><a class="btn btn-primary" href="#/new">Create your first video</a>${state.config?.demo_available ? `<button class="btn btn-secondary" id="empty-demo">Run cached demo</button>` : ""}</div></div>`;
      document.getElementById("empty-demo")?.addEventListener("click", createDemo);
      applyTranslations(region);
      return;
    }
    if (!filtered.length) {
      region.innerHTML = `<div class="empty-state"><h3>No matching projects</h3><p>Try a different title, source filename, or status.</p></div>`;
      applyTranslations(region);
      return;
    }
    region.innerHTML = `<div class="jobs-grid">${filtered.map((job) => `
      <a class="job-card" href="#/jobs/${encodeURIComponent(job.web_job_id)}">
        <div class="job-card-head"><h3>${esc(job.title)}</h3><span class="status ${statusClass(job.status)}">${esc(statusLabel(job.status))}</span></div>
        <div class="job-meta"><span>${esc(job.source?.filename || "Source document")}</span><span>${esc(fmtDate(job.created_at))}</span><span>${esc(job.kind === "demo" ? "Cached demo" : "PDF project")}</span>${job.quality_status ? `<span>Quality: ${esc(job.quality_status)}</span>` : ""}</div>
      </a>`).join("")}</div>`;
    applyTranslations(region);
  }

  function newProject() {
    app.innerHTML = pageHead("New project", "Shape the lesson", "Upload a text-based PDF, choose the pages, and set the teaching frame. The server validates every input again.", `<a class="btn btn-secondary" href="#/workspace">Back to studio</a>`);
    app.insertAdjacentHTML("beforeend", `
      <div class="wizard">
        <div>
          <section class="panel">
            <p class="eyebrow">01 · Source</p>
            <h2 style="font-size:32px;margin:4px 0 18px">Choose a PDF</h2>
            <label class="dropzone" id="dropzone" for="pdf-input">
              <strong id="drop-title">Drop a PDF here</strong>
              <p>or click to browse · maximum 25 MB · text-based PDFs</p>
              <input id="pdf-input" type="file" accept="application/pdf,.pdf" hidden>
            </label>
            <div id="upload-state"></div>
            <div class="page-list" id="page-list"></div>
          </section>
          <section class="panel" id="settings-panel" hidden>
            <p class="eyebrow">02 · Teaching frame</p>
            <h2 style="font-size:32px;margin:4px 0 18px">Lesson settings</h2>
            <div class="form-grid">
              <div class="field full"><label for="job-title">Lesson title</label><input id="job-title" maxlength="500" placeholder="e.g. Understanding fractions"></div>
              <div class="field"><label for="page-range">Pages</label><input id="page-range" placeholder="1-2" value="1"><small id="page-hint">Use ranges like 1-3,5.</small></div>
              <div class="field"><label for="duration">Duration</label><select id="duration">
                <option value="auto" selected>Auto (from content)</option>
                <option value="30">30 seconds (preference)</option>
                <option value="60">1 minute (preference)</option>
                <option value="120">2 minutes (preference)</option>
                <option value="300">5 minutes (preference)</option>
                <option value="600">10 minutes (preference)</option>
                <option value="1800">30 minutes (preference)</option>
              </select><small id="duration-hint">Auto estimates duration from the selected pages. Fixed values are optional preferences; content coverage is never truncated to hit them.</small></div>
              <div class="field" id="max-scenes-field"><label for="max-scenes">Maximum scenes</label><select id="max-scenes">${[1,2,3,4,5,6,7,8].map(n => `<option value="${n}" ${n === 2 ? "selected" : ""}>${n}</option>`).join("")}</select></div>
              <div class="field"><label for="language">Narration language</label><select id="language"><option value="en" selected>English</option><option value="ar-EG" dir="rtl">العربية المصرية</option></select><small>One language per video. English and العربية المصرية both support every duration; equations keep their standard direction.</small></div>
              <div class="field"><label for="level">Audience</label><select id="level"><option value="beginner">Beginner</option><option value="intermediate">Intermediate</option><option value="advanced">Advanced</option></select></div>
              <div class="field" id="ocr-field" hidden><label for="ocr-language">Scanned pages / OCR</label><select id="ocr-language"><option value="">Leave empty pages without OCR</option><option value="eng">English OCR (eng)</option><option value="ara">Arabic OCR (ara)</option><option value="eng+ara">English + Arabic OCR</option></select><small id="ocr-hint"></small></div>
            </div>
            <div class="spacer"></div>
            <div class="notice" id="upload-warning" hidden></div>
          </section>
        </div>
        <aside>
          <section class="panel">
            <p class="eyebrow">Review</p>
            <div class="review" id="review-box"><p class="muted">Upload a PDF to begin.</p></div>
            <div class="spacer"></div>
            <button class="btn btn-primary" id="start-job" type="button" disabled>Start generation</button>
            <p class="small muted" style="margin-top:10px">Generation uses the configured provider. If quota is exhausted, the job fails with a clear diagnostic—no fake progress.</p>
          </section>
        </aside>
      </div>
    `);
    const input = document.getElementById("pdf-input");
    input.addEventListener("change", () => input.files[0] && uploadFile(input.files[0]));
    const zone = document.getElementById("dropzone");
    ["dragenter", "dragover"].forEach((name) => zone.addEventListener(name, (event) => { event.preventDefault(); zone.classList.add("drag"); }));
    ["dragleave", "drop"].forEach((name) => zone.addEventListener(name, () => zone.classList.remove("drag")));
    zone.addEventListener("drop", (event) => {
      event.preventDefault();
      const file = event.dataTransfer.files[0];
      if (file) uploadFile(file);
    });
    document.getElementById("start-job").addEventListener("click", startJob);
    applyTranslations(app);
  }

  async function uploadFile(file) {
    const title = document.getElementById("drop-title");
    const uploadState = document.getElementById("upload-state");
    title.textContent = file.name;
    uploadState.innerHTML = `<p class="small muted">Reading document…</p>`;
    const form = new FormData();
    form.append("file", file);
    try {
      const data = await api("/api/uploads", { method: "POST", body: form });
      state.upload = data;
      title.textContent = data.filename;
      uploadState.innerHTML = `<p class="small"><strong>${data.page_count}</strong> pages · ${data.pages.filter(p => !p.empty).length} with extractable text</p>`;
      const pageRange = document.getElementById("page-range");
      pageRange.value = data.page_count === 1 ? "1" : `1-${data.page_count}`;
      document.getElementById("page-hint").textContent = `Page count: ${data.page_count}`;
      document.getElementById("page-list").innerHTML = data.pages.map((page) => `<div class="page-row"><b>p${page.page_number}</b><span>${esc(page.preview || "(no extractable text)")}</span><small>${page.char_count} chars</small></div>`).join("");
      const warning = document.getElementById("upload-warning");
      seenWarnings = data.warnings || [];
      if (seenWarnings.length) {
        warning.hidden = false;
        warning.textContent = seenWarnings.join(" ");
      } else {
        warning.hidden = true;
      }
      document.getElementById("settings-panel").hidden = false;
      const ocrField = document.getElementById("ocr-field");
      if (state.config?.ocr_available) {
        ocrField.hidden = false;
        document.getElementById("ocr-hint").textContent = `Local OCR available: ${(state.config.ocr_languages || []).join(", ")}`;
      } else {
        ocrField.hidden = true;
        document.getElementById("ocr-hint").textContent = `OCR unavailable: ${state.config?.ocr_reason || "no local engine"}`;
      }
      if (!document.getElementById("job-title").value) {
        document.getElementById("job-title").value = file.name.replace(/\.pdf$/i, "").replaceAll(/[_-]+/g, " ");
      }
      document.getElementById("start-job").disabled = false;
      updateReview();
      ["page-range", "duration", "max-scenes", "language", "level", "job-title"].forEach(id => document.getElementById(id).addEventListener("input", updateReview));
      document.getElementById("page-range").addEventListener("input", updateReview);
      document.getElementById("duration").addEventListener("change", syncDurationMode);
      const languageSelect = document.getElementById("language");
      const savedLanguage = localStorage.getItem("lecture-job-language");
      if (savedLanguage === "ar-EG" || savedLanguage === "en") {
        languageSelect.value = savedLanguage;
      }
      languageSelect.addEventListener("change", () => {
        localStorage.setItem("lecture-job-language", languageSelect.value);
        updateReview();
      });
      syncDurationMode();
      updateReview();
      applyTranslations(app);
    } catch (error) {
      uploadState.innerHTML = `<div class="error-box">${esc(error.message)}</div>`;
      title.textContent = "Try another PDF";
      document.getElementById("start-job").disabled = true;
    }
  }

  let seenWarnings = [];

  function syncDurationMode() {
    const raw = document.getElementById("duration")?.value || "auto";
    const auto = raw === "auto";
    const duration = Number(raw || 0);
    const field = document.getElementById("max-scenes-field");
    const hint = document.getElementById("duration-hint");
    if (field) field.hidden = auto || duration >= 300;
    if (hint) {
      hint.textContent = auto
        ? "Duration is estimated from the selected content. Short pages stay short; extensive pages may produce a longer or chaptered lesson."
        : duration >= 300
          ? "Preferred long-form duration: chapters are generated and resumed one at a time. The estimate can override an impossible preference."
          : "Preferred short duration: generated as a single bounded scene plan. Content coverage is not truncated to meet the preference.";
    }
  }

  function updateReview() {
    if (!state.upload) return;
    const values = ["page-range", "duration", "max-scenes", "language", "level", "job-title"].map(id => document.getElementById(id)?.value ?? "");
    const ocr = document.getElementById("ocr-language")?.value || "";
    const autoDuration = values[1] === "auto";
    const durationLabel = autoDuration ? "Auto (content-driven)" : `${values[1]} s preference`;
    const sceneLabel = autoDuration ? "content-driven" : Number(values[1]) >= 300 ? "chapter-based" : (values[2] || "—");
    document.getElementById("review-box").innerHTML = `
      <div><span>Document</span><strong>${esc(state.upload.filename)}</strong></div>
      <div><span>Pages</span><strong>${esc(values[0] || "—")}</strong></div>
      <div><span>Duration</span><strong>${esc(durationLabel)}</strong></div>
      <div><span>Scenes</span><strong>${esc(sceneLabel)}</strong></div>
      <div><span>Language</span><strong>${esc(values[3] === "ar-EG" ? "العربية المصرية" : "English")}</strong></div>
      <div><span>Audience</span><strong>${esc(values[4] || "—")}</strong></div>
      ${ocr ? `<div><span>OCR</span><strong>${esc(ocr)}</strong></div>` : ""}`;
    applyTranslations(document.getElementById("review-box"));
  }

  async function startJob() {
    if (!state.upload) return;
    const button = document.getElementById("start-job");
    button.disabled = true;
    button.textContent = "Starting…";
    try {
      const payload = {
        upload_id: state.upload.upload_id,
        pages: document.getElementById("page-range").value.trim(),
        title: document.getElementById("job-title").value.trim() || null,
        duration: document.getElementById("duration").value === "auto"
          ? null
          : Number(document.getElementById("duration").value),
        max_scenes: Number(document.getElementById("max-scenes").value),
        language: document.getElementById("language").value,
        level: document.getElementById("level").value,
        ocr_language: document.getElementById("ocr-language")?.value || null,
      };
      const job = await api("/api/jobs", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload) });
      location.hash = `#/jobs/${encodeURIComponent(job.web_job_id)}`;
    } catch (error) {
      toast(error.message);
      button.disabled = false;
      button.textContent = "Start generation";
    }
  }

  async function createDemo() {
    try {
      const job = await api("/api/demo-jobs", { method: "POST" });
      location.hash = `#/jobs/${encodeURIComponent(job.web_job_id)}`;
    } catch (error) {
      toast(error.message);
    }
  }

  function stageIndex(job) {
    const text = `${job.stage || ""} ${job.status || ""}`.toLowerCase();
    for (let i = STAGES.length - 1; i >= 0; i--) {
      if (STAGES[i][1].some(token => text.includes(token))) return i;
    }
    return 0;
  }

  function figureUsageLabel(usage) {
    return ({
      display_source_figure: "Show source figure",
      source_with_explanation: "Source + explanation",
      explain_with_generated_diagram: "Generated diagram only",
      preserve_for_review: "Keep for review",
      ignore: "Ignore",
    })[usage] || usage || "Keep for review";
  }

  function defaultFigureUsage(figure) {
    if (figure.usage) return figure.usage;
    if (figure.status === "confirmed") return "display_source_figure";
    if (figure.status === "probable") return "preserve_for_review";
    return "ignore";
  }

  function figureReviewCards(job) {
    const figures = job.figures || [];
    if (!figures.length) return `<p class="small muted">No embedded source figures were extracted from the selected pages.</p>`;
    const active = ["queued", "starting", "running", "cancelling"].includes(job.status);
    return `<div class="figure-review">${figures.map((figure) => {
      const usage = defaultFigureUsage(figure);
      const confidence = figure.status || "unmapped";
      const included = (job.scenes || []).filter(scene => (scene.source_figures || []).some(item => item.figure_id === figure.figure_id));
      const scenes = figure.scene_ids || [];
      const layout = figure.layout && figure.layout !== "auto" ? figure.layout : "";
      const highlight = Array.isArray(figure.highlight_box) ? figure.highlight_box.join(", ") : "";
      return `<article class="figure-review-card" data-figure-id="${esc(figure.figure_id)}">
        <img src="${esc(figure.image_url)}" alt="${esc(figure.caption || "Extracted source figure")}" loading="lazy">
        <div>
          <div class="figure-meta"><span class="confidence ${esc(confidence)}">${esc(confidence)}</span><span><span>Page</span> ${esc(figure.page_number)}</span>${figure.section_title ? `<span>${esc(figure.section_title)}</span>` : ""}${included.length ? `<span class="usage-chip">Included · ${esc(included.map(scene => scene.title || scene.scene_id).join(", "))}</span>` : ""}</div>
          <h3>${esc(figure.caption || `Figure on page ${figure.page_number}`)}</h3>
          ${figure.source_excerpt ? `<p class="small muted">${esc(figure.source_excerpt.slice(0, 220))}${figure.source_excerpt.length > 220 ? "…" : ""}</p>` : ""}
          ${(figure.evidence || []).length ? `<p class="figure-evidence">${esc((figure.evidence || []).join(" · "))}</p>` : ""}
          <div class="figure-controls">
            <div class="field"><label for="usage-${esc(figure.figure_id)}">Usage</label><select id="usage-${esc(figure.figure_id)}" data-figure-usage>${["display_source_figure","source_with_explanation","explain_with_generated_diagram","preserve_for_review","ignore"].map(value => `<option value="${value}" ${value === usage ? "selected" : ""}>${esc(figureUsageLabel(value))}</option>`).join("")}</select></div>
            <div class="field"><label for="layout-${esc(figure.figure_id)}">Layout</label><select id="layout-${esc(figure.figure_id)}" data-figure-layout>${["auto","source_with_caption","full_width","side_by_side","highlight"].map(value => `<option value="${value}" ${value === layout ? "selected" : ""}>${esc(value)}</option>`).join("")}</select></div>
            <div class="field"><label for="scene-${esc(figure.figure_id)}">Lesson scene</label><select id="scene-${esc(figure.figure_id)}" data-figure-scene><option value="">Use grounded scene</option>${scenes.map(id => `<option value="${esc(id)}" ${figure.decision_scene_id === id ? "selected" : ""}>${esc(id)}</option>`).join("")}</select></div>
            <div class="field"><label><input type="checkbox" data-figure-reviewed ${figure.reviewed ? "checked" : ""}> I reviewed this association</label></div>
            <div class="field figure-reason"><label for="reason-${esc(figure.figure_id)}">Decision note</label><input id="reason-${esc(figure.figure_id)}" maxlength="600" value="${esc(figure.decision_reason || "")}" placeholder="Why should this figure be shown or hidden?"></div>
            <div class="field figure-reason"><label for="highlight-${esc(figure.figure_id)}">Highlight box (x, y, w, h — only with reliable coordinates)</label><input id="highlight-${esc(figure.figure_id)}" value="${esc(highlight)}" placeholder="e.g. 0.2, 0.3, 0.4, 0.2"></div>
          </div>
          <div class="figure-review-actions"><button class="btn btn-secondary" type="button" data-save-figure ${active ? "disabled" : ""}>Save decision</button>${active ? `<span class="small muted">Available after the active job stops.</span>` : ""}</div>
        </div>
      </article>`;
    }).join("")}</div>`;
  }

  async function saveFigureDecision(jobId, figureId) {
    const card = document.querySelector(`[data-figure-id="${CSS.escape(figureId)}"]`);
    if (!card) return;
    const highlightRaw = card.querySelector("[data-figure-highlight], #highlight-" + figureId)?.value?.trim() || "";
    let highlight = null;
    if (highlightRaw) {
      const values = highlightRaw.split(",").map(value => Number(value.trim()));
      if (values.length !== 4 || values.some(value => !Number.isFinite(value))) {
        toast("Highlight box must contain four numbers: x, y, width, height.");
        return;
      }
      highlight = values;
    }
    try {
      await api(`/api/jobs/${encodeURIComponent(jobId)}/figures/${encodeURIComponent(figureId)}/decision`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({
          usage: card.querySelector("[data-figure-usage]").value,
          layout: card.querySelector("[data-figure-layout]").value || "auto",
          reviewed: card.querySelector("[data-figure-reviewed]").checked,
          scene_id: card.querySelector("[data-figure-scene]").value || null,
          reason: card.querySelector(".figure-reason input").value.trim(),
          highlight_box: highlight,
        }),
      });
      toast("Figure decision saved. Rebuild to apply it to a new video.");
      route();
    } catch (error) {
      toast(error.message);
    }
  }

  function jobView(job) {
    const active = stageIndex(job);
    const done = job.status === "completed";
    const progress = Number.isFinite(Number(job.progress_percent)) ? Math.max(0, Math.min(100, Number(job.progress_percent))) : 0;
    const scenes = job.scenes || [];
    const chapters = job.chapters || [];
    const quality = job.quality;
    const checks = quality?.checks || [];
    const fails = checks.filter(c => c.status === "fail").length;
    const warnings = checks.filter(c => c.status === "warning").length;
    const passes = checks.filter(c => c.status === "pass").length;
    const video = job.video_url;
    const canResume = ["failed", "interrupted"].includes(job.status);
    const canRebuild = ["completed", "failed", "interrupted"].includes(job.status);

    app.innerHTML = `
      <div class="page-head">
        <div><p class="eyebrow">Project · ${esc(job.kind === "demo" ? "Cached demo" : "PDF lesson")}</p><h1 style="font-size:clamp(38px,5vw,64px)">${esc(job.title)}</h1><p>${esc(job.source?.filename || "")} · ${esc(fmtDate(job.created_at))}</p></div>
        <div class="actions"><span class="status ${statusClass(job.status)}" id="job-status">${esc(statusLabel(job.status))}</span><a class="btn btn-secondary" href="#/workspace">All projects</a></div>
      </div>
      <div class="progress-wrap"><div class="progress-label"><span id="stage-label">${esc(job.stage || "Pipeline")}</span><span id="progress-label">${done ? "Complete" : `${progress}%`}</span></div><div class="progress-track"><div class="progress-fill" id="progress-fill" style="width:${done ? 100 : progress}%"></div></div></div>
      <div class="stage-list">${STAGES.map(([label], index) => `<div class="stage ${done || index < active ? "done" : index === active && !done ? "active" : ""}">${esc(label)}</div>`).join("")}</div>
      ${job.status === "failed" && job.error ? `<div class="error-box" style="margin-bottom:18px">${esc(job.error)}</div>` : ""}
      ${job.status === "interrupted" ? `<div class="notice" style="margin-bottom:18px">The server restarted before this job finished. Resume uses persisted artifacts and verified scene clips.</div>` : ""}
      <div class="detail-grid">
        <div>
          <section class="panel">
            <p class="eyebrow">Output</p>
            <div class="video-shell" id="video-shell">${video ? `<video controls preload="metadata" src="${esc(video)}"></video>` : `<p>${done ? "Final video is unavailable." : "The final film will appear here when assembly completes."}</p>`}</div>
            <div class="actions" style="margin-top:14px">
              ${video ? `<a class="btn btn-primary" href="${esc(video)}" download>Download MP4</a>` : ""}
              ${job.can_cancel ? `<button class="btn btn-secondary" id="cancel-btn">Cancel job</button>` : ""}
              ${canResume ? `<button class="btn btn-secondary" id="resume-btn">Resume job</button>` : ""}
              ${canRebuild ? `<button class="btn btn-secondary" id="rebuild-btn">Rebuild as new job</button>` : ""}
            </div>
          </section>
          ${(job.figures || []).length ? `<section class="panel">
            <p class="eyebrow">Source figures</p>
            <p class="small muted" style="margin-bottom:12px">Confirmed figures may render automatically. Probable and unmapped figures stay out of the video until you review them.</p>
            ${figureReviewCards(job)}
          </section>` : ""}
          ${chapters.length ? `<section class="panel">
            <p class="eyebrow">Chapters</p>
            <table class="scene-table"><thead><tr><th>#</th><th>Chapter</th><th>Status</th><th>Duration</th></tr></thead><tbody>${chapters.map(c => `<tr><td>${esc(c.sequence ?? "")}</td><td>${esc(c.title || c.chapter_id)}</td><td>${esc(c.status || "pending")}</td><td>${fmtDuration(c.measured_duration_seconds ?? c.target_duration_seconds)}</td></tr>`).join("")}</tbody></table>
            <p class="small muted" style="margin-top:10px">${esc(job.completed_chapters ?? 0)} of ${esc(job.total_chapters ?? chapters.length)} chapters complete. Completed chapters are reused when the job resumes.</p>
          </section>` : ""}
          ${(job.narration && (job.narration.provider || job.narration.voice)) ? `<section class="panel">
            <p class="eyebrow">Narration</p>
            <div class="review">
              <div><span>Provider</span><strong>${esc(job.narration.provider || "—")}</strong></div>
              <div><span>Voice</span><strong>${esc(job.narration.voice || "—")}</strong></div>
              <div><span>Strategy</span><strong>${esc(job.narration.pronunciation_strategy || "—")}</strong></div>
              <div><span>Glossary terms</span><strong>${esc((job.narration.pronunciation?.terms || []).length)}</strong></div>
            </div>
          </section>` : ""}
          <section class="panel">
            <p class="eyebrow">Scenes</p>
            ${scenes.length ? `<table class="scene-table"><thead><tr><th>#</th><th>Scene</th><th>Status</th><th>Duration</th><th>Figure</th></tr></thead><tbody>${scenes.map(s => `<tr><td>${Number(s.scene_index) + 1}</td><td>${esc(s.title || s.scene_id)}</td><td>${esc(s.status || "—")}</td><td>${fmtDuration(s.measured_duration_seconds ?? s.target_duration_seconds)}</td><td>${(s.source_figures || []).length ? `<span class="usage-chip">${esc((s.source_figures || []).map(item => item.figure_id).join(", "))}</span>` : `<span class="muted small">—</span>`}</td></tr>`).join("")}</tbody></table>` : `<p class="muted small">Scene data appears after scene planning and generation.</p>`}
          </section>
        </div>
        <aside>
          <section class="panel">
            <p class="eyebrow">Quality report</p>
            ${quality ? `<div class="review"><div><span>Status</span><strong>${esc(quality.status)}</strong></div><div><span>Checks</span><strong>${checks.length}</strong></div><div><span>Cache hits</span><strong>${esc(quality.coverage?.scene_cache_hits ?? 0)}</strong></div></div><div class="quality-grid"><div class="quality-stat"><b>${passes}</b><span>Pass</span></div><div class="quality-stat"><b>${warnings}</b><span>Warnings</span></div><div class="quality-stat"><b>${fails}</b><span>Failures</span></div><div class="quality-stat"><b>${esc(quality.coverage?.lesson_scenes ?? quality.coverage?.scenes ?? 0)}</b><span>Scenes</span></div></div><div class="check-list">${checks.filter(c => c.status !== "pass").map(c => `<div class="check ${esc(c.status)}"><b>${esc(c.status)}</b><span>${esc(c.name)}: ${esc(c.message)}</span></div>`).join("") || `<p class="small muted">No warnings or failures recorded.</p>`}</div>` : `<p class="small muted">${done ? "Quality report is not available for this job." : "Quality checks run after media generation."}</p>`}
          </section>
          <section class="panel">
            <p class="eyebrow">Metadata</p>
            <div class="review">
              <div><span>Job</span><strong>${esc(job.web_job_id)}</strong></div>
              <div><span>Kind</span><strong>${esc(job.kind || "—")}</strong></div>
              <div><span>Language</span><strong>${esc(job.config?.language === "ar-EG" ? "العربية المصرية" : "English")}</strong></div>
              <div><span>Scenes</span><strong>${esc(job.validated_scenes ?? 0)} / ${esc(job.total_scenes ?? scenes.length)}</strong></div>
              <div><span>Source</span><strong>${esc(job.source?.page_ranges || "—")}</strong></div>
            </div>
          </section>
          <section class="panel">
            <details id="log-details"><summary>Operational log</summary><pre class="log" id="log-content">Open to load the latest CLI output…</pre></details>
          </section>
        </aside>
      </div>`;

    document.getElementById("cancel-btn")?.addEventListener("click", () => cancelJob(job.web_job_id));
    document.getElementById("resume-btn")?.addEventListener("click", () => resumeJob(job.web_job_id));
    document.getElementById("rebuild-btn")?.addEventListener("click", () => rebuildJob(job.web_job_id));
    applyTranslations(app);
    app.querySelectorAll("[data-save-figure]").forEach((button) => button.addEventListener("click", () => {
      const card = button.closest("[data-figure-id]");
      if (card) saveFigureDecision(job.web_job_id, card.dataset.figureId);
    }));
    document.getElementById("log-details")?.addEventListener("toggle", async (event) => {
      if (!event.target.open) return;
      try { document.getElementById("log-content").textContent = await api(`/api/jobs/${encodeURIComponent(job.web_job_id)}/log`); } catch (error) { document.getElementById("log-content").textContent = error.message; }
    });
  }

  async function cancelJob(id) {
    if (!window.confirm("Cancel this job? Completed artifacts are preserved.")) return;
    try {
      await api(`/api/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST" });
      toast("Cancellation requested");
      route();
    } catch (error) { toast(error.message); }
  }

  async function resumeJob(id) {
    try {
      await api(`/api/jobs/${encodeURIComponent(id)}/resume`, { method: "POST" });
      toast("Resume started");
      route();
    } catch (error) { toast(error.message); }
  }

  async function rebuildJob(id) {
    try {
      const job = await api(`/api/jobs/${encodeURIComponent(id)}/rebuild`, { method: "POST" });
      location.hash = `#/jobs/${encodeURIComponent(job.web_job_id)}`;
    } catch (error) { toast(error.message); }
  }

  async function jobPage(id) {
    clearTimeout(state.pollTimer);
    try {
      const job = await api(`/api/jobs/${encodeURIComponent(id)}`);
      state.currentJob = job;
      jobView(job);
      if (["queued", "starting", "running", "cancelling"].includes(job.status)) {
        state.pollTimer = setTimeout(() => jobPage(id), 2500);
      }
    } catch (error) {
      if (state.authMode === "accounts" && !state.user) return;
      app.innerHTML = `<div class="page-head"><div><p class="eyebrow">Project</p><h1>Not found</h1><p>${esc(error.message)}</p></div><div class="actions"><a class="btn btn-secondary" href="#/workspace">Back to studio</a></div></div>`;
      applyTranslations(app);
    }
  }

  async function route() {
    clearTimeout(state.pollTimer);
    const hash = location.hash.replace(/^#/, "") || "/";
    const [pathPart, queryPart] = hash.split("?");
    const parts = pathPart.split("/").filter(Boolean);
    if (!state.config) {
      try { state.config = await api("/api/config"); } catch (_) { state.config = {}; }
    }
    if (!state.authResolved) await loadAuth();
    if (parts[0] !== "how") window.scrollTo(0, 0);
    if (state.authMode === "accounts" && !state.user && !["login", "register"].includes(parts[0])) {
      document.title = "Log in — Lecture";
      authView("login", false);
      return;
    }
    if (state.authMode === "accounts" && state.user && ["login", "register"].includes(parts[0])) {
      location.hash = "#/workspace";
      return;
    }
    if (parts[0] === "login" || parts[0] === "register") {
      document.title = `${parts[0] === "login" ? "Log in" : "Register"} — Lecture`;
      const expired = new URLSearchParams(queryPart || "").get("expired") === "1";
      authView(parts[0], expired);
    }
    else if (parts.length === 0) { document.title = "Lecture — Educational Video Studio"; landing(); }
    else if (parts[0] === "how") { document.title = "Workflow — Lecture"; landing(); document.getElementById("workflow")?.scrollIntoView({ behavior: "smooth" }); }
    else if (parts[0] === "workspace") { document.title = "Studio — Lecture"; workspace(); }
    else if (parts[0] === "new") { document.title = "New video — Lecture"; newProject(); }
    else if (parts[0] === "jobs" && parts[1]) { document.title = "Project — Lecture"; jobPage(decodeURIComponent(parts[1])); }
    else { document.title = "Not found — Lecture"; app.innerHTML = pageHead("Lecture", "Page not found", "Check the address or return to the studio.", `<a class="btn btn-primary" href="#/workspace">Studio</a>`); applyTranslations(app); }
  }

  function applyLanguage() {
    const rtl = state.lang === "ar";
    document.documentElement.lang = state.lang;
    document.documentElement.dir = rtl ? "rtl" : "ltr";
    document.querySelectorAll("[data-en][data-ar]").forEach((el) => {
      el.textContent = rtl ? el.dataset.ar : el.dataset.en;
    });
    const toggle = document.getElementById("lang-toggle");
    if (toggle) toggle.textContent = rtl ? "English" : "العربية";
    applyTranslations(document.body);
    localStorage.setItem("lecture-lang", state.lang);
  }

  document.getElementById("lang-toggle").addEventListener("click", () => {
    state.lang = state.lang === "en" ? "ar" : "en";
    applyLanguage();
  });

  window.addEventListener("hashchange", () => route());
  applyLanguage();
  loadAuth().finally(() => route());
})();
