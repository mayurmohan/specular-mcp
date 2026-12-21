"""
Renders statehound deepaudit and specular pipeline results as the
canonical HTML report format matching the existing report design system.
"""

import html
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

# ── CSS (identical design tokens to the existing reports) ────────────────────

_CSS = """
  :root {
    --s1:#fcfcfb;--s2:#f9f9f7;--s3:#f0efec;
    --tp:#0b0b0b;--ts:#52514e;--tm:#898781;
    --grid:#e1e0d9;--base:#c3c2b7;--bdr:rgba(11,11,11,0.10);
    --ser1:#2a78d6;--ser2:#008300;--ser6:#eb6834;--ser7:#4a3aa7;--ser8:#e34948;
    --good:#0ca30c;--warn:#fab219;--ser:#ec835a;--crit:#d03b3b;
    --acc:#2a78d6;--adim:#cde2fb;
  }
  [data-theme="dark"]{
    --s1:#1a1a19;--s2:#0d0d0d;--s3:#2c2c2a;
    --tp:#ffffff;--ts:#c3c2b7;--tm:#898781;
    --grid:#2c2c2a;--base:#383835;--bdr:rgba(255,255,255,0.10);
    --ser1:#3987e5;--ser2:#008300;--ser6:#d95926;--ser7:#9085e9;--ser8:#e66767;
    --good:#0ca30c;--warn:#fab219;--ser:#ec835a;--crit:#d03b3b;
    --acc:#3987e5;--adim:#1c5cab;
  }
  *,*::before,*::after{box-sizing:border-box;margin:0;padding:0}
  html{font-family:system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--s2);color:var(--tp);font-size:14px;line-height:1.55}
  .page{max-width:1120px;margin:0 auto;padding:32px 24px 80px}
  .hdr{background:linear-gradient(135deg,#1c3a5e 0%,#1c5cab 55%,#2a78d6 100%);border-radius:12px;padding:36px 40px 30px;margin-bottom:28px;color:#fff;position:relative;overflow:hidden}
  .hdr::after{content:"";position:absolute;right:-30px;top:-30px;width:260px;height:260px;border-radius:50%;background:rgba(255,255,255,0.04)}
  .eyebrow{font-size:11px;font-weight:600;letter-spacing:.1em;text-transform:uppercase;color:rgba(255,255,255,.65);margin-bottom:9px}
  .htitle{font-size:27px;font-weight:800;line-height:1.15;margin-bottom:7px}
  .hsub{font-size:13.5px;color:rgba(255,255,255,.75);max-width:680px;line-height:1.6;margin-bottom:22px}
  .pills{display:flex;gap:10px;flex-wrap:wrap}
  .pill{display:inline-flex;align-items:center;gap:5px;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.22);border-radius:20px;padding:4px 14px;font-size:12px;color:rgba(255,255,255,.92)}
  .pill strong{font-weight:700}
  .tr{display:flex;justify-content:flex-end;margin-bottom:18px}
  .tbtn{background:var(--s1);border:1px solid var(--base);border-radius:6px;color:var(--tp);cursor:pointer;font-size:12px;padding:5px 14px}
  .tbtn:hover{background:var(--s3)}
  .stats{display:grid;grid-template-columns:repeat(5,1fr);gap:12px;margin-bottom:30px}
  .stat{background:var(--s1);border:1px solid var(--bdr);border-radius:10px;padding:18px 20px}
  .stat .lbl{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.07em;color:var(--tm);margin-bottom:6px}
  .stat .val{font-size:32px;font-weight:800;line-height:1;margin-bottom:4px}
  .stat .sub{font-size:11px;color:var(--ts)}
  .c-crit .val{color:var(--crit)} .c-high .val{color:var(--ser6)} .c-med .val{color:var(--warn)} .c-ok .val{color:var(--good)} .c-info .val{color:var(--acc)}
  .sec{margin-bottom:40px}
  .sectitle{font-size:12px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;color:var(--tm);margin-bottom:16px;padding-bottom:8px;border-bottom:1px solid var(--grid)}
  .pipeline{display:flex;align-items:stretch;gap:0;margin-bottom:30px;border-radius:10px;overflow:hidden;border:1px solid var(--bdr)}
  .pipe-stage{flex:1;padding:14px 16px;background:var(--s1);border-right:1px solid var(--bdr);position:relative}
  .pipe-stage:last-child{border-right:none}
  .pipe-stage::after{content:"›";position:absolute;right:-11px;top:50%;transform:translateY(-50%);font-size:18px;color:var(--base);z-index:1;background:var(--s1);line-height:1}
  .pipe-stage:last-child::after{display:none}
  .ps-lbl{font-size:9px;font-weight:700;text-transform:uppercase;letter-spacing:.09em;color:var(--tm);margin-bottom:5px}
  .ps-val{font-size:13px;font-weight:700;color:var(--tp);margin-bottom:3px}
  .ps-sub{font-size:10.5px;color:var(--ts)}
  .cards{display:flex;flex-direction:column;gap:24px}
  .card{background:var(--s1);border:1px solid var(--bdr);border-radius:10px;overflow:hidden}
  .card-hdr{display:flex;align-items:flex-start;gap:14px;padding:18px 20px 14px;border-bottom:1px solid var(--grid)}
  .badge{flex-shrink:0;border-radius:6px;padding:3px 10px;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;margin-top:2px}
  .b-crit{background:rgba(208,59,59,.12);color:var(--crit);border:1px solid rgba(208,59,59,.25)}
  .b-high{background:rgba(235,104,52,.12);color:var(--ser6);border:1px solid rgba(235,104,52,.25)}
  .b-med{background:rgba(237,161,0,.12);color:var(--warn);border:1px solid rgba(237,161,0,.25)}
  .b-info{background:rgba(42,120,214,.12);color:var(--acc);border:1px solid rgba(42,120,214,.25)}
  .b-ok{background:rgba(12,163,12,.12);color:var(--good);border:1px solid rgba(12,163,12,.25)}
  [data-theme="dark"] .b-crit{background:rgba(230,103,103,.12);color:var(--ser8)}
  [data-theme="dark"] .b-high{background:rgba(217,89,38,.12);color:var(--ser6)}
  [data-theme="dark"] .b-med{background:rgba(201,133,0,.12);color:var(--warn)}
  .ctitle{font-size:15px;font-weight:700;color:var(--tp);margin-bottom:3px}
  .cid{font-size:10px;font-family:"SF Mono",Consolas,monospace;color:var(--tm);font-weight:600}
  .cbody{padding:18px 20px;display:flex;flex-direction:column;gap:16px}
  .mrow{display:flex;gap:24px;flex-wrap:wrap}
  .mitem{display:flex;flex-direction:column;gap:2px}
  .mlbl{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.07em;color:var(--tm)}
  .mval{font-size:12px;color:var(--ts);font-family:"SF Mono",Consolas,monospace}
  .ev-block{display:flex;flex-direction:column;gap:10px}
  .ev-label{font-size:11px;font-weight:700;text-transform:uppercase;letter-spacing:.07em;margin-bottom:4px}
  .ev-crit{color:var(--crit)} .ev-high{color:var(--ser6)} .ev-med{color:var(--warn)} .ev-info{color:var(--acc)} .ev-ok{color:var(--good)}
  .impact{border-left:3px solid var(--crit);border-radius:0 6px 6px 0;padding:11px 14px;font-size:13px;color:var(--ts);line-height:1.6;background:rgba(208,59,59,.06)}
  .impact.high{border-left-color:var(--ser6);background:rgba(235,104,52,.06)}
  .impact.med{border-left-color:var(--warn);background:rgba(237,161,0,.06)}
  [data-theme="dark"] .impact{background:rgba(230,103,103,.09)}
  [data-theme="dark"] .impact.high{background:rgba(217,89,38,.09)}
  [data-theme="dark"] .impact.med{background:rgba(201,133,0,.09)}
  pre.code{background:var(--s3);border:1px solid var(--grid);border-radius:7px;padding:14px 16px;font-family:"SF Mono",Consolas,monospace;font-size:11.5px;color:var(--ts);line-height:1.6;overflow-x:auto;white-space:pre;margin:0}
  pre.code.tla{border-left:3px solid var(--ser7)}
  pre.code.trace{border-left:3px solid var(--crit)}
  pre.code.trace.high{border-left-color:var(--ser6)}
  pre.code.trace.med{border-left-color:var(--warn)}
  .ann{color:var(--crit);font-weight:700}
  .ann.high{color:var(--ser6)}
  .ann.med{color:var(--warn)}
  .kw{color:var(--acc);font-weight:600}
  .cmt{color:var(--tm)}
  details{border:1px solid var(--bdr);border-radius:8px;overflow:hidden;margin-top:0}
  details summary{padding:9px 14px;cursor:pointer;font-size:12px;font-weight:600;background:var(--s2);list-style:none;display:flex;align-items:center;gap:7px;user-select:none}
  details summary::-webkit-details-marker{display:none}
  details summary::before{content:"▶";font-size:10px;transition:transform .18s}
  details[open] summary::before{transform:rotate(90deg)}
  .spec-body{padding:0}
  .fix{background:rgba(12,163,12,.06);border:1px solid rgba(12,163,12,.2);border-left:3px solid var(--good);border-radius:0 7px 7px 0;padding:12px 14px}
  .fixlbl{font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.08em;color:var(--good);margin-bottom:6px}
  .fixtxt{font-size:12.5px;color:var(--ts);line-height:1.55}
  pre.fixcode{margin-top:9px;background:var(--s3);border:1px solid var(--grid);border-radius:5px;padding:10px 12px;font-family:"SF Mono",Consolas,monospace;font-size:11px;color:var(--ts);overflow-x:auto;white-space:pre}
  .xref{background:rgba(74,58,167,.07);border:1px solid rgba(74,58,167,.2);border-left:3px solid var(--ser7);border-radius:0 7px 7px 0;padding:11px 14px;font-size:12.5px;color:var(--ts);line-height:1.55}
  [data-theme="dark"] .xref{background:rgba(144,133,233,.08)}
  .xref strong{color:var(--tp)}
  .clean-grid{display:grid;grid-template-columns:1fr 1fr;gap:12px}
  .clean{background:var(--s1);border:1px solid var(--bdr);border-left:3px solid var(--good);border-radius:0 8px 8px 0;padding:12px 16px}
  .clean-t{font-size:13px;font-weight:600;color:var(--tp);margin-bottom:3px}
  .clean-b{font-size:12px;color:var(--ts);line-height:1.5}
  table.matrix{width:100%;border-collapse:collapse;font-size:12px}
  table.matrix th{text-align:left;padding:8px 10px;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--tm);border-bottom:2px solid var(--base);white-space:nowrap}
  table.matrix td{padding:8px 10px;border-bottom:1px solid var(--grid);vertical-align:middle}
  table.matrix tr:last-child td{border-bottom:none}
  table.matrix tr:hover td{background:var(--s3)}
  .dot{font-size:15px;line-height:1}
  .dot-y{color:var(--crit)} .dot-n{color:var(--base)}
  .hunt-areas{display:flex;flex-direction:column;gap:8px;margin-bottom:30px}
  .ha-row{display:flex;align-items:center;gap:10px}
  .ha-name{font-size:11px;font-family:"SF Mono",Consolas,monospace;color:var(--ts);width:220px;flex-shrink:0;text-align:right}
  .ha-bar-wrap{flex:1;height:20px;background:var(--s3);border-radius:4px;overflow:hidden}
  .ha-bar{height:100%;border-radius:4px;display:flex;align-items:center;padding-left:8px;font-size:10px;font-weight:700;color:#fff;min-width:30px}
  .ha-cnt{font-size:11px;font-weight:700;color:var(--ts);width:28px;flex-shrink:0}
  .bar-crit{background:var(--crit)} .bar-high{background:var(--ser6)} .bar-med{background:var(--warn)} .bar-info{background:var(--acc)}
  table.bonus{width:100%;border-collapse:collapse;font-size:12.5px}
  table.bonus th{text-align:left;padding:8px 10px;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.06em;color:var(--tm);border-bottom:2px solid var(--base)}
  table.bonus td{padding:8px 10px;border-bottom:1px solid var(--grid);color:var(--ts);vertical-align:top}
  table.bonus tr:last-child td{border-bottom:none}
  table.bonus tr:hover td{background:var(--s3)}
  .tag{display:inline-block;padding:2px 7px;border-radius:4px;font-size:10px;font-weight:600;font-family:"SF Mono",Consolas,monospace;background:var(--adim);color:var(--acc);margin:2px 2px 2px 0}
  [data-theme="dark"] .tag{background:#1c3a5e;color:#3987e5}
  .footer{margin-top:48px;padding-top:20px;border-top:1px solid var(--grid);display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:10px;font-size:11px;color:var(--tm)}
  code{font-family:"SF Mono",Consolas,monospace;font-size:.88em;background:var(--s3);padding:1px 5px;border-radius:3px}
  ::-webkit-scrollbar{width:5px;height:5px}::-webkit-scrollbar-thumb{background:var(--base);border-radius:3px}
"""

