import asyncio
import json
import os
import socket
import subprocess
import uuid
from pathlib import Path
from typing import Optional

from mcp.server.fastmcp import FastMCP
from report_renderer import render_from_job_dir, render_deepaudit, render_specular_pipeline

mcp = FastMCP("specular-mcp", host="0.0.0.0", port=8000)

# Directory for job state; backed by an emptyDir volume in production.
JOBS_DIR = Path(os.environ.get("JOBS_DIR", "/tmp/specular-jobs"))
JOBS_DIR.mkdir(parents=True, exist_ok=True)

STATEHOUND_BIN = os.environ.get("STATEHOUND_BIN", "statehound")
EVERYSTATE_BIN = os.environ.get("EVERYSTATE_BIN", "everystate")
SPECULAR_PIPELINE = os.environ.get(
    "SPECULAR_PIPELINE",
    "/opt/specular/scripts/launch/launch_pipeline.sh",
)
SPECULAR_CODE_ANALYSIS = os.environ.get(
    "SPECULAR_CODE_ANALYSIS",
    "/opt/specular/scripts/launch/launch_code_analysis.sh",
)

# ── helpers ──────────────────────────────────────────────────────────────────

def _job_dir(job_id: str) -> Path:
    p = JOBS_DIR / job_id
    p.mkdir(parents=True, exist_ok=True)
    return p


def _write_status(job_id: str, status: str, detail: str = "") -> None:
    state = {"status": status, "detail": detail}
    (_job_dir(job_id) / "status.json").write_text(json.dumps(state))


def _read_status(job_id: str) -> dict:
    p = _job_dir(job_id) / "status.json"
    if not p.exists():
        return {"status": "not_found"}
    return json.loads(p.read_text())


def _tail(path: Path, max_bytes: int = 8192) -> str:
    if not path.exists():
        return ""
    data = path.read_bytes()
    return data[-max_bytes:].decode("utf-8", errors="replace")


async def _run_background(job_id: str, cmd: list[str], cwd: Optional[str] = None) -> None:
    log_path = _job_dir(job_id) / "output.log"
    _write_status(job_id, "running")
    try:
        with open(log_path, "wb") as log_f:
            proc = await asyncio.create_subprocess_exec(
                *cmd,
                stdout=log_f,
                stderr=asyncio.subprocess.STDOUT,
                cwd=cwd,
            )
        rc = await proc.wait()
        if rc == 0:
            _write_status(job_id, "done", f"exit_code={rc}")
        else:
            _write_status(job_id, "failed", f"exit_code={rc}")
    except Exception as exc:
        _write_status(job_id, "error", str(exc))


# ── server info ───────────────────────────────────────────────────────────────

@mcp.tool()
def server_info() -> dict:
    """Report where this MCP server is running and which tools are available."""
    return {
        "hostname": socket.gethostname(),
        "pod_namespace": os.environ.get("POD_NAMESPACE", "unknown"),
        "statehound_bin": STATEHOUND_BIN,
        "specular_pipeline": SPECULAR_PIPELINE,
        "jobs_dir": str(JOBS_DIR),
    }


# ── statehound: deepaudit ─────────────────────────────────────────────────────

@mcp.tool()
def statehound_audit_start(
    repo: str,
    depth: str = "medium",
    max_areas: int = 8,
    profile: str = "",
    dry_run: bool = False,
) -> dict:
    """
    Start a statehound deepaudit on a repository.

    Returns a job_id. Poll with statehound_job_status(job_id) and retrieve
    results with statehound_audit_result(job_id) when done.

    Args:
        repo: Absolute path to the repository to audit.
        depth: One of 'short' (up to 4 areas, ~15-35 min),
               'medium' (up to 8 areas, ~35-75 min),
               'full' (up to 20 areas, ~1-3 h).
        max_areas: Override the depth's default area cap.
        profile: Statehound profile name (blank = auto-select).
        dry_run: If True, estimate cost/time without running the audit.
    """
    if depth not in ("short", "medium", "full"):
        return {"error": "depth must be one of: short, medium, full"}

    job_id = str(uuid.uuid4())
    out_dir = str(_job_dir(job_id) / "audit-out")

    cmd = [
        STATEHOUND_BIN, "audit", repo,
        "--depth", depth,
        "--max-areas", str(max_areas),
        "--out", out_dir,
        "--yes",
    ]
    if profile:
        cmd += ["--profile", profile]
    if dry_run:
        cmd.append("--dry-run")

    asyncio.ensure_future(_run_background(job_id, cmd))
    return {"job_id": job_id, "status": "started", "dry_run": dry_run}


