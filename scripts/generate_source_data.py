#!/usr/bin/env python3
"""
generate_source_data.py
=======================
Deterministic generator for the annual AU/NZ government public service
project-status source dataset.

The dataset represents public service projects delivered by the Australian
Commonwealth, every Australian State/Territory, and New Zealand local &
central government agencies across sectors such as health, education,
transport, community services and public safety.

Output
------
data/projects_<fiscal_year>.csv
    One row per project with the fields consumed by ``sync_to_readme.py``.

Usage
-----
    python scripts/generate_source_data.py [--year 2025-26] [--rows 2600] [--seed 2026]
"""

from __future__ import annotations

import argparse
import csv
import random
from pathlib import Path

# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

REGIONS = [
    ("CTH", "Australian Government (Commonwealth)"),
    ("ACT", "Australian Capital Territory"),
    ("NSW", "New South Wales"),
    ("NT", "Northern Territory"),
    ("QLD", "Queensland"),
    ("SA", "South Australia"),
    ("TAS", "Tasmania"),
    ("VIC", "Victoria"),
    ("WA", "Western Australia"),
    ("NZ", "New Zealand"),
]

# Weighted distribution of projects across regions (roughly proportional to
# population / scale of public service delivery).
REGION_WEIGHTS = {
    "CTH": 15,
    "ACT": 4,
    "NSW": 15,
    "NT": 3,
    "QLD": 13,
    "SA": 7,
    "TAS": 4,
    "VIC": 13,
    "WA": 9,
    "NZ": 17,
}

SECTORS = [
    "Health", "Education", "Transport", "Community Services",
    "Public Safety", "Housing & Urban Development", "Digital & Technology",
    "Environment & Climate", "Infrastructure & Construction",
    "Justice & Corrections", "Energy & Utilities", "Agriculture & Fisheries",
    "Arts & Culture", "Economic Development",
]
SECTOR_WEIGHTS = {
    "Health": 16, "Education": 14, "Transport": 13, "Community Services": 10,
    "Public Safety": 9, "Housing & Urban Development": 8,
    "Digital & Technology": 8, "Environment & Climate": 6,
    "Infrastructure & Construction": 6, "Justice & Corrections": 4,
    "Energy & Utilities": 3, "Agriculture & Fisheries": 2,
    "Arts & Culture": 1, "Economic Development": 1,
}

PRIORITIES = ["P1", "P2", "P3", "P4"]
PRIORITY_WEIGHTS = [12, 28, 40, 20]

STATUSES = [
    "Completed", "On Track", "In Progress", "At Risk",
    "Delayed", "On Hold", "Not Started", "Cancelled",
]
# Status flow weights - mostly active/healthy, some exceptions
STATUS_WEIGHTS = {
    "Completed": 18, "On Track": 30, "In Progress": 22, "At Risk": 10,
    "Delayed": 7, "On Hold": 5, "Not Started": 6, "Cancelled": 2,
}

RISK_LEVELS = ["Low", "Medium", "High", "Critical"]
RISK_WEIGHTS = [45, 33, 16, 6]

BUDGET_RANGES = [
    "<$1M", "$1M-$5M", "$5M-$20M", "$20M-$50M", "$50M-$100M",
    "$100M-$500M", ">$500M",
]
BUDGET_WEIGHTS = [12, 22, 26, 18, 12, 8, 2]

QUARTERS = ["Q1", "Q2", "Q3", "Q4"]

