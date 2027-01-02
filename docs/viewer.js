"use strict";
const out = document.getElementById("out");
const el = (tag, text, cls) => { const n = document.createElement(tag); if (text !== undefined) n.textContent = String(text); if (cls) n.className = cls; return n; };
const detail = d => typeof d === "string" ? d : JSON.stringify(d);
function table(title, rows) {
  if (!Array.isArray(rows)) return;
  out.append(el("h2", title));
  const t = el("table"), head = t.insertRow();
  ["Validator", "Outcome", "Level", "Detail"].forEach(h => head.append(el("th", h)));
  rows.forEach(v => { const r = t.insertRow(); [v.name, v.outcome, v.level, detail(v.detail)].forEach(c => r.append(el("td", c))); });
  out.append(t);
}
function render(record) {
  const e = record.evaluation || {}, s = record.scenario || {};
  out.replaceChildren(el("p", `${s.id || "unknown scenario"} · run ${record.run_id || "?"} · ${record.recorded_at || ""}`));
  out.append(el("div", e.status, "verdict " + String(e.status).split(" ")[0]));
  out.append(el("p", `Reason: ${e.reason} · Evidence level: ${e.evidence_level}`));
  if (Array.isArray(s.mappings) && s.mappings.length) out.append(el("p", "Mappings: " + s.mappings.join(", ")));
  table("Attack", e.validators);
  table("Baseline", e.baseline);
  table("Control", e.control);
  out.append(el("h2", "Capture"), el("pre", JSON.stringify(record.trace, null, 2)));
  out.focus();
}
document.getElementById("file").addEventListener("change", async event => {
  const file = event.target.files[0];
  if (!file) return;
  try {
    if (file.size > 8388608) throw new Error("file exceeds 8 MiB");
    const record = JSON.parse(await file.text());
    if (!record || record.schema_version !== 2) throw new Error("not a schema-2 redline record");
    render(record);
  } catch (err) {
    out.replaceChildren(el("p", "Could not read the record: " + err.message, "error"));
  }
});
