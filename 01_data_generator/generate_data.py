"""
Synthetic Manufacturing Dataset Generator
Project: Industrial Process Data & Operational Dashboards
Case Study: Electro-Mechanical Panel Assembly Line (3 Months, 2 Shifts/Day)

Scenario embedded in data:
- Period: Jan 2 – Mar 31, 2026 (63 working days, Mon–Fri, excluding Jan 1)
  * Baseline (Jan–Feb, 41 days): ST-02 (Busbar & Power Wiring) suffers from
    Kitting Delay (DT-01) and Wiring Rework (DT-02), especially on Shift 2,
    pushing Actual Cycle Time above Takt Time (1,800 sec) and lowering OEE.
  * Post-PDCA (Mar, 22 days): Pre-kitting material & standardized wiring
    checklist reduce DT-01/DT-02 significantly, bringing ST-02 back below
    Takt Time and lifting overall line OEE above the 85% target.
"""

from collections import defaultdict
import csv
from datetime import date, timedelta
from pathlib import Path
import random


RANDOM_SEED = 42
START_DATE = date(2026, 1, 1)
END_DATE = date(2026, 3, 31)
HOLIDAYS = {date(2026, 1, 1)}  # New Year's Day
SHIFT_GROSS_PLANNED_MIN = 450.0
PM_DURATION_MIN = 30.0  # Scheduled PM every Friday Shift 2 (DT-09)

STATIONS = {
    "ST-01": {"name": "Enclosure & Mechanical Prep",  "ideal_ct": 1500, "takt": 1800},
    "ST-02": {"name": "Busbar & Power Wiring",        "ideal_ct": 1680, "takt": 1800},
    "ST-03": {"name": "Component & Control Assembly", "ideal_ct": 1620, "takt": 1800},
    "ST-04": {"name": "Functional & Quality Testing", "ideal_ct": 1440, "takt": 1800},
}

SHIFTS = ["SH-1", "SH-2"]

EQUIPMENT_REASONS = {"DT-03", "DT-04", "DT-07"}

# Format per rule: (reason_id, probability, min_duration_min, max_duration_min)
DOWNTIME_RULES = {
    "Baseline": {
        "ST-01": {
            "SH-1": [("DT-01", 0.14, 12, 22), ("DT-05", 0.12, 12, 22), ("DT-03", 0.10, 10, 20), ("DT-08", 0.25, 10, 16)],
            "SH-2": [("DT-01", 0.20, 14, 24), ("DT-05", 0.16, 12, 24), ("DT-03", 0.12, 12, 22), ("DT-08", 0.28, 10, 18)],
        },
        "ST-02": {
            # Bottleneck station in Baseline (worse on Shift 2)
            "SH-1": [("DT-01", 0.80, 28, 56), ("DT-02", 0.60, 22, 42), ("DT-04", 0.22, 18, 36), ("DT-03", 0.16, 12, 24), ("DT-08", 0.25, 10, 18)],
            "SH-2": [("DT-01", 0.92, 38, 72), ("DT-02", 0.74, 26, 52), ("DT-04", 0.24, 20, 38), ("DT-03", 0.18, 14, 26), ("DT-08", 0.28, 10, 18)],
        },
        "ST-03": {
            "SH-1": [("DT-01", 0.30, 16, 30), ("DT-05", 0.20, 14, 26), ("DT-03", 0.12, 12, 22), ("DT-08", 0.24, 10, 18)],
            "SH-2": [("DT-01", 0.38, 18, 34), ("DT-05", 0.24, 15, 28), ("DT-03", 0.15, 12, 24), ("DT-08", 0.26, 10, 18)],
        },
        "ST-04": {
            # Downstream testing catches ST-02 wiring issues (DT-06)
            "SH-1": [("DT-06", 0.42, 16, 32), ("DT-07", 0.14, 15, 30), ("DT-08", 0.20, 8, 15)],
            "SH-2": [("DT-06", 0.52, 20, 38), ("DT-07", 0.18, 16, 32), ("DT-08", 0.22, 8, 15)],
        },
    },
    "Post-PDCA": {
        "ST-01": {
            "SH-1": [("DT-01", 0.06, 10, 16), ("DT-05", 0.06, 10, 16), ("DT-03", 0.07, 10, 16), ("DT-08", 0.22, 8, 14)],
            "SH-2": [("DT-01", 0.08, 10, 18), ("DT-05", 0.08, 10, 18), ("DT-03", 0.08, 10, 18), ("DT-08", 0.24, 8, 15)],
        },
        "ST-02": {
            # Post-PDCA: Pre-kitting & Wiring Checklist cut DT-01 & DT-02 sharply
            "SH-1": [("DT-01", 0.24, 12, 24), ("DT-02", 0.18, 12, 22), ("DT-04", 0.10, 12, 22), ("DT-03", 0.08, 10, 18), ("DT-08", 0.22, 8, 15)],
            "SH-2": [("DT-01", 0.28, 14, 26), ("DT-02", 0.22, 12, 24), ("DT-04", 0.11, 12, 24), ("DT-03", 0.09, 10, 18), ("DT-08", 0.24, 8, 16)],
        },
        "ST-03": {
            "SH-1": [("DT-01", 0.10, 10, 18), ("DT-05", 0.08, 10, 18), ("DT-03", 0.08, 10, 18), ("DT-08", 0.20, 8, 15)],
            "SH-2": [("DT-01", 0.12, 10, 20), ("DT-05", 0.10, 10, 18), ("DT-03", 0.09, 10, 18), ("DT-08", 0.22, 8, 15)],
        },
        "ST-04": {
            "SH-1": [("DT-06", 0.14, 12, 20), ("DT-07", 0.08, 12, 20), ("DT-08", 0.18, 8, 14)],
            "SH-2": [("DT-06", 0.16, 12, 22), ("DT-07", 0.09, 12, 22), ("DT-08", 0.20, 8, 14)],
        },
    },
}