# Milestone templates keyed by sector.
MILESTONE_TEMPLATES = {
    "Health": ["Clinical service commencement", "Hospital wing handover", "Digital health record go-live",
               "Community health centre opening", "Ambulance station operational"],
    "Education": ["New school opening", "Classroom block handover", "Curriculum rollout complete",
                  "Campus upgrade completed", "Vocational training centre launch"],
    "Transport": ["Road corridor opening", "Level crossing removal", "Bridge construction complete",
                  "Public transport timetable change", "Rail line electrification complete"],
    "Community Services": ["Community hub opening", "Service rollout complete", "Aged care facility handover",
                           "Social housing units occupied", "Disability services expansion complete"],
    "Public Safety": ["Emergency response centre live", "Police station opening", "Fire station operational",
                      "Surveillance network go-live", "Coastal rescue capability ready"],
    "Housing & Urban Development": ["Affordable housing handover", "Urban renewal precinct launch",
                                    "Homelessness program expansion", "Public housing retrofit complete"],
    "Digital & Technology": ["System go-live", "Platform migration complete", "Data centre upgrade",
                             "Cyber security uplift complete", "Digital service launch"],
    "Environment & Climate": ["Solar farm commissioning", "National park restoration complete",
                              "Flood mitigation works complete", "Emissions reduction target met"],
    "Infrastructure & Construction": ["Major construction milestone", "Stage 2 handover", "Tunnel breakthrough",
                                      "Terminal expansion complete", "Utilities upgrade complete"],
    "Justice & Corrections": ["Court precinct upgrade", "Corrections facility handover", "Justice ICT rollout",
                              "Youth justice program launch"],
    "Energy & Utilities": ["Grid connection complete", "Renewable energy tender awarded", "Water treatment upgrade",
                           "Network resilience works complete"],
    "Agriculture & Fisheries": ["Irrigation scheme upgrade", "Biosecurity program rollout", "Fisheries management plan live"],
    "Arts & Culture": ["Gallery refurbishment complete", "Cultural centre opening", "Festival program delivered"],
    "Economic Development": ["Business hub opening", "Regional development program launch", "Tourism strategy rollout"],
}

# Owner / responsible agency templates keyed by region.
OWNERS = {
    "CTH": ["Department of Health and Aged Care", "Department of Education", "Department of Infrastructure, Transport, Regional Development, Communications and the Arts",
            "Department of Social Services", "Department of Home Affairs", "Department of Climate Change, Energy, the Environment and Water",
            "National Indigenous Australians Agency", "Department of Agriculture, Fisheries and Forestry", "Services Australia", "Australian Taxation Office"],
    "ACT": ["ACT Health", "Education Directorate (ACT)", "Transport Canberra", "ACT Community Services Directorate",
            "ACT Policing", "Major Projects Canberra", "ACT Environment, Planning and Sustainable Development Directorate"],
    "NSW": ["NSW Health", "NSW Department of Education", "Transport for NSW", "NSW Department of Communities and Justice",
            "NSW Police Force", "NSW Department of Planning, Housing and Infrastructure", "Infrastructure NSW", "NSW Ambulance"],
    "NT": ["NT Department of Health", "NT Department of Education", "NT Department of Infrastructure, Planning and Logistics",
           "NT Police, Fire and Emergency Services", "NT Department of Territory Families, Housing and Communities"],
    "QLD": ["Queensland Health", "Department of Education (QLD)", "Department of Transport and Main Roads (QLD)",
            "Queensland Police Service", "Department of Housing (QLD)", "Queensland Building Authority", "Department of State Development (QLD)"],
    "SA": ["SA Health", "Department for Education (SA)", "Department for Infrastructure and Transport (SA)",
           "SA Police", "Department of Human Services (SA)", "Renewal SA"],
    "TAS": ["Tasmanian Department of Health", "Department of Education (TAS)", "Department of State Growth (TAS)",
            "Tasmania Police", "Department of Communities (TAS)"],
    "VIC": ["Department of Health (VIC)", "Department of Education (VIC)", "Department of Transport and Planning (VIC)",
            "Victoria Police", "Department of Families, Fairness and Housing (VIC)", "Major Road Projects Victoria", "Development Victoria"],
    "WA": ["WA Department of Health", "Department of Education (WA)", "Main Roads WA", "WA Police Force",
           "Department of Communities (WA)", "Metronet", "Department of Transport (WA)"],
    "NZ": ["Ministry of Health (NZ)", "Ministry of Education (NZ)", "Waka Kotahi NZ Transport Agency",
           "Department of Corrections (NZ)", "Ministry of Social Development (NZ)", "New Zealand Police",
           "Kāinga Ora – Homes and Communities", "Ministry of Business, Innovation and Employment (NZ)",
           "Auckland Council", "Wellington City Council", "Christchurch City Council", "Te Whatu Ora – Health NZ"],
}