@mcp.tool()
def statehound_audit_estimate(repo: str, depth: str = "medium") -> dict:
    """
    Get a dry-run estimate (wall clock + cost) for a statehound deepaudit without running it.

    Args:
        repo: Absolute path to the repository.
        depth: One of 'short', 'medium', 'full'.
    """
    if depth not in ("short", "medium", "full"):
        return {"error": "depth must be one of: short, medium, full"}

    try:
        result = subprocess.run(
            [STATEHOUND_BIN, "audit", repo, "--depth", depth, "--dry-run"],
            capture_output=True, text=True, timeout=60,
        )
        return {
            "depth": depth,
            "stdout": result.stdout,
            "stderr": result.stderr,
            "exit_code": result.returncode,
        }
    except subprocess.TimeoutExpired:
        return {"error": "dry-run timed out after 60 s"}
    except FileNotFoundError:
        return {"error": f"statehound binary not found at: {STATEHOUND_BIN}"}


@mcp.tool()
def statehound_job_status(job_id: str) -> dict:
    """
    Check the status of a running or completed statehound / specular job.

    Returns status ('running', 'done', 'failed', 'error', 'not_found')
    and the last 4 KB of log output.
    """
    state = _read_status(job_id)
    log_tail = _tail(_job_dir(job_id) / "output.log")
    return {**state, "job_id": job_id, "log_tail": log_tail}


@mcp.tool()
def statehound_audit_result(job_id: str) -> dict:
    """
    Retrieve the AUDIT.md and audit.json produced by a completed statehound deepaudit job.

    Args:
        job_id: The job_id returned by statehound_audit_start.
    """
    state = _read_status(job_id)
    if state.get("status") not in ("done", "failed"):
        return {"job_id": job_id, "status": state.get("status"), "ready": False}

    audit_dir = _job_dir(job_id) / "audit-out"
    audit_md = audit_dir / "AUDIT.md"
    audit_json = audit_dir / "audit.json"

    result: dict = {"job_id": job_id, "status": state.get("status"), "ready": True}
    parsed_json: dict = {}
    raw_md = ""
    if audit_md.exists():
        raw_md = audit_md.read_text(errors="replace")
        result["audit_md"] = raw_md
    if audit_json.exists():
        try:
            parsed_json = json.loads(audit_json.read_text())
            result["audit_json"] = parsed_json
        except json.JSONDecodeError:
            result["audit_json_raw"] = audit_json.read_text(errors="replace")
    if not audit_md.exists() and not audit_json.exists():
        result["log"] = _tail(_job_dir(job_id) / "output.log", max_bytes=16384)

    # Render the canonical HTML report
    try:
        repo = parsed_json.get("repo", job_id)
        result["report_html"] = render_deepaudit(parsed_json, repo, raw_md)
    except Exception as exc:
        result["report_html_error"] = str(exc)

    return result


# ── statehound: single spec ───────────────────────────────────────────────────

@mcp.tool()
def statehound_check_spec(
    spec_path: str,
    config_path: str,
    workers: int = 4,
    deadlock: bool = False,
    hunt_only: bool = False,
    hunt_budget_seconds: int = 120,
) -> dict:
    """
    Run statehound (exhaustive + hunters) or everystate (hunt only) on a TLA+ spec.

    Runs synchronously; for specs that take more than a few minutes prefer
    statehound_check_spec_async.

    Args:
        spec_path: Absolute path to the .tla spec file.
        config_path: Absolute path to the .cfg config file.
        workers: Number of TLC worker threads (default 4).
        deadlock: If True, check for deadlock (note: TLC's -deadlock flag
                  means do NOT check for deadlock — this tool inverts the
                  convention so True = check for deadlock).
        hunt_only: Use everystate (hunt only) instead of full statehound check.
        hunt_budget_seconds: Budget for everystate hunt (default 120 s).
    """
    try:
        if hunt_only:
            cmd = [
                EVERYSTATE_BIN,
                "-config", config_path,
                spec_path,
                "-hunt", f"budget={hunt_budget_seconds}",
            ]
        else:
            cmd = [
                STATEHOUND_BIN,
                "-config", config_path,
                spec_path,
                "-workers", str(workers),
            ]
            if not deadlock:
                cmd.append("-deadlock")

        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=300,
            cwd=str(Path(spec_path).parent),
        )
        return {
            "exit_code": result.returncode,
            "stdout": result.stdout[-8192:],
            "stderr": result.stderr[-4096:],
            "passed": result.returncode == 0,
        }
    except subprocess.TimeoutExpired:
        return {"error": "check timed out after 300 s — use statehound_check_spec_async"}
    except FileNotFoundError as e:
        return {"error": str(e)}


