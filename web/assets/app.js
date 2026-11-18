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
    const response = await fetch(path, options);
    const text = await response.text();
    let payload = null;
    try { payload = text ? JSON.parse(text) : null; } catch (_) { payload = text; }
    if (!response.ok) {
      const message = payload && typeof payload === "object"
        ? payload.error || payload.detail || JSON.stringify(payload)
        : payload || response.statusText;
      throw new Error(message);
    }
    return payload;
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
    try {
      const data = await api("/api/jobs");
      state.jobs = data.jobs || [];
      renderJobs();
    } catch (error) {
      document.getElementById("jobs-region").innerHTML = `<div class="error-box">${esc(error.message)}</div>`;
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
              <div class="field"><label for="duration">Target duration (seconds)</label><input id="duration" type="number" min="5" max="3600" step="1" value="30"></div>
              <div class="field"><label for="max-scenes">Maximum scenes</label><select id="max-scenes">${[1,2,3,4,5,6,7,8].map(n => `<option value="${n}" ${n === 2 ? "selected" : ""}>${n}</option>`).join("")}</select></div>
              <div class="field"><label for="language">Language</label><select id="language"><option value="en">English</option><option value="ar">Arabic</option></select></div>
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
      updateReview();
      applyTranslations(app);
    } catch (error) {
      uploadState.innerHTML = `<div class="error-box">${esc(error.message)}</div>`;
      title.textContent = "Try another PDF";
      document.getElementById("start-job").disabled = true;
    }
  }

  let seenWarnings = [];

  function updateReview() {
    if (!state.upload) return;
    const values = ["page-range", "duration", "max-scenes", "language", "level", "job-title"].map(id => document.getElementById(id)?.value ?? "");
    const ocr = document.getElementById("ocr-language")?.value || "";
    document.getElementById("review-box").innerHTML = `
      <div><span>Document</span><strong>${esc(state.upload.filename)}</strong></div>
      <div><span>Pages</span><strong>${esc(values[0] || "—")}</strong></div>
      <div><span>Duration</span><strong>${esc(values[1] || "—")} s</strong></div>
      <div><span>Scenes</span><strong>${esc(values[2] || "—")}</strong></div>
      <div><span>Language</span><strong>${esc(values[3] === "ar" ? "Arabic" : "English")}</strong></div>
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
        duration: Number(document.getElementById("duration").value),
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

  function jobView(job) {
    const active = stageIndex(job);
    const done = job.status === "completed";
    const progress = Number.isFinite(Number(job.progress_percent)) ? Math.max(0, Math.min(100, Number(job.progress_percent))) : 0;
    const scenes = job.scenes || [];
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
            <div class="figure-grid">${(job.figures || []).map(figure => `<figure class="figure-card"><img src="${esc(figure.image_url)}" alt="${esc(figure.caption || 'Extracted source figure')}" loading="lazy"><figcaption><strong>${esc(figure.caption || `Figure on page ${figure.page_number}`)}</strong><span class="small muted">${esc(figure.status)} · ${esc(figure.recommended_use)}</span></figcaption></figure>`).join("")}</div>
          </section>` : ""}
          <section class="panel">
            <p class="eyebrow">Scenes</p>
            ${scenes.length ? `<table class="scene-table"><thead><tr><th>#</th><th>Scene</th><th>Status</th><th>Duration</th></tr></thead><tbody>${scenes.map(s => `<tr><td>${Number(s.scene_index) + 1}</td><td>${esc(s.title || s.scene_id)}</td><td>${esc(s.status || "—")}</td><td>${fmtDuration(s.measured_duration_seconds ?? s.target_duration_seconds)}</td></tr>`).join("")}</tbody></table>` : `<p class="muted small">Scene data appears after scene planning and generation.</p>`}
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
      app.innerHTML = `<div class="page-head"><div><p class="eyebrow">Project</p><h1>Not found</h1><p>${esc(error.message)}</p></div><div class="actions"><a class="btn btn-secondary" href="#/workspace">Back to studio</a></div></div>`;
    }
  }

  async function route() {
    clearTimeout(state.pollTimer);
    const hash = location.hash.replace(/^#/, "") || "/";
    const parts = hash.split("/").filter(Boolean);
    if (!state.config) {
      try { state.config = await api("/api/config"); } catch (_) { state.config = {}; }
    }
    if (parts[0] !== "how") window.scrollTo(0, 0);
    if (parts.length === 0) { document.title = "Lecture — Educational Video Studio"; landing(); }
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
  route();
})();