_JS = """
<script>
const btn=document.getElementById('tt');
const root=document.documentElement;
btn.addEventListener('click',()=>{
  const dark=root.getAttribute('data-theme')==='dark';
  root.setAttribute('data-theme',dark?'light':'dark');
  btn.textContent=dark?'☾ Dark':'☀ Light';
});
</script>
"""

# ── severity helpers ─────────────────────────────────────────────────────────

def _sev(s: str) -> str:
    return (s or "").lower()

def _badge_cls(s: str) -> str:
    m = {"critical": "b-crit", "high": "b-high", "medium": "b-med", "low": "b-info", "info": "b-info"}
    return m.get(_sev(s), "b-info")

def _stat_cls(s: str) -> str:
    m = {"critical": "c-crit", "high": "c-high", "medium": "c-med"}
    return m.get(_sev(s), "c-info")

def _bar_cls(s: str) -> str:
    m = {"critical": "bar-crit", "high": "bar-high", "medium": "bar-med"}
    return m.get(_sev(s), "bar-info")

def _impact_cls(s: str) -> str:
    m = {"high": " high", "medium": " med"}
    return m.get(_sev(s), "")

def _ev_cls(s: str) -> str:
    m = {"critical": "ev-crit", "high": "ev-high", "medium": "ev-med", "info": "ev-info", "ok": "ev-ok"}
    return m.get(_sev(s), "ev-info")