@mcp.tool()
def statehound_check_spec_async(
    spec_path: str,
    config_path: str,
    workers: int = 4,
) -> dict:
    """
    Start an async statehound check on a TLA+ spec. Returns a job_id.
    Poll with statehound_job_status(job_id).

    Args:
        spec_path: Absolute path to the .tla spec file.
        config_path: Absolute path to the .cfg config file.
        workers: Number of TLC worker threads.
    """
    job_id = str(uuid.uuid4())
    cmd = [
        STATEHOUND_BIN,
        "-config", config_path,
        spec_path,
        "-workers", str(workers),
        "-deadlock",
    ]
    asyncio.ensure_future(_run_background(job_id, cmd, cwd=str(Path(spec_path).parent)))
    return {"job_id": job_id, "status": "started"}


# ── specular full pipeline ────────────────────────────────────────────────────

@mcp.tool()
def specular_pipeline_start(
    repo: str,
    guidance: str = "",
    out_dir: str = "",
    phases: str = "all",
) -> dict:
    """
    Start the full Specular pipeline on a repository:
    Code Analysis → Spec Generation → Harness Generation → Validation + Bug Hunting → Bug Confirmation → Bug Classification.

    Returns a job_id. Poll with statehound_job_status(job_id) and retrieve
    results with specular_pipeline_result(job_id) when done.

    Args:
        repo: Absolute path to the target repository.
        guidance: Optional path to a modeling guidance file (--guidance=).
        out_dir: Output directory (default: auto-created under JOBS_DIR).
        phases: Comma-separated list of phases to run, or 'all'.
                Valid phases: code-analysis, spec-generation, harness-generation,
                validation, bug-confirmation, bug-classification.
    """
    job_id = str(uuid.uuid4())
    effective_out = out_dir or str(_job_dir(job_id) / "pipeline-out")

    cmd = [
        "bash", SPECULAR_PIPELINE,
        "--repo", repo,
        "--out", effective_out,
    ]
    if guidance:
        cmd += [f"--guidance={guidance}"]
    if phases != "all":
        cmd += ["--phases", phases]

    asyncio.ensure_future(_run_background(job_id, cmd))
    return {
        "job_id": job_id,
        "status": "started",
        "out_dir": effective_out,
        "phases": phases,
    }


@mcp.tool()
def specular_code_analysis_start(
    repo: str,
    guidance: str = "",
    out_dir: str = "",
) -> dict:
    """
    Start only the code-analysis phase of Specular on a repository.
    Produces modeling-brief.md and analysis-report.md.

    Returns a job_id. Poll with statehound_job_status(job_id) and retrieve
    results with specular_phase_result(job_id, 'code-analysis') when done.

    Args:
        repo: Absolute path to the target repository.
        guidance: Optional path to a modeling guidance file.
        out_dir: Output directory (default: auto-created under JOBS_DIR).
    """
    job_id = str(uuid.uuid4())
    effective_out = out_dir or str(_job_dir(job_id) / "code-analysis-out")

    cmd = ["bash", SPECULAR_CODE_ANALYSIS, "--repo", repo, "--out", effective_out]
    if guidance:
        cmd += [f"--guidance={guidance}"]

    asyncio.ensure_future(_run_background(job_id, cmd))
    return {"job_id": job_id, "status": "started", "out_dir": effective_out}