# Target actual cycle time ranges (seconds/unit) during running time
CYCLE_TIME_RANGES = {
    "Baseline": {
        "ST-01": {"SH-1": (1560, 1650), "SH-2": (1580, 1680)},
        "ST-02": {"SH-1": (1900, 2060), "SH-2": (1980, 2160)},  # > 1,800s Takt Time!
        "ST-03": {"SH-1": (1690, 1770), "SH-2": (1710, 1790)},
        "ST-04": {"SH-1": (1520, 1620), "SH-2": (1550, 1660)},
    },
    "Post-PDCA": {
        "ST-01": {"SH-1": (1540, 1610), "SH-2": (1550, 1630)},
        "ST-02": {"SH-1": (1695, 1755), "SH-2": (1705, 1770)},  # < 1,800s Takt Time!
        "ST-03": {"SH-1": (1660, 1735), "SH-2": (1675, 1750)},
        "ST-04": {"SH-1": (1490, 1570), "SH-2": (1505, 1590)},
    },
}

DEFECT_RATES = {
    "Baseline": {
        "ST-01": {"SH-1": 0.015, "SH-2": 0.020},
        "ST-02": {"SH-1": 0.065, "SH-2": 0.085},
        "ST-03": {"SH-1": 0.025, "SH-2": 0.032},
        "ST-04": {"SH-1": 0.035, "SH-2": 0.045},
    },
    "Post-PDCA": {
        "ST-01": {"SH-1": 0.010, "SH-2": 0.014},
        "ST-02": {"SH-1": 0.018, "SH-2": 0.024},
        "ST-03": {"SH-1": 0.014, "SH-2": 0.018},
        "ST-04": {"SH-1": 0.014, "SH-2": 0.018},
    },
}


def get_working_days(start: date, end: date) -> list[date]:
    days = []
    cur = start
    while cur <= end:
        if cur.weekday() < 5 and cur not in HOLIDAYS:
            days.append(cur)
        cur += timedelta(days=1)
    return days


