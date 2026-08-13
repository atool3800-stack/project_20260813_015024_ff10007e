#!/usr/bin/env python3
"""
sync_to_readme.py
=================
Automated pipeline that reads the annual AU/NZ government public service
project-status source data and regenerates ``README.md`` in this repository.

The README is a *status overview* for programme managers and executives:

* summary metrics & statistics tables
* progress indicators
* exception / at-risk project lists
* region-wise & priority-wise breakdowns (in collapsible sections to keep
  the top-level document compact for large datasets)

This script is invoked by the ``.github/workflows/sync-readme.yml`` workflow
on a yearly schedule and on demand. It is idempotent: running it produces a
stable README that only changes when the underlying data changes.

Usage
-----
    python scripts/sync_to_readme.py [--data data/projects_2025-26.csv] [--out README.md]
"""

from __future__ import annotations

import argparse
import csv
from collections import Counter, defaultdict
from pathlib import Path

# ---------------------------------------------------------------------------
# Presentation helpers
# ---------------------------------------------------------------------------

REGION_LABELS = {
    "CTH": "Australian Government (Commonwealth)",
    "ACT": "Australian Capital Territory",
    "NSW": "New South Wales",
    "NT": "Northern Territory",
    "QLD": "Queensland",
    "SA": "South Australia",
    "TAS": "Tasmania",
    "VIC": "Victoria",
    "WA": "Western Australia",
    "NZ": "New Zealand",
}

STATUS_ICONS = {
    "Completed": "✅", "On Track": "🟢", "In Progress": "🔵", "At Risk": "🟠",
    "Delayed": "🔴", "On Hold": "⏸️", "Not Started": "⚪", "Cancelled": "❌",
}
RISK_ICONS = {"Low": "🟢", "Medium": "🟡", "High": "🟠", "Critical": "🔴"}
PRIORITY_LABELS = {"P1": "P1 · Critical", "P2": "P2 · High", "P3": "P3 · Medium", "P4": "P4 · Standard"}

# Orderings for stable output
STATUS_ORDER = ["Not Started", "In Progress", "On Track", "At Risk", "Delayed", "On Hold", "Completed", "Cancelled"]
RISK_ORDER = ["Critical", "High", "Medium", "Low"]
PRIORITY_ORDER = ["P1", "P2", "P3", "P4"]
REGION_ORDER = ["CTH", "ACT", "NSW", "NT", "QLD", "SA", "TAS", "VIC", "WA", "NZ"]

BUDGET_MID = {
    "<$1M": 0.5, "$1M-$5M": 3, "$5M-$20M": 12.5, "$20M-$50M": 35,
    "$50M-$100M": 75, "$100M-$500M": 300, ">$500M": 750,
}


def _clean(value: str, default: str = "—") -> str:
    value = (value or "").strip()
    return value if value else default


def _md_escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ")


def _status_cell(status: str) -> str:
    return f"{STATUS_ICONS.get(status, '')} {status}".strip()


def _risk_cell(risk: str) -> str:
    return f"{RISK_ICONS.get(risk, '')} {risk}".strip()


def _details_open(title: str, open_: bool = False) -> str:
    return f"<details{' open' if open_ else ''}>\n<summary>{title}</summary>\n\n"


def _details_close() -> str:
    return "\n</details>\n"


# ---------------------------------------------------------------------------
# Loading & cleaning
# ---------------------------------------------------------------------------