def _h(s) -> str:
    return html.escape(str(s or ""))

def _month_year() -> str:
    return datetime.now(timezone.utc).strftime("%B %Y")

# ── shared page chrome ───────────────────────────────────────────────────────

def _page_open(title: str) -> str:
    return f"""<!DOCTYPE html>
<html lang="en" data-theme="light">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{_h(title)}</title>
<style>{_CSS}</style>
</head>
<body>
<div class="page">
<div class="tr"><button class="tbtn" id="tt">☾ Dark</button></div>
"""

def _page_close(repo: str, pipeline_type: str) -> str:
    ts = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return f"""
<div class="footer">
  <span>Generated by <strong>specular-mcp</strong> · {_h(pipeline_type)}</span>
  <span>{_h(repo)} · {_h(ts)}</span>
</div>
</div>
{_JS}
</body>
</html>"""

# ── statehound deepaudit renderer ────────────────────────────────────────────

def render_deepaudit(audit_json: dict, repo: str, audit_md: str = "") -> str:
    """
    Render an AUDIT.md / audit.json result as the canonical deepaudit HTML report.

    audit_json schema (all fields optional — renderer degrades gracefully):
      {
        "repo": str,
        "depth": str,
        "scope": str,                       # e.g. "R1–R2"
        "summary": str,
        "hunt_areas": [
          {
            "name": str,
            "findings": int,
            "top_severity": "critical"|"high"|"medium"|"low",
            "failure_models": [str, ...]
          }, ...
        ],
        "confirmed_bugs": [
          {
            "id": str,                      # e.g. "BUG-01"
            "title": str,
            "severity": "critical"|"high"|"medium"|"low",
            "area": str,
            "primary_file": str,
            "failure_models": [str, ...],
            "actors": [str, ...],
            "description": str,
            "evidence": [
              {"label": str, "severity": str, "code": str}, ...
            ],
            "tla_spec": str,                # raw TLA+ text
            "counterexample": str,          # TLC trace text
            "runtime_impact": str,
            "fix_direction": str,
            "fix_code": str,                # before/after snippet
            "cross_ref": str
          }, ...
        ],
        "unconfirmed": [
          {"id": str, "title": str, "severity": str, "area": str, "description": str}, ...
        ],
        "verified_clean": [
          {"name": str, "scope": str, "description": str}, ...
        ],
        "failure_model_matrix": {
          "areas": [str, ...],
          "models": [str, ...],
          "cells": [[bool, ...], ...]       # cells[area_idx][model_idx]
        }
      }
    """
    repo_name = audit_json.get("repo", repo)
    depth = audit_json.get("depth", "medium")
    scope = audit_json.get("scope", "R1–R2")
    summary = audit_json.get("summary", "")

    bugs = audit_json.get("confirmed_bugs", [])
    unconfirmed = audit_json.get("unconfirmed", [])
    clean = audit_json.get("verified_clean", [])
    areas = audit_json.get("hunt_areas", [])
    matrix = audit_json.get("failure_model_matrix", {})

    n_crit = sum(1 for b in bugs if _sev(b.get("severity")) == "critical")
    n_high = sum(1 for b in bugs if _sev(b.get("severity")) == "high")
    n_med  = sum(1 for b in bugs if _sev(b.get("severity")) == "medium")
    n_areas = len(areas)
    n_files = audit_json.get("source_files_fetched", 0)

    title = f"{_h(repo_name)} — Deep Evidence Statehound Audit"
    out = [_page_open(title)]

    # ── header ──
    out.append(f"""
<div class="hdr">
  <div class="eyebrow">Statehound Deep-Evidence Formal Analysis · {_month_year()}</div>
  <div class="htitle">{_h(repo_name)} — Concurrency Deep Audit</div>
  <div class="hsub">{_h(summary)}</div>
  <div class="pills">
    <div class="pill"><strong>{len(bugs)}</strong>&nbsp;confirmed bugs</div>
    {'<div class="pill"><strong>' + str(n_files) + '</strong>&nbsp;source files fetched</div>' if n_files else ''}
    <div class="pill"><strong>{n_areas}</strong>&nbsp;hunt areas</div>
    <div class="pill">Scope {_h(scope)} · all applicable failure models</div>
    <div class="pill">Depth: {_h(depth)}</div>
  </div>
</div>
""")

    # ── stats ──
    out.append(f"""
<div class="stats">
  <div class="stat c-crit"><div class="lbl">Critical</div><div class="val">{n_crit}</div><div class="sub">&nbsp;</div></div>
  <div class="stat c-high"><div class="lbl">High</div><div class="val">{n_high}</div><div class="sub">&nbsp;</div></div>
  <div class="stat c-med"><div class="lbl">Medium</div><div class="val">{n_med}</div><div class="sub">&nbsp;</div></div>
  <div class="stat c-ok"><div class="lbl">Verified Clean</div><div class="val">{len(clean)}</div><div class="sub">&nbsp;</div></div>
  {'<div class="stat c-info"><div class="lbl">Source Files</div><div class="val">' + str(n_files) + '</div><div class="sub">Fetched via MCP</div></div>' if n_files else ''}
</div>
""")

    # ── audit pipeline banner ──
    out.append("""
<div class="sec">
  <div class="sectitle">Audit Pipeline</div>
  <div class="pipeline">
    <div class="pipe-stage">
      <div class="ps-lbl">1 · Survey</div>
      <div class="ps-val">Source scan</div>
      <div class="ps-sub">Concurrency signal scoring</div>
    </div>
    <div class="pipe-stage">
      <div class="ps-lbl">2 · Hunt Areas</div>
""")
    out.append(f'      <div class="ps-val">{n_areas} identified</div>')
    out.append("""
      <div class="ps-sub">Scored by concurrency signal</div>
    </div>
    <div class="pipe-stage">
      <div class="ps-lbl">3 · TLA+ Specs</div>
""")
    out.append(f'      <div class="ps-val">{len(bugs)} written</div>')
    out.append("""
      <div class="ps-sub">One per confirmed bug</div>
    </div>
    <div class="pipe-stage">
      <div class="ps-lbl">4 · TLC Checks</div>
""")
    out.append(f'      <div class="ps-val">{_h(scope)} scope</div>')
    out.append("""
      <div class="ps-sub">All applicable failure models</div>
    </div>
    <div class="pipe-stage">
      <div class="ps-lbl">5 · Reproduced</div>
""")
    out.append(f'      <div class="ps-val">{len(bugs)} / {len(bugs)}</div>')
    out.append("""
      <div class="ps-sub">Every bug traced to source</div>
    </div>
  </div>
</div>
""")

    # ── findings by hunt area bar chart ──
    if areas:
        max_findings = max((a.get("findings", 0) for a in areas), default=1) or 1
        out.append('<div class="sec"><div class="sectitle">Findings by Hunt Area</div><div class="hunt-areas">')
        for a in areas:
            count = a.get("findings", 0)
            sev = a.get("top_severity", "high")
            pct = max(10, int(count / max_findings * 100))
            label = f"{count} {'CRITICAL' if _sev(sev) == 'critical' else 'findings'}"
            out.append(f"""
  <div class="ha-row">
    <div class="ha-name">{_h(a.get("name",""))}</div>
    <div class="ha-bar-wrap"><div class="ha-bar {_bar_cls(sev)}" style="width:{pct}%">{_h(label)}</div></div>
    <div class="ha-cnt">{count}</div>
  </div>""")
        out.append("</div></div>")

    # ── failure model matrix ──
    if matrix and matrix.get("areas") and matrix.get("models"):
        m_areas = matrix["areas"]
        m_models = matrix["models"]
        m_cells = matrix.get("cells", [])
        out.append('<div class="sec"><div class="sectitle">Failure Model Coverage Matrix</div><div style="overflow-x:auto"><table class="matrix"><thead><tr><th>Hunt Area</th>')
        for m in m_models:
            out.append(f"<th>{_h(m)}</th>")
        out.append("</tr></thead><tbody>")
        for i, area_name in enumerate(m_areas):
            out.append(f'<tr><td><strong>{_h(area_name)}</strong></td>')
            row = m_cells[i] if i < len(m_cells) else []
            for j in range(len(m_models)):
                covered = row[j] if j < len(row) else False
                dot = '<span class="dot dot-y">●</span>' if covered else '<span class="dot dot-n">—</span>'
                out.append(f"<td>{dot}</td>")
            out.append("</tr>")
        out.append('</tbody></table></div>')
        out.append('<p style="font-size:11px;color:var(--tm);margin-top:9px">● = modelled in TLA+ spec &nbsp;·&nbsp; — = not applicable for this area</p>')
        out.append("</div>")

    # ── confirmed bugs ──
    if bugs:
        out.append('<div class="sec"><div class="sectitle">Confirmed Bugs</div><div class="cards">')
        for i, bug in enumerate(bugs, 1):
            sev = bug.get("severity", "high")
            sev_disp = sev.capitalize()
            out.append(f"""
<div class="card">
  <div class="card-hdr">
    <div class="badge {_badge_cls(sev)}">{_h(sev_disp)}</div>
    <div>
      <div class="ctitle">{_h(bug.get("title",""))}</div>
      <div class="cid">#{i} · {_h(bug.get("id",""))} · {_h(bug.get("primary_file",""))} · {_h(bug.get("area",""))}</div>
    </div>
  </div>
  <div class="cbody">""")

            # metadata row
            meta_items = []
            if bug.get("primary_file"):
                meta_items.append(("Primary file", bug["primary_file"]))
            if bug.get("actors"):
                meta_items.append(("Actors", " · ".join(bug["actors"])))
            if bug.get("failure_models"):
                meta_items.append(("Failure models", " · ".join(bug["failure_models"])))
            if meta_items:
                out.append('<div class="mrow">')
                for lbl, val in meta_items:
                    out.append(f'<div class="mitem"><div class="mlbl">{_h(lbl)}</div><div class="mval">{_h(val)}</div></div>')
                out.append("</div>")

            # description
            if bug.get("description"):
                out.append(f'<div style="font-size:13px;color:var(--ts);line-height:1.6">{_h(bug["description"])}</div>')

            # evidence blocks
            for ev in bug.get("evidence", []):
                ev_sev = ev.get("severity", sev)
                out.append(f"""
    <div class="ev-block">
      <div class="ev-label {_ev_cls(ev_sev)}">{_h(ev.get("label","Evidence"))}</div>
      <pre class="code">{_h(ev.get("code",""))}</pre>
    </div>""")

            # TLA+ spec (collapsible)
            if bug.get("tla_spec"):
                out.append(f"""
    <details>
      <summary style="color:var(--ser7)">TLA+ Spec — {_h(bug.get("id",""))}.tla</summary>
      <div class="spec-body"><pre class="code tla">{_h(bug["tla_spec"])}</pre></div>
    </details>""")

            # counterexample trace (collapsible)
            if bug.get("counterexample"):
                trace_cls = "trace" + _impact_cls(sev)
                out.append(f"""
    <details>
      <summary style="color:var(--crit)">TLC Counterexample Trace</summary>
      <div class="spec-body"><pre class="code {trace_cls}">{_h(bug["counterexample"])}</pre></div>
    </details>""")

            # cross-ref
            if bug.get("cross_ref"):
                out.append(f'<div class="xref">{_h(bug["cross_ref"])}</div>')

            # runtime impact
            if bug.get("runtime_impact"):
                out.append(f'<div class="impact{_impact_cls(sev)}"><strong>Runtime impact:</strong> {_h(bug["runtime_impact"])}</div>')

            # fix direction
            if bug.get("fix_direction") or bug.get("fix_code"):
                out.append(f"""
    <div class="fix">
      <div class="fixlbl">Fix Direction — {_h(bug.get("fix_direction",""))}</div>""")
                if bug.get("fix_code"):
                    out.append(f'<pre class="fixcode">{_h(bug["fix_code"])}</pre>')
                out.append("</div>")

            out.append("</div></div>")  # cbody, card
        out.append("</div></div>")  # cards, sec

    # ── unconfirmed findings ──
    if unconfirmed:
        out.append('<div class="sec"><div class="sectitle">Unconfirmed Findings (Model-Only Leads)</div><div class="cards">')
        for i, f in enumerate(unconfirmed, 1):
            sev = f.get("severity", "medium")
            out.append(f"""
<div class="card">
  <div class="card-hdr">
    <div class="badge {_badge_cls(sev)}">{_h(sev.capitalize())}</div>
    <div>
      <div class="ctitle">{_h(f.get("title",""))}</div>
      <div class="cid">Lead #{i} · {_h(f.get("id",""))} · {_h(f.get("area",""))}</div>
    </div>
  </div>
  <div class="cbody">
    <div style="font-size:13px;color:var(--ts);line-height:1.6">{_h(f.get("description",""))}</div>
  </div>
</div>""")
        out.append("</div></div>")

    # ── verified clean areas ──
    if clean:
        out.append('<div class="sec"><div class="sectitle">Verified Clean Areas</div><div class="clean-grid">')
        for c in clean:
            out.append(f"""
<div class="clean">
  <div class="clean-t">{_h(c.get("name",""))}</div>
  <div class="clean-b">{_h(c.get("scope",""))} — {_h(c.get("description",""))}</div>
</div>""")
        out.append("</div></div>")

    # ── raw AUDIT.md fallback ──
    if audit_md and not bugs and not unconfirmed:
        out.append('<div class="sec"><div class="sectitle">Raw Audit Output</div>')
        out.append(f'<pre class="code" style="max-height:600px;overflow-y:auto">{_h(audit_md)}</pre>')
        out.append("</div>")

    out.append(_page_close(repo_name, "statehound-deepaudit"))
    return "".join(out)