@mcp.tool()
def specular_pipeline_result(job_id: str) -> dict:
    """
    Retrieve the results of a completed Specular pipeline or code-analysis job.

    Returns the content of key output files:
    modeling-brief.md, analysis-report.md, bug-report.md, findings.json,
    and the last 8 KB of the run log.

    Args:
        job_id: The job_id returned by specular_pipeline_start or specular_code_analysis_start.
    """
    state = _read_status(job_id)
    if state.get("status") not in ("done", "failed"):
        return {"job_id": job_id, "status": state.get("status"), "ready": False}

    job_root = _job_dir(job_id)
    out_candidates = list(job_root.glob("*/")) + [job_root]

    def _find(name: str) -> Optional[Path]:
        for base in out_candidates:
            p = base / name
            if p.exists():
                return p
            for found in base.rglob(name):
                return found
        return None

    result: dict = {"job_id": job_id, "status": state.get("status"), "ready": True}
    parsed_findings: dict = {}
    raw_bug_report = ""
    raw_brief = ""

    for fname in ("modeling-brief.md", "analysis-report.md", "bug-report.md", "AUDIT.md"):
        p = _find(fname)
        if p:
            text = p.read_text(errors="replace")
            result[fname.replace(".", "_").replace("-", "_")] = text
            if fname == "bug-report.md":
                raw_bug_report = text
            elif fname == "modeling-brief.md":
                raw_brief = text

    findings = _find("findings.json")
    if findings:
        try:
            parsed_findings = json.loads(findings.read_text())
            result["findings_json"] = parsed_findings
        except json.JSONDecodeError:
            result["findings_json_raw"] = findings.read_text(errors="replace")

    result["log_tail"] = _tail(job_root / "output.log", max_bytes=8192)

    # Render the canonical HTML report
    try:
        repo = parsed_findings.get("repo", job_id)
        result["report_html"] = render_specular_pipeline(
            parsed_findings, repo, raw_bug_report, raw_brief
        )
    except Exception as exc:
        result["report_html_error"] = str(exc)

    return result


@mcp.tool()
def list_jobs() -> dict:
    """List all jobs (statehound and specular) with their current status."""
    jobs = []
    for d in sorted(JOBS_DIR.iterdir()):
        if d.is_dir():
            state = _read_status(d.name)
            jobs.append({"job_id": d.name, **state})
    return {"jobs": jobs, "total": len(jobs)}


@mcp.tool()
def render_deepaudit_report(job_id: str) -> dict:
    """
    Render (or re-render) the HTML report for a completed statehound deepaudit job
    using the canonical report design system (matching esb-*-statehound-deepaudit-*.html).

    Returns {"report_html": "<full HTML string>"}.

    Args:
        job_id: The job_id returned by statehound_audit_start.
    """
    state = _read_status(job_id)
    if state.get("status") not in ("done", "failed"):
        return {"job_id": job_id, "status": state.get("status"), "ready": False,
                "error": "Job not yet complete"}
    try:
        html = render_from_job_dir(_job_dir(job_id), "deepaudit", job_id)
        return {"job_id": job_id, "report_html": html}
    except Exception as exc:
        return {"job_id": job_id, "error": str(exc)}


@mcp.tool()
def render_specular_report(job_id: str) -> dict:
    """
    Render (or re-render) the HTML report for a completed Specular pipeline job
    using the canonical report design system (matching esb-*-specular-full-pipeline-*.html).

    Returns {"report_html": "<full HTML string>"}.

    Args:
        job_id: The job_id returned by specular_pipeline_start or specular_code_analysis_start.
    """
    state = _read_status(job_id)
    if state.get("status") not in ("done", "failed"):
        return {"job_id": job_id, "status": state.get("status"), "ready": False,
                "error": "Job not yet complete"}
    try:
        html = render_from_job_dir(_job_dir(job_id), "specular", job_id)
        return {"job_id": job_id, "report_html": html}
    except Exception as exc:
        return {"job_id": job_id, "error": str(exc)}


@mcp.tool()
def render_report_from_data(
    report_type: str,
    repo: str,
    data_json: str,
    bug_report_md: str = "",
    audit_md: str = "",
    modeling_brief_md: str = "",
) -> dict:
    """
    Render an HTML report directly from structured data (no job required).
    Use this when you already have the parsed results and want to produce the
    canonical HTML report on the fly.

    Args:
        report_type: "deepaudit" or "specular"
        repo: Repository name shown in the report header.
        data_json: JSON string — audit.json (for deepaudit) or findings.json (for specular).
        bug_report_md: Raw bug-report.md content (specular, optional).
        audit_md: Raw AUDIT.md content (deepaudit, optional).
        modeling_brief_md: Raw modeling-brief.md content (specular, optional).
    """
    if report_type not in ("deepaudit", "specular"):
        return {"error": "report_type must be 'deepaudit' or 'specular'"}
    try:
        data = json.loads(data_json) if data_json.strip() else {}
    except json.JSONDecodeError as exc:
        return {"error": f"data_json is not valid JSON: {exc}"}

    try:
        if report_type == "deepaudit":
            html = render_deepaudit(data, repo, audit_md)
        else:
            html = render_specular_pipeline(data, repo, bug_report_md, modeling_brief_md)
        return {"report_html": html}
    except Exception as exc:
        return {"error": str(exc)}


if __name__ == "__main__":
    mcp.run(transport="streamable-http")
