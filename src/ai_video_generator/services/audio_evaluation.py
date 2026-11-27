"""Fixed human audio-evaluation benchmark and static review page.

The benchmark script is a constant: every candidate must synthesize exactly the
same text. The page is deliberately a local static app so a reviewer can open it
without accounts or a running model service. It never selects a winner.
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Iterable, Mapping

HUMAN_EVAL_SCRIPT_ID = "human-eval-v1"
HUMAN_EVAL_SCRIPT = """
خلينا نفهم الفكرة من الأول. تخيل إن عندنا Neural Network بتتعلم من البيانات.
كل طبقة فيها Weights و Bias، ولما البيانات تدخل بتحصل Activation Function.
بعد كده بنحسب Loss Function، وبنستخدم Gradient Descent و Backpropagation
عشان نحدّث الأوزان. الـ Learning Rate بتحدد حجم الخطوة: لو كبيرة أوي التدريب
ممكن يتقلب، ولو صغيرة أوي هياخد وقت طويل.

عندنا كمان CNN بتستخدم Convolution و Kernel و Feature Map، و LSTM مناسبة
للسلاسل، و ML بشكل عام بيعتمد على Tensor و Matrix و Vector. الـ API بتاعت
التدريب ممكن ترجع JSON، والـ ML pipeline بتشتغل على batches.

تعالى نجرب مثال رياضي بسيط: عندنا fraction اسمها ثلاثة أرباع، يعني
numerator = 3 و denominator = 4. لو جمعنا 1/2 + 1/4 = 3/4، وده بيساوي 0.75.
والـ ratio بين 3 و 4 هو 3:4، والـ percentage حوالي 75%. لاحظ إن الـ numerator
والـ denominator لازم يكونوا واضحين، والـ denominator ما ينفعش يكون صفر.