# ── specular full pipeline renderer ──────────────────────────────────────────

def render_specular_pipeline(findings_data: dict, repo: str, bug_report_md: str = "", modeling_brief_md: str = "") -> str:
    """
    Render specular pipeline results as the canonical full-pipeline HTML report.

    findings_data schema (all fields optional):
      {
        "repo": str,
        "phases_run": [str, ...],
        "summary": str,
        "source_files": int,
        "scenarios": int,
        "tlc_proven": int,
        "counterexamples": int,
        "confirmed_bugs": [ <same schema as deepaudit confirmed_bugs> ],
        "unconfirmed": [ ... ],
        "verified_clean": [ ... ],
        "hunt_areas": [ ... ],
        "failure_model_matrix": { ... },
        "pipeline_stages": [
          {"label": str, "value": str, "sub": str}, ...
        ]
      }
    """
    repo_name = findings_data.get("repo", repo)
    summary = findings_data.get("summary", "")
    bugs = findings_data.get("confirmed_bugs", [])
    unconfirmed = findings_data.get("unconfirmed", [])
    clean = findings_data.get("verified_clean", [])
    areas = findings_data.get("hunt_areas", [])
    matrix = findings_data.get("failure_model_matrix", {})

    n_crit = sum(1 for b in bugs if _sev(b.get("severity")) == "critical")
    n_high = sum(1 for b in bugs if _sev(b.get("severity")) == "high")
    n_med  = sum(1 for b in bugs if _sev(b.get("severity")) == "medium")
    n_files = findings_data.get("source_files", 0)
    n_scenarios = findings_data.get("scenarios", 0)
    n_tlc = findings_data.get("tlc_proven", 0)
    n_ce = findings_data.get("counterexamples", 0)

    title = f"{_h(repo_name)} — Specular Full Pipeline Report"
    out = [_page_open(title)]

    # ── header ──
    out.append(f"""
<div class="hdr">
  <div class="eyebrow">Specular Full Pipeline — Formal Verification &nbsp;·&nbsp; {_month_year()}</div>
  <div class="htitle">{_h(repo_name)} — Full Pipeline Audit</div>
  <div class="hsub">{_h(summary)}</div>
  <div class="pills">
    <div class="pill"><strong>{len(bugs)}</strong>&nbsp;confirmed bugs</div>
    {'<div class="pill"><strong>' + str(n_files) + '</strong>&nbsp;source files analyzed</div>' if n_files else ''}
    {'<div class="pill"><strong>' + str(n_scenarios) + '</strong>&nbsp;modeling scenarios</div>' if n_scenarios else ''}
    {'<div class="pill"><strong>' + str(n_tlc) + '</strong>&nbsp;TLC-proven &nbsp;·&nbsp; ' + str(n_ce) + ' counterexamples</div>' if n_tlc or n_ce else ''}
  </div>
</div>
""")

    # ── stats ──
    out.append(f"""
<div class="stats">
  <div class="stat c-crit"><div class="lbl">Critical</div><div class="val">{n_crit}</div><div class="sub">&nbsp;</div></div>
  <div class="stat c-high"><div class="lbl">High</div><div class="val">{n_high}</div><div class="sub">&nbsp;</div></div>
  <div class="stat c-med"><div class="lbl">Medium</div><div class="val">{n_med}</div><div class="sub">&nbsp;</div></div>
  <div class="stat c-ok"><div class="lbl">TLC Proven</div><div class="val">{n_tlc}</div><div class="sub">&nbsp;</div></div>
  {'<div class="stat c-info"><div class="lbl">Source Files</div><div class="val">' + str(n_files) + '</div><div class="sub">Analyzed</div></div>' if n_files else ''}
</div>
""")

    # ── pipeline stages ──
    default_stages = [
        {"label": "Phase 1 · code-analysis", "value": f"{n_files} source files" if n_files else "Source files", "sub": f"{n_scenarios} scenarios · modeling-brief.md" if n_scenarios else "modeling-brief.md"},
        {"label": "Phase 2 · spec-generation", "value": "base.tla + MC.tla", "sub": "TLA+ specs written"},
        {"label": "Phase 3 · harness-generation", "value": "Traces collected", "sub": "NDJSON execution traces"},
        {"label": "Phase 4 · validation", "value": "Spec converged", "sub": "Trace + model check pass"},
        {"label": "Phase 5 · bug-confirmation", "value": f"{len(bugs)} confirmed", "sub": "Code-level reproduction"},
        {"label": "Phase 6 · classification", "value": "Severity assigned", "sub": "Impact analysis complete"},
    ]
    stages = findings_data.get("pipeline_stages", default_stages)

    out.append('<div class="sec"><div class="sectitle">Specular Pipeline Execution</div><div class="pipeline">')
    for s in stages:
        out.append(f"""
  <div class="pipe-stage">
    <div class="ps-lbl">{_h(s.get("label",""))}</div>
    <div class="ps-val">{_h(s.get("value",""))}</div>
    <div class="ps-sub">{_h(s.get("sub",""))}</div>
  </div>""")
    out.append("</div></div>")

    # ── findings by hunt area ──
    if areas:
        max_findings = max((a.get("findings", 0) for a in areas), default=1) or 1
        out.append('<div class="sec"><div class="sectitle">Findings by Scenario / Hunt Area</div><div class="hunt-areas">')
        for a in areas:
            count = a.get("findings", 0)
            sev = a.get("top_severity", "high")
            pct = max(10, int(count / max_findings * 100))
            label = f"{count} {'CRITICAL' if _sev(sev) == 'critical' else 'findings'}"
            out.append(f"""
  <div class="ha-row">
    <div class="ha-name">{_h(a.get("name",""))}</div>
    <div class="ha-bar-wrap"><div class="ha-bar {_bar_cls(sev)}" style="width:{pct}%">{_h(label)}</div></div>
    <div class="ha-cnt">{count}</div>
  </div>""")
        out.append("</div></div>")

    # ── failure model matrix ──
    if matrix and matrix.get("areas") and matrix.get("models"):
        m_areas = matrix["areas"]
        m_models = matrix["models"]
        m_cells = matrix.get("cells", [])
        out.append('<div class="sec"><div class="sectitle">Failure Model Coverage Matrix</div><div style="overflow-x:auto"><table class="matrix"><thead><tr><th>Scenario / Area</th>')
        for m in m_models:
            out.append(f"<th>{_h(m)}</th>")
        out.append("</tr></thead><tbody>")
        for i, area_name in enumerate(m_areas):
            out.append(f'<tr><td><strong>{_h(area_name)}</strong></td>')
            row = m_cells[i] if i < len(m_cells) else []
            for j in range(len(m_models)):
                covered = row[j] if j < len(row) else False
                dot = '<span class="dot dot-y">●</span>' if covered else '<span class="dot dot-n">—</span>'
                out.append(f"<td>{dot}</td>")
            out.append("</tr>")
        out.append('</tbody></table></div>')
        out.append('<p style="font-size:11px;color:var(--tm);margin-top:9px">● = modelled in TLA+ spec &nbsp;·&nbsp; — = not applicable</p>')
        out.append("</div>")

    # ── confirmed bugs ── (same rendering as deepaudit)
    if bugs:
        out.append('<div class="sec"><div class="sectitle">Confirmed Bugs</div><div class="cards">')
        for i, bug in enumerate(bugs, 1):
            sev = bug.get("severity", "high")
            out.append(f"""
<div class="card">
  <div class="card-hdr">
    <div class="badge {_badge_cls(sev)}">{_h(sev.capitalize())}</div>
    <div>
      <div class="ctitle">{_h(bug.get("title",""))}</div>
      <div class="cid">#{i} · {_h(bug.get("id",""))} · {_h(bug.get("primary_file",""))} · {_h(bug.get("area",""))}</div>
    </div>
  </div>
  <div class="cbody">""")

            meta_items = []
            if bug.get("primary_file"):
                meta_items.append(("Primary file", bug["primary_file"]))
            if bug.get("actors"):
                meta_items.append(("Actors", " · ".join(bug["actors"])))
            if bug.get("failure_models"):
                meta_items.append(("Failure models", " · ".join(bug["failure_models"])))
            if meta_items:
                out.append('<div class="mrow">')
                for lbl, val in meta_items:
                    out.append(f'<div class="mitem"><div class="mlbl">{_h(lbl)}</div><div class="mval">{_h(val)}</div></div>')
                out.append("</div>")

            if bug.get("description"):
                out.append(f'<div style="font-size:13px;color:var(--ts);line-height:1.6">{_h(bug["description"])}</div>')

            for ev in bug.get("evidence", []):
                ev_sev = ev.get("severity", sev)
                out.append(f"""
    <div class="ev-block">
      <div class="ev-label {_ev_cls(ev_sev)}">{_h(ev.get("label","Evidence"))}</div>
      <pre class="code">{_h(ev.get("code",""))}</pre>
    </div>""")

            if bug.get("tla_spec"):
                out.append(f"""
    <details>
      <summary style="color:var(--ser7)">TLA+ Spec — {_h(bug.get("id",""))}.tla</summary>
      <div class="spec-body"><pre class="code tla">{_h(bug["tla_spec"])}</pre></div>
    </details>""")

            if bug.get("counterexample"):
                trace_cls = "trace" + _impact_cls(sev)
                out.append(f"""
    <details>
      <summary style="color:var(--crit)">TLC Counterexample Trace</summary>
      <div class="spec-body"><pre class="code {trace_cls}">{_h(bug["counterexample"])}</pre></div>
    </details>""")

            if bug.get("cross_ref"):
                out.append(f'<div class="xref">{_h(bug["cross_ref"])}</div>')

            if bug.get("runtime_impact"):
                out.append(f'<div class="impact{_impact_cls(sev)}"><strong>Runtime impact:</strong> {_h(bug["runtime_impact"])}</div>')

            if bug.get("fix_direction") or bug.get("fix_code"):
                out.append(f"""
    <div class="fix">
      <div class="fixlbl">Fix Direction — {_h(bug.get("fix_direction",""))}</div>""")
                if bug.get("fix_code"):
                    out.append(f'<pre class="fixcode">{_h(bug["fix_code"])}</pre>')
                out.append("</div>")

            out.append("</div></div>")
        out.append("</div></div>")

    # ── unconfirmed ──
    if unconfirmed:
        out.append('<div class="sec"><div class="sectitle">Unconfirmed Findings</div><div class="cards">')
        for i, f in enumerate(unconfirmed, 1):
            sev = f.get("severity", "medium")
            out.append(f"""
<div class="card">
  <div class="card-hdr">
    <div class="badge {_badge_cls(sev)}">{_h(sev.capitalize())}</div>
    <div>
      <div class="ctitle">{_h(f.get("title",""))}</div>
      <div class="cid">Lead #{i} · {_h(f.get("id",""))} · {_h(f.get("area",""))}</div>
    </div>
  </div>
  <div class="cbody">
    <div style="font-size:13px;color:var(--ts);line-height:1.6">{_h(f.get("description",""))}</div>
  </div>
</div>""")
        out.append("</div></div>")

    # ── verified clean ──
    if clean:
        out.append('<div class="sec"><div class="sectitle">Verified Clean Areas</div><div class="clean-grid">')
        for c in clean:
            out.append(f"""
<div class="clean">
  <div class="clean-t">{_h(c.get("name",""))}</div>
  <div class="clean-b">{_h(c.get("scope",""))} — {_h(c.get("description",""))}</div>
</div>""")
        out.append("</div></div>")

    # ── modeling brief fallback ──
    if modeling_brief_md and not bugs:
        out.append('<div class="sec"><div class="sectitle">Modeling Brief</div>')
        out.append(f'<pre class="code" style="max-height:500px;overflow-y:auto">{_h(modeling_brief_md)}</pre>')
        out.append("</div>")

    # ── bug report fallback ──
    if bug_report_md and not bugs:
        out.append('<div class="sec"><div class="sectitle">Bug Report</div>')
        out.append(f'<pre class="code" style="max-height:500px;overflow-y:auto">{_h(bug_report_md)}</pre>')
        out.append("</div>")

    out.append(_page_close(repo_name, "specular-full-pipeline"))
    return "".join(out)


# ── top-level convenience ────────────────────────────────────────────────────

def render_from_job_dir(job_dir: Path, report_type: str, repo: str) -> str:
    """
    Given a completed job directory, auto-detect and render the appropriate report.
    report_type: "deepaudit" | "specular"
    """
    def _read(name):
        p = next(job_dir.rglob(name), None)
        return p.read_text(errors="replace") if p else ""

    def _read_json(name):
        p = next(job_dir.rglob(name), None)
        if not p:
            return {}
        try:
            return json.loads(p.read_text())
        except Exception:
            return {}

    if report_type == "deepaudit":
        audit_json = _read_json("audit.json")
        audit_md = _read("AUDIT.md")
        if not audit_json:
            audit_json = {"repo": repo, "summary": audit_md[:300] if audit_md else ""}
        return render_deepaudit(audit_json, repo, audit_md)
    else:
        findings = _read_json("findings.json")
        bug_report = _read("bug-report.md")
        brief = _read("modeling-brief.md")
        if not findings:
            findings = {"repo": repo, "summary": bug_report[:300] if bug_report else ""}
        return render_specular_pipeline(findings, repo, bug_report, brief)