def load_projects(csv_path: Path) -> list[dict]:
    """Load and clean the source dataset."""
    projects = []
    with open(csv_path, newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            row = {k.strip(): (v or "").strip() for k, v in row.items()}
            region = _clean(row.get("region"), "UNK")
            projects.append({
                "project_id": _clean(row.get("project_id"), "N/A"),
                "project_name": _clean(row.get("project_name"), "Untitled project"),
                "region": region,
                "sector": _clean(row.get("sector"), "Uncategorised"),
                "priority": _clean(row.get("priority"), "P4"),
                "status": _clean(row.get("status"), "Not Started"),
                "owner": _clean(row.get("owner"), "Unassigned"),
                "budget_range": _clean(row.get("budget_range"), "Unknown"),
                "key_milestone": _clean(row.get("key_milestone"), "Not scheduled"),
                "risk_level": _clean(row.get("risk_level"), "Low"),
                "progress_pct": _clean(row.get("progress_pct"), "0"),
                "fiscal_year": _clean(row.get("fiscal_year"), "Unknown"),
                "last_updated": _clean(row.get("last_updated"), "Unknown"),
            })
    return projects


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

def build_stats(projects: list[dict]) -> dict:
    stats = {
        "total": len(projects),
        "by_status": Counter(p["status"] for p in projects),
        "by_risk": Counter(p["risk_level"] for p in projects),
        "by_priority": Counter(p["priority"] for p in projects),
        "by_region": Counter(p["region"] for p in projects),
        "by_sector": Counter(p["sector"] for p in projects),
        "on_track": sum(1 for p in projects if p["status"] in ("On Track", "Completed", "In Progress")),
        "at_risk": sum(1 for p in projects if p["risk_level"] in ("High", "Critical")),
        "critical": sum(1 for p in projects if p["risk_level"] == "Critical"),
        "completed": sum(1 for p in projects if p["status"] == "Completed"),
        "total_budget_est_m": sum(BUDGET_MID.get(p["budget_range"], 0) for p in projects),
    }
    progresses = [p["progress_pct"] for p in projects if str(p["progress_pct"]).replace(".", "", 1).isdigit()]
    stats["avg_progress"] = round(sum(float(x) for x in progresses) / len(progresses), 1) if progresses else 0.0
    return stats


def _agg_table(counter: Counter, label: str, total: int, order=None) -> str:
    """Render a count table from a Counter keyed by category."""
    keys = order if order else sorted(counter, key=lambda k: -counter[k])
    lines = [f"| {label} | Projects | Share |", "|---|---|---|"]
    for k in keys:
        if k in counter:
            lines.append(f"| {k} | {counter[k]:,} | {counter[k] / total * 100:.1f}% |")
    return "\n".join(lines) + "\n"


def _progress_bar(pct: float, width: int = 12) -> str:
    try:
        pct = float(pct)
    except (TypeError, ValueError):
        pct = 0.0
    filled = max(0, min(width, int(round(pct / 100 * width))))
    return f"{'█' * filled}{'░' * (width - filled)} {pct:.0f}%"


# ---------------------------------------------------------------------------
# README sections
# ---------------------------------------------------------------------------

def render_summary(stats: dict, fiscal_year: str, generated_at: str) -> str:
    total = stats["total"]
    s = []
    s.append("## 📊 Executive summary\n")
    s.append(f"_Annual overview for fiscal year **{fiscal_year}** — data as of {generated_at}._\n")
    s.append("")
    s.append("| Metric | Value |")
    s.append("|---|---|")
    s.append(f"| Total projects tracked | **{total:,}** |")
    s.append(f"| Projects completed | **{stats['completed']:,}** ({stats['completed']/total*100:.1f}%) |")
    s.append(f"| On track / progressing | **{stats['on_track']:,}** ({stats['on_track']/total*100:.1f}%) |")
    s.append(f"| At-risk projects (High/Critical) | **{stats['at_risk']:,}** ({stats['at_risk']/total*100:.1f}%) |")
    s.append(f"| Critical risk projects | **{stats['critical']:,}** |")
    s.append(f"| Average delivery progress | **{stats['avg_progress']:.1f}%** |")
    s.append(f"| Estimated total budget (mid-point) | **A${stats['total_budget_est_m']:,.0f}M** |")
    s.append("")
    return "\n".join(s)


def render_status_table(stats: dict, total: int) -> str:
    s = ["## 🚦 Status distribution\n"]
    s.append(_agg_table(stats["by_status"], "Status", total, STATUS_ORDER))
    return "\n".join(s)


def render_risk_table(stats: dict, total: int) -> str:
    s = ["## ⚠️ Annual risk level\n"]
    s.append(_agg_table(stats["by_risk"], "Risk level", total, RISK_ORDER))
    return "\n".join(s)


def render_priority_table(stats: dict, total: int) -> str:
    s = ["## 🎯 Priority\n"]
    s.append(_agg_table(stats["by_priority"], "Priority", total, PRIORITY_ORDER))
    return "\n".join(s)


def render_region_table(stats: dict, projects: list[dict]) -> str:
    s = ["## 🌏 Overview by region\n"]
    s.append("| Region | Projects | At risk | Completed | Avg progress |")
    s.append("|---|---|---|---|---|")
    for region in REGION_ORDER:
        label = REGION_LABELS.get(region, region)
        region_projects = [p for p in projects if p["region"] == region]
        if not region_projects:
            continue
        n = len(region_projects)
        at_risk = sum(1 for p in region_projects if p["risk_level"] in ("High", "Critical"))
        completed = sum(1 for p in region_projects if p["status"] == "Completed")
        avg = sum(float(p["progress_pct"] or 0) for p in region_projects) / n
        link = f"[{label}](#{region.lower()}-projects)"
        s.append(f"| {link} | {n} | {at_risk} | {completed} | {avg:.1f}% |")
    s.append("")
    return "\n".join(s)


def render_sector_table(stats: dict, total: int) -> str:
    s = ["## 🏥 Sector coverage\n"]
    s.append(_agg_table(stats["by_sector"], "Sector", total))
    return "\n".join(s)


def _project_table(rows: list[dict], show_id: bool = False) -> str:
    header = "| Project | Status | Priority | Owner | Budget | Key milestone | Risk | Progress |"
    sep = "|---|---|---|---|---|---|---|---|"
    if show_id:
        header = "| ID | Project | Status | Priority | Owner | Budget | Key milestone | Risk | Progress |"
        sep = "|---|---|---|---|---|---|---|---|---|"
    lines = [header, sep]
    for p in rows:
        pid = _md_escape(p["project_id"]) + " | " if show_id else ""
        lines.append(
            f"| {pid}{_md_escape(p['project_name'])} | {_status_cell(p['status'])} | "
            f"{p['priority']} | {_md_escape(p['owner'])} | {p['budget_range']} | "
            f"{_md_escape(p['key_milestone'])} | {_risk_cell(p['risk_level'])} | "
            f"{_progress_bar(float(p['progress_pct'] or 0))} |"
        )
    return "\n".join(lines) + "\n"


def render_exceptions(projects: list[dict], limit: int = 50) -> str:
    risky = [p for p in projects if p["risk_level"] in ("Critical", "High")]
    risky.sort(key=lambda p: (RISK_ORDER.index(p["risk_level"]), PRIORITY_ORDER.index(p["priority"]), -float(p["progress_pct"] or 0)))
    s = ["## 🚨 Exception / at-risk projects\n"]
    s.append(f"Projects rated **High** or **Critical** risk (showing top {min(limit, len(risky))} of {len(risky)}). "
             f"Full list: `data/projects_2025-26.csv`.\n")
    s.append(_details_open("Show at-risk projects"))
    s.append(_project_table(risky[:limit], show_id=True))
    s.append(_details_close())
    return "\n".join(s)


def render_completed(projects: list[dict]) -> str:
    completed = [p for p in projects if p["status"] == "Completed"]
    completed.sort(key=lambda p: p["project_id"])
    s = ["## 🏁 Completed this year\n"]
    if not completed:
        s.append("No projects completed this year.\n")
        return "\n".join(s)
    s.append(f"{len(completed):,} projects reached completion.\n")
    s.append(_details_open("Show completed projects"))
    s.append(_project_table(completed, show_id=True))
    s.append(_details_close())
    return "\n".join(s)


def render_region_details(projects: list[dict]) -> str:
    s = ["## 🗂️ Project details by region\n"]
    s.append("Sections are collapsed by default to keep this README compact for large datasets.\n")
    for region in REGION_ORDER:
        rows = [p for p in projects if p["region"] == region]
        if not rows:
            continue
        label = REGION_LABELS.get(region, region)
        rows.sort(key=lambda p: (PRIORITY_ORDER.index(p["priority"]), RISK_ORDER.index(p["risk_level"]), p["project_id"]))
        s.append(_details_open(f"📌 {label} — {len(rows):,} projects"))
        s.append(_project_table(rows, show_id=True))
        s.append(_details_close())
    return "\n".join(s)



def render_how_to_update() -> str:
    s = ["## 📝 How project managers update this overview\n"]
    s.append("1. **Open a new issue** using the "
             "**[Annual Project Update](./.github/ISSUE_TEMPLATE/annual_project_update.md)** template — "
             "one issue per project, including status, owner, budget, milestone and annual risk level.")
    s.append("2. The source dataset is stored in `data/projects_2025-26.csv`. "
             "Submit a pull request updating the relevant row(s), or ask the programme office to apply the change.")
    s.append("3. The **sync-readme** workflow re-runs automatically:")
    s.append("   - **Yearly** on 1 January (`schedule`),")
    s.append("   - **On demand** via `workflow_dispatch`,")
    s.append("   - **On change** whenever `data/` or `scripts/` files are pushed.")
    s.append("4. `scripts/sync_to_readme.py` regenerates this README from the source data and commits the result.")
    s.append("5. The **CI check** (`ci.yml`) fails if the committed README is out of sync with the source data.\n")
    return "\n".join(s)


def render_tags() -> str:
    return (
        "## 🏷️ Search tags\n\n"
        "`australia` `new-zealand` `public-sector` `government` `project-status` `annual-report` "
        "`health` `education` `transport` `community-services` `public-safety` `nsw` `vic` `qld` "
        "`wa` `sa` `tas` `act` `nt` `risk-management` `programme-management`\n\n"
    )


def render_footer(owner: str, repo: str) -> str:
    repo_url = f"https://github.com/{owner}/{repo}"
    return (
        "---\n\n"
        "> ⚙️ This README is **auto-generated** by [`scripts/sync_to_readme.py`](scripts/sync_to_readme.py) "
        "from the source data in `data/`. Do not edit manually — changes will be overwritten by the "
        f"**sync-readme** GitHub Actions workflow in [`{owner}/{repo}`]({repo_url}).\n"
    )


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    parser = argparse.ArgumentParser(description="Regenerate README.md from the annual project-status dataset.")
    parser.add_argument("--data", default="data/projects_2025-26.csv", help="Path to the source CSV dataset.")
    parser.add_argument("--out", default="README.md", help="Output README path.")
    parser.add_argument("--fiscal-year", default="2025-26", help="Fiscal year label.")
    parser.add_argument("--repo", default="project_20260813_015024_ff10007e", help="GitHub repository name (for badges/links).")
    parser.add_argument("--owner", default="atool3800-stack", help="GitHub owner (for badges/links).")
    args = parser.parse_args()

    data_path = Path(args.data)
    projects = load_projects(data_path)
    stats = build_stats(projects)

    # Deterministic "as of" date derived from the source data so regeneration is
    # idempotent (required for the CI drift check).
    last_updated_dates = sorted({p["last_updated"] for p in projects if p["last_updated"] not in ("Unknown", "—")})
    generated_at = last_updated_dates[-1] if last_updated_dates else f"{args.fiscal_year} end"
    total = stats["total"]

    badge = (
        f"![projects](https://img.shields.io/badge/projects-{total:,}-blue) "
        f"![status](https://img.shields.io/badge/status-synced-brightgreen) "
        f"![year](https://img.shields.io/badge/fiscal%20year-{args.fiscal_year}-orange)\n"
    )

    sections = []
    sections.append("# 🌏 AU/NZ Annual Public Service Project Status Overview\n")
    sections.append(badge)
    sections.append(
        f"This repository aggregates and tracks **{total:,} public service projects** across the "
        f"**Australian Government (Commonwealth)**, every **Australian state & territory**, and "
        f"**New Zealand** — spanning health, education, transport, community services, public safety "
        f"and more.\n"
    )
    sections.append("<!-- AUTO-GENERATED by scripts/sync_to_readme.py - DO NOT EDIT MANUALLY -->\n")
    sections.append("## 🧭 Contents\n")
    sections.append(
        "- [Executive summary](#-executive-summary)\n"
        "- [Status distribution](#-status-distribution)\n"
        "- [Annual risk level](#-annual-risk-level)\n"
        "- [Priority](#-priority)\n"
        "- [Overview by region](#-overview-by-region)\n"
        "- [Sector coverage](#-sector-coverage)\n"
        "- [Exception / at-risk projects](#-exception--at-risk-projects)\n"
        "- [Completed this year](#-completed-this-year)\n"
        "- [Project details by region](#-project-details-by-region)\n"
        "- [How project managers update this overview](#-how-project-managers-update-this-overview)\n"
        "- [Search tags](#-search-tags)\n"
    )
    sections.append(render_summary(stats, args.fiscal_year, generated_at))
    sections.append(render_status_table(stats, total))
    sections.append(render_risk_table(stats, total))
    sections.append(render_priority_table(stats, total))
    sections.append(render_region_table(stats, projects))
    sections.append(render_sector_table(stats, total))
    sections.append(render_exceptions(projects))
    sections.append(render_completed(projects))
    sections.append(render_region_details(projects))
    sections.append(render_how_to_update())
    sections.append(render_tags())
    sections.append(render_footer(args.owner, args.repo))

    readme = "\n\n".join(sections) + "\n"

    out_path = Path(args.out)
    out_path.write_text(readme, encoding="utf-8")

    print(f"Regenerated {out_path} with {total:,} projects "
          f"({stats['completed']:,} completed, {stats['at_risk']:,} at-risk).")


if __name__ == "__main__":
    main()