طيب، إزاي نتأكد إن الـ model بيتعلم صح؟ بنقارن الـ Loss على بيانات جديدة،
ونتابع Overfitting و Underfitting. ولو الـ Learning Rate مناسبة، التدريب
بيتحسن خطوة بخطوة.
""".strip()

HUMAN_EVAL_PROFILE = "human-eval-v1"
HUMAN_EVAL_CANDIDATES: tuple[dict[str, str], ...] = (
    {
        "name": "edge-salma",
        "label": "Edge Salma",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural",
        "language": "ar-EG",
        "strategy": "single_voice",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-shakir",
        "label": "Edge Shakir",
        "provider": "edge-tts",
        "voice": "ar-EG-ShakirNeural",
        "language": "ar-EG",
        "strategy": "single_voice",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-ava-multilingual",
        "label": "Ava multilingual",
        "provider": "edge-tts",
        "voice": "en-US-AvaMultilingualNeural",
        "language": "ar-EG (auto-detect)",
        "strategy": "single_multilingual_voice",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "edge-emma-multilingual",
        "label": "Emma multilingual",
        "provider": "edge-tts",
        "voice": "en-US-EmmaMultilingualNeural",
        "language": "ar-EG (auto-detect)",
        "strategy": "single_multilingual_voice",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "salma-aria-segmented",
        "label": "Salma + Aria segmented",
        "provider": "edge-tts",
        "voice": "ar-EG-SalmaNeural + en-US-AriaNeural",
        "language": "ar-EG + en",
        "strategy": "segmented_pronunciation",
        "licensing": "Experimental; no documented commercial grant for Edge.",
    },
    {
        "name": "azure-salma-ssml",
        "label": "Azure Salma SSML",
        "provider": "azure_speech",
        "voice": "ar-EG-SalmaNeural + en-US-AriaNeural",
        "language": "ar-EG + en",
        "strategy": "ssml_language_switch",
        "licensing": "Licensed Azure AI Speech; $15/1M neural characters, 0.5M free/month.",
    },
)

RATING_DIMENSIONS: tuple[tuple[str, str], ...] = (
    ("dialect", "Egyptian dialect authenticity"),
    ("naturalness", "Naturalness"),
    ("pronunciation_clarity", "Pronunciation clarity"),
    ("technical_english", "English technical-term pronunciation"),
    ("rhythm", "Rhythm and intonation"),
    ("transitions", "Sentence transitions"),
    ("comfort", "Listening comfort"),
    ("overall", "Overall preference"),
)

_STORAGE_KEY = "aivg-human-audio-eval-v1"


def script_sha256(text: str = HUMAN_EVAL_SCRIPT) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _html_escape(value: Any) -> str:
    text = str(value)
    return (
        text.replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


def _status_label(status: str) -> str:
    return {
        "generated": "Generated",
        "BLOCKED": "BLOCKED",
        "failed": "FAILED",
    }.get(status, status)


def _metrics_rows(candidate: Mapping[str, Any]) -> str:
    if candidate.get("status") != "generated":
        return (
            "<tr><th>Status</th><td class=\"bad\">"
            + _html_escape(_status_label(str(candidate.get("status"))))
            + "</td></tr>"
            + "<tr><th>Reason</th><td>"
            + _html_escape(candidate.get("reason") or candidate.get("error") or "—")
            + "</td></tr>"
        )
    metrics = (
        ("Duration", f"{candidate.get('duration_seconds')} s"),
        ("Sample rate", f"{candidate.get('sample_rate')} Hz"),
        ("Channels", candidate.get("channels")),
        ("RMS", f"{candidate.get('rms_dbfs')} dBFS"),
        ("Peak", f"{candidate.get('peak_dbfs')} dBFS"),
        ("Clipping", f"{float(candidate.get('clipping_ratio') or 0):.4%}"),
        ("Silence", f"{float(candidate.get('silence_ratio') or 0):.1%}"),
        ("Max pause", f"{candidate.get('max_pause_seconds')} s"),
        ("Latency", f"{candidate.get('latency_seconds')} s"),
    )
    return "".join(
        f"<tr><th>{_html_escape(label)}</th><td>{_html_escape(value)}</td></tr>"
        for label, value in metrics
    )


def _rating_form(
    candidate_id: str,
    dimensions_spec: tuple[tuple[str, str], ...] = RATING_DIMENSIONS,
) -> str:
    dimensions = "".join(
        f"""
        <label class="rating-row">
          <span>{_html_escape(label)}</span>
          <select name="{key}" aria-label="{_html_escape(label)}">
            <option value="">Not rated</option>
            <option value="1">1 — unusable</option>
            <option value="2">2 — poor</option>
            <option value="3">3 — acceptable</option>
            <option value="4">4 — good</option>
            <option value="5">5 — excellent</option>
          </select>
        </label>"""
        for key, label in dimensions_spec
    )
    return f"""
      <form class="rating" data-candidate="{_html_escape(candidate_id)}">
        <div class="rating-grid">{dimensions}</div>
        <label class="check"><input type="checkbox" name="unacceptable"> Mark this candidate unacceptable</label>
        <label class="comments">Words pronounced incorrectly
          <textarea name="mispronounced_words" rows="2" placeholder="Write each incorrect word on a line, or quote the sentence..."></textarea>
        </label>
        <label class="comments">Comments
          <textarea name="comments" rows="3" placeholder="Pronunciation, dialect, rhythm, comfort, specific words..."></textarea>
        </label>
        <div class="actions">
          <button type="button" class="save">Save rating</button>
          <span class="save-status" role="status"></span>
        </div>
      </form>
    """


def _difficult_phrase_block(candidate: Mapping[str, Any]) -> str:
    audio = candidate.get("difficult_audio_file")
    text = candidate.get("difficult_script")
    if not audio or not text:
        return ""
    return f"""
      <div class="difficult">
        <p class="eyebrow">Dedicated pronunciation sample</p>
        <p>{_html_escape(text)}</p>
        <audio controls preload="metadata" src="{_html_escape(audio)}"></audio>
      </div>
    """


def _word_samples_block(candidate: Mapping[str, Any]) -> str:
    samples = candidate.get("word_samples") or []
    if not samples:
        return ""
    rows = "".join(
        f"""
        <div class="word-sample">
          <strong>{_html_escape(item.get("word"))}</strong>
          <audio controls preload="metadata" src="{_html_escape(item.get("audio_file"))}"></audio>
          <span class="small">spoken as: {_html_escape(item.get("speech_text"))}</span>
        </div>"""
        for item in samples
        if item.get("audio_file")
    )
    if not rows:
        return ""
    return f"""
      <div class="difficult">
        <p class="eyebrow">Isolated difficult words</p>
        <div class="word-grid">{rows}</div>
      </div>
    """


def _candidate_card(
    candidate: Mapping[str, Any],
    script: str,
    dimensions_spec: tuple[tuple[str, str], ...] = RATING_DIMENSIONS,
) -> str:
    name = str(candidate.get("name"))
    spec = next(
        (item for item in HUMAN_EVAL_CANDIDATES if item["name"] == name),
        {},
    )
    spec = {
        **spec,
        "label": candidate.get("label") or spec.get("label") or name,
        "provider": candidate.get("provider") or spec.get("provider", ""),
        "voice": candidate.get("voice") or spec.get("voice", ""),
        "language": candidate.get("language") or spec.get("language", ""),
        "strategy": candidate.get("strategy") or spec.get("strategy", ""),
        "licensing": candidate.get("licensing") or spec.get("licensing", ""),
    }
    status = str(candidate.get("status"))
    audio = ""
    if status == "generated" and candidate.get("audio_file"):
        audio = (
            f'<audio controls preload="metadata" src="{_html_escape(candidate["audio_file"])}"></audio>'
            f'<p class="small"><a href="{_html_escape(candidate["audio_file"])}" download>Download sample</a></p>'
        )
    else:
        audio = (
            '<div class="blocked" role="note"><strong>'
            + _html_escape(_status_label(status))
            + "</strong><span>"
            + _html_escape(candidate.get("reason") or candidate.get("error") or "No audio")
            + "</span></div>"
        )
    return f"""
    <article class="candidate" id="candidate-{_html_escape(name)}" data-candidate="{_html_escape(name)}" data-status="{_html_escape(status)}">
      <header>
        <div>
          <p class="eyebrow">{_html_escape(spec.get("strategy", ""))}</p>
          <h2>{_html_escape(spec.get("label", name))}</h2>
        </div>
        <span class="status {('good' if status == 'generated' else 'bad')}">{_html_escape(_status_label(status))}</span>
      </header>
      <dl class="meta">
        <div><dt>Provider</dt><dd>{_html_escape(spec.get("provider", ""))}</dd></div>
        <div><dt>Voice</dt><dd>{_html_escape(spec.get("voice", ""))}</dd></div>
        <div><dt>Language</dt><dd>{_html_escape(spec.get("language", ""))}</dd></div>
        <div><dt>Licensing</dt><dd>{_html_escape(spec.get("licensing", ""))}</dd></div>
      </dl>
      {audio}
      {_difficult_phrase_block(candidate)}
      {_word_samples_block(candidate)}
      <details class="script-details"><summary>Show the identical benchmark script</summary><pre>{_html_escape(script)}</pre></details>
      <table class="metrics"><tbody>{_metrics_rows(candidate)}</tbody></table>
      {_rating_form(name, dimensions_spec)}
    </article>
    """


def write_evaluation_page(
    output_dir: Path,
    report: Mapping[str, Any],
    *,
    script: str = HUMAN_EVAL_SCRIPT,
    script_id: str = HUMAN_EVAL_SCRIPT_ID,
    page_title: str = "Egyptian Arabic voice evaluation",
    dimensions: tuple[tuple[str, str], ...] = RATING_DIMENSIONS,
    storage_key: str = _STORAGE_KEY,
    notice: str | None = None,
) -> Path:
    """Write a self-contained static evaluation page; return index path."""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    candidates = list(report.get("candidates") or [])
    script_hash = script_sha256(script)
    cards = "".join(_candidate_card(candidate, script, dimensions) for candidate in candidates)
    candidate_names = [str(item.get("name")) for item in candidates]
    html = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<link rel="icon" href="data:,">
<title>Human Voice Evaluation — {_html_escape(script_id)}</title>
<link rel="stylesheet" href="eval.css">
</head>
<body>
<header class="top">
  <div>
    <p class="eyebrow">Local human review</p>
    <h1>{_html_escape(page_title)}</h1>
    <p class="lede">Listen to the same educational script from every available candidate, then rate each one. No winner is selected automatically.</p>
  </div>
  <div class="reviewer">
    <label>Reviewer name <input id="reviewer" autocomplete="name" placeholder="Your name"></label>
    <label>Review date <input id="review-date" type="date"></label>
    <button id="export" type="button">Export ratings JSON</button>
    <p id="export-status" class="small" role="status"></p>
  </div>
</header>
<p class="notice">{notice or "Human listening status: <strong>PENDING</strong>. Ratings are stored only in this browser until you export them. Serve this folder locally, for example <code>python -m http.server 8765</code>, then open <code>http://127.0.0.1:8765/</code>."}</p>
<div class="layout">
  <aside class="script-panel">
    <p class="eyebrow">Fixed script · {_html_escape(script_id)}</p>
    <p class="small">SHA-256: <code>{script_hash}</code></p>
    <pre>{_html_escape(script)}</pre>
    <p class="small">Every generated sample uses this exact text. Azure is shown as BLOCKED because credentials are not configured.</p>
  </aside>
  <main id="candidates">{cards}</main>
</div>
<script>window.AIVG_EVAL = {json.dumps({"storage_key": storage_key, "script_id": script_id, "script_sha256": script_hash, "candidates": candidate_names, "dimensions": [key for key, _ in dimensions]}, ensure_ascii=False)};</script>
<script src="eval.js"></script>
</body>
</html>
"""
    (output_dir / "index.html").write_text(html, encoding="utf-8")
    (output_dir / "eval.css").write_text(_CSS, encoding="utf-8")
    (output_dir / "eval.js").write_text(_JS, encoding="utf-8")
    (output_dir / "candidates.json").write_text(
        json.dumps(
            {
                "script_id": script_id,
                "script_sha256": script_hash,
                "script": script,
                "candidates": candidates,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    return output_dir / "index.html"


_CSS = """
:root { --ink:#172033; --muted:#667085; --line:#d8dee9; --bg:#f5f2eb; --card:#fffdf8; --accent:#a2492b; --good:#1f7a4c; --bad:#a32020; }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:16px/1.55 ui-serif, Georgia, "Times New Roman", serif; }
.top { display:flex; justify-content:space-between; gap:32px; padding:38px 42px 22px; border-bottom:1px solid var(--line); background:#fbf8f1; }
h1 { margin:4px 0 8px; font-size:40px; line-height:1.05; letter-spacing:-.03em; }
h2 { margin:2px 0 0; font-size:24px; }
.eyebrow { margin:0; color:var(--accent); font:700 11px/1.4 ui-sans-serif, system-ui, sans-serif; letter-spacing:.14em; text-transform:uppercase; }
.lede { max-width:720px; margin:0; color:var(--muted); }
.reviewer { min-width:280px; display:grid; gap:8px; }
label { font:600 13px/1.4 ui-sans-serif, system-ui, sans-serif; }
input, select, textarea { width:100%; padding:8px 10px; border:1px solid var(--line); border-radius:7px; background:#fff; color:var(--ink); font:14px/1.4 ui-sans-serif, system-ui, sans-serif; }
button { border:0; border-radius:999px; padding:10px 18px; background:var(--accent); color:#fff; font:700 14px/1 ui-sans-serif, system-ui, sans-serif; cursor:pointer; }
.notice { margin:18px 42px; padding:12px 16px; border-left:4px solid var(--accent); background:#fff7ed; font-size:14px; }
code { font:12px/1.4 ui-monospace, SFMono-Regular, Consolas, monospace; }
.layout { display:grid; grid-template-columns:minmax(280px, 390px) minmax(0, 1fr); gap:26px; padding:24px 42px 60px; align-items:start; }
.script-panel { position:sticky; top:16px; max-height:calc(100vh - 32px); overflow:auto; padding:18px; border:1px solid var(--line); border-radius:14px; background:var(--card); }
.script-panel pre { white-space:pre-wrap; font:14px/1.65 ui-serif, Georgia, serif; }
main { display:grid; gap:20px; }
.candidate { padding:22px; border:1px solid var(--line); border-radius:14px; background:var(--card); box-shadow:0 10px 24px rgba(23,32,51,.045); }
.candidate header { display:flex; align-items:flex-start; justify-content:space-between; gap:16px; }
.status { padding:5px 10px; border-radius:999px; color:#fff; font:700 12px/1 ui-sans-serif, system-ui, sans-serif; }
.status.good { background:var(--good); } .status.bad { background:var(--bad); }
.meta { display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); gap:10px 18px; margin:18px 0; }
.meta div { min-width:0; } .meta dt { color:var(--muted); font:600 11px/1.4 ui-sans-serif, system-ui, sans-serif; text-transform:uppercase; letter-spacing:.08em; }
.meta dd { margin:2px 0 0; font:14px/1.4 ui-sans-serif, system-ui, sans-serif; overflow-wrap:anywhere; }
audio { width:100%; margin:6px 0; }
.difficult { margin:12px 0; padding:12px; border:1px solid var(--line); border-radius:10px; background:#fbf8f1; }
.word-grid { display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); gap:10px; }
.word-sample { display:grid; gap:4px; padding:8px; border:1px solid var(--line); border-radius:8px; background:#fffdf8; }
.word-sample audio { width:100%; }
@media (max-width: 760px) { .word-grid { grid-template-columns:1fr; } }
.blocked { display:grid; gap:4px; margin:12px 0; padding:14px; border:1px dashed var(--bad); border-radius:10px; color:var(--bad); background:#fff5f5; font-family:ui-sans-serif, system-ui, sans-serif; }
.script-details { margin:12px 0; font-family:ui-sans-serif, system-ui, sans-serif; font-size:13px; }
.script-details pre { white-space:pre-wrap; padding:12px; border-radius:8px; background:#f7f4ec; font:13px/1.6 ui-serif, Georgia, serif; }
.metrics { width:100%; margin:14px 0 18px; border-collapse:collapse; font:13px/1.4 ui-sans-serif, system-ui, sans-serif; }
.metrics th { width:38%; padding:6px 8px; border-top:1px solid var(--line); text-align:left; color:var(--muted); font-weight:600; }
.metrics td { padding:6px 8px; border-top:1px solid var(--line); }
.metrics .bad { color:var(--bad); font-weight:700; }
.rating { border-top:1px solid var(--line); padding-top:16px; }
.rating-grid { display:grid; grid-template-columns:repeat(2, minmax(0,1fr)); gap:10px 16px; }
.rating-row { display:grid; gap:4px; font-family:ui-sans-serif, system-ui, sans-serif; }
.check { display:flex; gap:8px; align-items:center; margin:14px 0; font-family:ui-sans-serif, system-ui, sans-serif; }
.check input { width:auto; }
.comments { display:grid; gap:5px; font-family:ui-sans-serif, system-ui, sans-serif; }
.actions { display:flex; align-items:center; gap:12px; margin-top:12px; }
.save-status { color:var(--good); font:600 13px/1.4 ui-sans-serif, system-ui, sans-serif; }
.small { color:var(--muted); font-size:12px; }
@media (max-width: 980px) { .layout { grid-template-columns:1fr; } .script-panel { position:static; max-height:none; } .top { flex-direction:column; } .rating-grid, .meta { grid-template-columns:1fr; } }
"""

_JS = r"""
(() => {
  const config = window.AIVG_EVAL;
  const key = config.storage_key;
  const read = () => {
    try { return JSON.parse(localStorage.getItem(key) || "{}") || {}; }
    catch (_) { return {}; }
  };
  const write = (state) => localStorage.setItem(key, JSON.stringify(state));
  const formData = (form) => {
    const data = Object.fromEntries(new FormData(form).entries());
    data.unacceptable = form.querySelector('[name="unacceptable"]').checked;
    return data;
  };
  const statusFor = (id) => document.querySelector(`.candidate[data-candidate="${id}"] .save-status`);
  const markSaved = (id, state) => {
    const status = statusFor(id);
    if (!status) return;
    status.textContent = state[id] ? `Saved locally${state[id].unacceptable ? " — UNACCEPTABLE" : ""}` : "";
  };
  const restore = () => {
    const state = read();
    config.candidates.forEach((id) => {
      const form = document.querySelector(`form.rating[data-candidate="${id}"]`);
      const saved = state[id];
      if (!form || !saved) return;
      Object.entries(saved).forEach(([name, value]) => {
        if (name === "unacceptable") return;
        const field = form.elements[name];
        if (field) field.value = value;
      });
      const box = form.querySelector('[name="unacceptable"]');
      if (box) box.checked = Boolean(saved.unacceptable);
      markSaved(id, state);
    });
    const reviewer = document.getElementById("reviewer");
    const date = document.getElementById("review-date");
    if (reviewer && state.__reviewer) reviewer.value = state.__reviewer;
    if (date && state.__date) date.value = state.__date;
  };
  const bind = () => {
    document.querySelectorAll("form.rating").forEach((form) => {
      form.querySelector(".save").addEventListener("click", () => {
        const id = form.dataset.candidate;
        const state = read();
        state[id] = formData(form);
        state.__reviewer = document.getElementById("reviewer")?.value || "";
        state.__date = document.getElementById("review-date")?.value || "";
        state.__updated_at = new Date().toISOString();
        write(state);
        markSaved(id, state);
      });
    });
    document.getElementById("export")?.addEventListener("click", () => {
      const state = read();
      const reviewer = document.getElementById("reviewer")?.value || state.__reviewer || "";
      const date = document.getElementById("review-date")?.value || state.__date || "";
      const payload = {
        schema_version: "1.0",
        script_id: config.script_id,
        script_sha256: config.script_sha256,
        reviewer,
        review_date: date,
        exported_at: new Date().toISOString(),
        status: "HUMAN_REVIEW_RECORDED",
        candidates: config.candidates.map((id) => ({ candidate: id, ...(state[id] || {}) })),
        note: "No winner is selected automatically. A human must choose the production candidate.",
      };
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
      const link = document.createElement("a");
      link.href = URL.createObjectURL(blob);
      link.download = `human-audio-eval-${date || "undated"}.json`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(link.href);
      const status = document.getElementById("export-status");
      if (status) status.textContent = "Ratings exported. No winner was selected.";
    });
  };
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", () => { restore(); bind(); });
  else { restore(); bind(); }
})();
"""


def validate_human_eval_report(report: Mapping[str, Any]) -> list[str]:
    """Return human-readable consistency problems for a generated report."""
    issues: list[str] = []
    if report.get("profile") != HUMAN_EVAL_PROFILE:
        issues.append(f"profile must be {HUMAN_EVAL_PROFILE!r}")
    if report.get("script_id") != HUMAN_EVAL_SCRIPT_ID:
        issues.append(f"script_id must be {HUMAN_EVAL_SCRIPT_ID!r}")
    if report.get("script") != HUMAN_EVAL_SCRIPT:
        issues.append("report script does not match the fixed benchmark script")
    names = [str(item.get("name")) for item in report.get("candidates") or []]
    expected = [item["name"] for item in HUMAN_EVAL_CANDIDATES]
    if names != expected:
        issues.append(f"candidate order mismatch: {names!r} != {expected!r}")
    for candidate in report.get("candidates") or []:
        if candidate.get("status") == "generated":
            if not candidate.get("audio_file"):
                issues.append(f"{candidate.get('name')}: generated without audio_file")
            if candidate.get("script_sha256") != script_sha256():
                issues.append(f"{candidate.get('name')}: script hash mismatch")
        if candidate.get("status") == "BLOCKED" and not candidate.get("reason"):
            issues.append(f"{candidate.get('name')}: blocked without a reason")
    return issues


__all__ = [
    "HUMAN_EVAL_CANDIDATES",
    "HUMAN_EVAL_PROFILE",
    "HUMAN_EVAL_SCRIPT",
    "HUMAN_EVAL_SCRIPT_ID",
    "RATING_DIMENSIONS",
    "script_sha256",
    "validate_human_eval_report",
    "write_evaluation_page",
]