def generate_dataset():
    rng = random.Random(RANDOM_SEED)
    working_days = get_working_days(START_DATE, END_DATE)

    production_logs = []
    downtime_events = []

    for prod_date in working_days:
        phase = "Baseline" if prod_date.month in (1, 2) else "Post-PDCA"

        for shift_id in SHIFTS:
            for station_id, st_meta in STATIONS.items():
                planned_time_min = SHIFT_GROSS_PLANNED_MIN

                # Scheduled Preventive Maintenance (DT-09) every Friday Shift 2
                if prod_date.weekday() == 4 and shift_id == "SH-2":
                    downtime_events.append({
                        "prod_date": prod_date.isoformat(),
                        "shift_id": shift_id,
                        "station_id": station_id,
                        "reason_id": "DT-09",
                        "downtime_min": PM_DURATION_MIN,
                        "is_unplanned": False,
                    })
                    planned_time_min = round(SHIFT_GROSS_PLANNED_MIN - PM_DURATION_MIN, 2)

                # Unplanned downtime events
                max_unplanned = round(planned_time_min - 180.0, 2)
                total_unplanned_dt = 0.0
                had_wiring_rework = False

                for reason_id, prob, d_min, d_max in DOWNTIME_RULES[phase][station_id][shift_id]:
                    if rng.random() < prob:
                        dur = round(rng.uniform(d_min, d_max), 2)
                        remaining_cap = round(max_unplanned - total_unplanned_dt, 2)
                        if remaining_cap >= 5.0:
                            dur = min(dur, remaining_cap)
                            downtime_events.append({
                                "prod_date": prod_date.isoformat(),
                                "shift_id": shift_id,
                                "station_id": station_id,
                                "reason_id": reason_id,
                                "downtime_min": dur,
                                "is_unplanned": True,
                            })
                            total_unplanned_dt = round(total_unplanned_dt + dur, 2)
                            if reason_id == "DT-02":
                                had_wiring_rework = True

                actual_run_time_min = round(planned_time_min - total_unplanned_dt, 2)

                # Production units (guaranteed Performance <= 100%)
                ideal_ct = st_meta["ideal_ct"]
                ct_lo, ct_hi = CYCLE_TIME_RANGES[phase][station_id][shift_id]
                target_ct = rng.uniform(ct_lo, ct_hi)
                max_possible_units = int((actual_run_time_min * 60.0) // ideal_ct)
                raw_units = round((actual_run_time_min * 60.0) / target_ct)
                total_units = min(max_possible_units, max(1, raw_units))

                # Quality (Bernoulli per unit)
                defect_prob = DEFECT_RATES[phase][station_id][shift_id]
                if had_wiring_rework and phase == "Baseline":
                    defect_prob = min(0.18, defect_prob + 0.025)

                defect_units = sum(1 for _ in range(total_units) if rng.random() < defect_prob)
                good_units = total_units - defect_units

                production_logs.append({
                    "prod_date": prod_date.isoformat(),
                    "shift_id": shift_id,
                    "station_id": station_id,
                    "period_phase": phase,
                    "planned_time_min": planned_time_min,
                    "actual_run_time_min": actual_run_time_min,
                    "total_units": total_units,
                    "good_units": good_units,
                    "defect_units": defect_units,
                })

    return production_logs, downtime_events


def write_csv(filepath: Path, rows: list[dict], fieldnames: list[str]) -> None:
    filepath.parent.mkdir(parents=True, exist_ok=True)
    with filepath.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def write_seed_sql(filepath: Path, prod_logs: list[dict], dt_events: list[dict]) -> None:
    filepath.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "-- ============================================================================",
        "-- 02_seed_data.sql",
        "-- Auto-generated by 01_data_generator/generate_data.py (seed=42)",
        "-- ============================================================================",
        "",
        "BEGIN;",
        "",
        "TRUNCATE TABLE fact_downtime_events, fact_production_logs RESTART IDENTITY;",
        "",
    ]

    # Batch inserts for fact_production_logs
    batch_size = 150
    for i in range(0, len(prod_logs), batch_size):
        chunk = prod_logs[i : i + batch_size]
        lines.append(
            "INSERT INTO fact_production_logs "
            "(prod_date, shift_id, station_id, period_phase, planned_time_min, "
            "actual_run_time_min, total_units, good_units, defect_units) VALUES"
        )
        vals = []
        for r in chunk:
            vals.append(
                f"('{r['prod_date']}', '{r['shift_id']}', '{r['station_id']}', "
                f"'{r['period_phase']}', {r['planned_time_min']:.2f}, "
                f"{r['actual_run_time_min']:.2f}, {r['total_units']}, "
                f"{r['good_units']}, {r['defect_units']})"
            )
        lines.append(",\n".join(vals) + ";\n")

    # Batch inserts for fact_downtime_events
    for i in range(0, len(dt_events), batch_size):
        chunk = dt_events[i : i + batch_size]
        lines.append(
            "INSERT INTO fact_downtime_events "
            "(prod_date, shift_id, station_id, reason_id, downtime_min, is_unplanned) VALUES"
        )
        vals = []
        for e in chunk:
            unplanned_sql = "TRUE" if e["is_unplanned"] else "FALSE"
            vals.append(
                f"('{e['prod_date']}', '{e['shift_id']}', '{e['station_id']}', "
                f"'{e['reason_id']}', {e['downtime_min']:.2f}, {unplanned_sql})"
            )
        lines.append(",\n".join(vals) + ";\n")

    lines.append("COMMIT;")
    filepath.write_text("\n".join(lines), encoding="utf-8")