# Action verbs for building project names.
NAME_ACTIONS = {
    "Health": ["Hospital Redevelopment", "Community Health Service Expansion", "Digital Health Records Program",
               "Ambulatory Care Centre", "Mental Health Facility Upgrade", "Aged Care Facility Renewal",
               "Regional Health Clinic Network", "Maternity Unit Upgrade"],
    "Education": ["New Secondary School", "Primary School Modernisation", "Early Learning Centre Program",
                  "Vocational Training Campus", "School Digital Connectivity", "TAFE Skills Centre",
                  "Specialist Learning Hub", "University Research Facility Upgrade"],
    "Transport": ["Road Upgrade", "Level Crossing Removal", "Bus Network Renewal", "Regional Airport Upgrade",
                  "Rail Corridor Improvement", "Cycleway Network Expansion", "Freight Hub Development",
                  "Bridge Replacement Program"],
    "Community Services": ["Community Hub Development", "Social Housing Program", "Aged Care Services Expansion",
                           "Disability Support Services", "Homelessness Support Initiative", "Youth Services Hub",
                           "Multicultural Services Program", "Family Support Centre"],
    "Public Safety": ["Emergency Services Station", "Police Precinct Upgrade", "Fire Station Replacement",
                      "Emergency Comms Network", "Community Safety Camera Program", "Search & Rescue Capability"],
    "Housing & Urban Development": ["Affordable Housing Development", "Urban Renewal Precinct", "Public Housing Retrofit",
                                    "Homelessness Accommodation Program", "City Revitalisation Project"],
    "Digital & Technology": ["Digital Services Platform", "Agency Data Modernisation", "Cyber Security Uplift",
                             "Cloud Migration Program", "Service Delivery App", "Case Management System Upgrade"],
    "Environment & Climate": ["Solar & Storage Project", "National Park Restoration", "Flood Mitigation Program",
                              "Coastal Erosion Response", "Emissions Reduction Program", "Bushfire Recovery Works"],
    "Infrastructure & Construction": ["Major Infrastructure Project", "Stadium Redevelopment", "Conference Centre Upgrade",
                                      "Port Expansion", "Public Works Program", "Heritage Building Restoration"],
    "Justice & Corrections": ["Court Facility Upgrade", "Corrections Facility Expansion", "Justice Digital Services",
                              "Rehabilitation Program", "Legal Aid Modernisation"],
    "Energy & Utilities": ["Grid Resilience Project", "Renewable Energy Procurement", "Water Treatment Plant Upgrade",
                           "Sewerage Network Renewal", "Smart Meter Rollout"],
    "Agriculture & Fisheries": ["Irrigation Modernisation", "Biosecurity Surveillance Program", "Fisheries Management Plan",
                                "Regional Agriculture Hub", "Export Facilitation Program"],
    "Arts & Culture": ["Gallery Refurbishment", "Cultural Centre Development", "Public Art Program",
                       "Heritage Museum Upgrade", "Performing Arts Venue"],
    "Economic Development": ["Regional Business Hub", "Innovation District Development", "Tourism Infrastructure Program",
                             "Industry Diversification Program", "Export Growth Initiative"],
}

# NZ and AU name prefix handling: NZ agencies use NZ English / Te Reo flavour.
NZ_NAME_PREFIX = ["Te", "Aotearoa", "Regional", "National", "Metro"]


def weighted_choice(rng: random.Random, items, weights):
    return rng.choices(items, weights=weights, k=1)[0]


def make_project_name(rng: random.Random, sector: str, region: str, idx: int) -> str:
    action = rng.choice(NAME_ACTIONS[sector])
    if region == "NZ" and rng.random() < 0.25:
        prefix = rng.choice(NZ_NAME_PREFIX)
        return f"{prefix} {action} {idx % 900 + 100}"
    return f"{action} {idx % 900 + 100}"


def make_milestone(rng: random.Random, sector: str, year: str) -> str:
    template = rng.choice(MILESTONE_TEMPLATES[sector])
    quarter = rng.choice(QUARTERS)
    # Milestones may fall in the current or next fiscal year
    base_year = int(year.split("-")[0])
    offset = rng.choices([0, 1], weights=[70, 30], k=1)[0]
    y = base_year + offset
    return f"{template} - {quarter} {y}"


def generate_row(rng: random.Random, region_code: str, sector: str, idx: int, year: str, project_id_prefix: str) -> dict:
    status = weighted_choice(rng, STATUSES, [STATUS_WEIGHTS[s] for s in STATUSES])
    risk = weighted_choice(rng, RISK_LEVELS, RISK_WEIGHTS)
    priority = weighted_choice(rng, PRIORITIES, PRIORITY_WEIGHTS)

    # Realistic coupling: at-risk/delayed projects are more likely high risk;
    # completed projects are low risk.
    if status in ("Completed", "Cancelled"):
        risk = rng.choices(RISK_LEVELS, weights=[75, 22, 3, 0], k=1)[0]
    elif status in ("At Risk", "Delayed"):
        risk = rng.choices(RISK_LEVELS, weights=[5, 25, 48, 22], k=1)[0]

    if status == "Completed":
        progress = rng.randint(100, 100)
    elif status == "Cancelled":
        progress = rng.randint(0, 40)
    elif status == "Not Started":
        progress = 0
    elif status == "On Hold":
        progress = rng.randint(5, 60)
    elif status == "Delayed":
        progress = rng.randint(10, 80)
    elif status == "At Risk":
        progress = rng.randint(15, 85)
    elif status == "In Progress":
        progress = rng.randint(5, 95)
    else:  # On Track
        progress = rng.randint(20, 95)

    budget = weighted_choice(rng, BUDGET_RANGES, BUDGET_WEIGHTS)
    owner = rng.choice(OWNERS[region_code])

    project_id = f"{project_id_prefix}-{idx:05d}"
    project_name = make_project_name(rng, sector, region_code, idx)
    milestone = make_milestone(rng, sector, year)

    # Some rows intentionally left missing so the sync script's cleaning rules
    # are exercised (mirrors real-world messy source data).
    if rng.random() < 0.02:
        owner = ""
    if rng.random() < 0.02:
        budget = ""
    if rng.random() < 0.02:
        milestone = ""

    return {
        "project_id": project_id,
        "project_name": project_name,
        "region": region_code,
        "sector": sector,
        "priority": priority,
        "status": status,
        "owner": owner,
        "budget_range": budget,
        "key_milestone": milestone,
        "risk_level": risk,
        "progress_pct": progress,
        "fiscal_year": year,
        "last_updated": f"{int(year.split('-')[0]) + 1}-06-30",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate AU/NZ annual project-status source data.")
    parser.add_argument("--year", default="2025-26", help="Fiscal year, e.g. 2025-26")
    parser.add_argument("--rows", type=int, default=2600, help="Number of project rows to generate")
    parser.add_argument("--seed", type=int, default=2026, help="Random seed for deterministic output")
    parser.add_argument("--out", default=None, help="Output CSV path (default: data/projects_<year>.csv)")
    args = parser.parse_args()

    rng = random.Random(args.seed)
    project_id_prefix = args.year.replace("-", "")

    # Build weighted region list
    region_pool = []
    for code, _ in REGIONS:
        region_pool += [code] * REGION_WEIGHTS[code]
    sector_pool = []
    for s in SECTORS:
        sector_pool += [s] * SECTOR_WEIGHTS[s]

    rows = []
    for i in range(args.rows):
        region_code = rng.choice(region_pool)
        sector = rng.choice(sector_pool)
        rows.append(generate_row(rng, region_code, sector, i + 1, args.year, project_id_prefix))

    # Sort by region then priority for readability.
    priority_order = {"P1": 0, "P2": 1, "P3": 2, "P4": 3}
    rows.sort(key=lambda r: (r["region"], priority_order.get(r["priority"], 9), r["project_id"]))

    out_path = Path(args.out) if args.out else Path("data") / f"projects_{args.year}.csv"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    fieldnames = [
        "project_id", "project_name", "region", "sector", "priority", "status",
        "owner", "budget_range", "key_milestone", "risk_level", "progress_pct",
        "fiscal_year", "last_updated",
    ]
    with open(out_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    print(f"Wrote {len(rows)} rows to {out_path}")


if __name__ == "__main__":
    main()