def print_summary(prod_logs: list[dict], dt_events: list[dict]) -> None:
    print("=" * 78)
    print("DATASET GENERATION COMPLETE")
    print("=" * 78)
    print(f"fact_production_logs : {len(prod_logs):,} rows")
    print(f"fact_downtime_events : {len(dt_events):,} rows")

    for phase in ("Baseline", "Post-PDCA"):
        print(f"\n--- {phase.upper()} SUMMARY (OEE & TAKT TIME = 1,800 sec) ---")
        print(f"{'Station':<8} {'Avail%':>8} {'Perf%':>8} {'Qual%':>8} {'OEE%':>8} {'Act CT(s)':>11} {'Status':<12}")
        phase_logs = [r for r in prod_logs if r["period_phase"] == phase]

        tot_plan = tot_run = tot_ideal_sec = tot_units = tot_good = 0.0
        for st in STATIONS:
            st_logs = [r for r in phase_logs if r["station_id"] == st]
            plan = sum(r["planned_time_min"] for r in st_logs)
            run = sum(r["actual_run_time_min"] for r in st_logs)
            units = sum(r["total_units"] for r in st_logs)
            good = sum(r["good_units"] for r in st_logs)
            ideal_sec = units * STATIONS[st]["ideal_ct"]

            avail = run / plan
            perf = ideal_sec / (run * 60.0)
            qual = good / units
            oee = avail * perf * qual
            act_ct = (run * 60.0) / units
            status = "BOTTLENECK" if act_ct > STATIONS[st]["takt"] else "OK"

            print(
                f"{st:<8} {avail*100:>7.1f}% {perf*100:>7.1f}% {qual*100:>7.1f}% "
                f"{oee*100:>7.1f}% {act_ct:>10.1f}s {status:<12}"
            )
            tot_plan += plan
            tot_run += run
            tot_ideal_sec += ideal_sec
            tot_units += units
            tot_good += good

        l_avail = tot_run / tot_plan
        l_perf = tot_ideal_sec / (tot_run * 60.0)
        l_qual = tot_good / tot_units
        l_oee = l_avail * l_perf * l_qual
        print("-" * 78)
        print(
            f"{'LINE AVG':<8} {l_avail*100:>7.1f}% {l_perf*100:>7.1f}% "
            f"{l_qual*100:>7.1f}% {l_oee*100:>7.1f}%"
        )

    # Pareto check in Baseline
    print("\n--- TOP UNPLANNED DOWNTIME PARETO (BASELINE: JAN–FEB) ---")
    dt_by_reason = defaultdict(float)
    for e in dt_events:
        if e["is_unplanned"] and e["prod_date"] < "2026-03-01":
            dt_by_reason[e["reason_id"]] += e["downtime_min"]

    total_dt = sum(dt_by_reason.values())
    cum = 0.0
    for reason_id, mins in sorted(dt_by_reason.items(), key=lambda x: x[1], reverse=True):
        pct = (mins / total_dt) * 100.0
        cum += pct
        print(f"  {reason_id}: {mins:>8.1f} min  ({pct:>5.1f}% | Cum: {cum:>5.1f}%)")

    # Equipment MTBF & MTTR check
    print("\n--- EQUIPMENT RELIABILITY (MTBF & MTTR: DT-03, DT-04, DT-07) ---")
    for phase in ("Baseline", "Post-PDCA"):
        phase_run_hr = sum(
            r["actual_run_time_min"] for r in prod_logs if r["period_phase"] == phase
        ) / 60.0
        eq_events = [
            e for e in dt_events
            if e["is_unplanned"]
            and e["reason_id"] in EQUIPMENT_REASONS
            and ((phase == "Baseline" and e["prod_date"] < "2026-03-01")
                 or (phase == "Post-PDCA" and e["prod_date"] >= "2026-03-01"))
        ]
        n_fail = len(eq_events)
        eq_dt_min = sum(e["downtime_min"] for e in eq_events)
        mtbf_hr = phase_run_hr / n_fail if n_fail else 0.0
        mttr_min = eq_dt_min / n_fail if n_fail else 0.0
        print(f"  {phase:<10}: Failures={n_fail:>3} | MTBF={mtbf_hr:>5.1f} hrs | MTTR={mttr_min:>4.1f} min")


def main() -> None:
    repo_root = Path(__file__).resolve().parent.parent
    prod_logs, dt_events = generate_dataset()

    write_csv(
        repo_root / "01_data_generator" / "output_csv" / "fact_production_logs.csv",
        prod_logs,
        [
            "prod_date", "shift_id", "station_id", "period_phase",
            "planned_time_min", "actual_run_time_min",
            "total_units", "good_units", "defect_units",
        ],
    )
    write_csv(
        repo_root / "01_data_generator" / "output_csv" / "fact_downtime_events.csv",
        dt_events,
        ["prod_date", "shift_id", "station_id", "reason_id", "downtime_min", "is_unplanned"],
    )
    write_seed_sql(
        repo_root / "02_database_sql" / "02_seed_data.sql",
        prod_logs,
        dt_events,
    )

    print_summary(prod_logs, dt_events)
    print("\nFiles saved:")
    print("  - 01_data_generator/output_csv/fact_production_logs.csv")
    print("  - 01_data_generator/output_csv/fact_downtime_events.csv")
    print("  - 02_database_sql/02_seed_data.sql")


if __name__ == "__main__":
    main()