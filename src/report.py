"""
Weekly Network Performance Report Generator
=========================================
Generates a weekly Markdown report and a PDF report (with charts) from the
KPI dataset and detected alarms, reusing functions from src/analysis.py and
src/alerts.py.
"""

import argparse
from datetime import date, timedelta
from pathlib import Path
import textwrap

import matplotlib
matplotlib.use("Agg")  # Use non-interactive backend for headless PDF generation
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import pandas as pd

# Support running both as `python src/report.py` and `from src.report import ...`
try:
    from src.alerts import build_alarm_table, find_outage_windows
    from src.analysis import (
        KPI_COLUMNS,
        WORST_KPI_RULES,
        compute_daily_site_kpis,
        find_congestion_hours,
        load_kpi_data,
        rank_worst_sites,
    )
except ImportError:
    from alerts import build_alarm_table, find_outage_windows
    from analysis import (
        KPI_COLUMNS,
        WORST_KPI_RULES,
        compute_daily_site_kpis,
        find_congestion_hours,
        load_kpi_data,
        rank_worst_sites,
    )

PROJECT_ROOT = Path(__file__).resolve().parent.parent
REPORTS_DIR = PROJECT_ROOT / "reports"

KPI_DISPLAY_NAMES = {
    "call_drop_rate_pct": "Call Drop Rate (%)",
    "latency_ms": "Latency (ms)",
    "throughput_mbps": "Throughput (Mbps)",
    "packet_loss_pct": "Packet Loss (%)",
    "rsrp_dbm": "RSRP (dBm)",
    "prb_utilization_pct": "PRB Utilization (%)",
}


def df_to_markdown(df: pd.DataFrame) -> str:
    """Convert a DataFrame to a GitHub-flavored Markdown table without extra deps."""
    if df.empty:
        return "_No records._"
    headers = [str(c) for c in df.columns]
    header_row = "| " + " | ".join(headers) + " |"
    separator = "| " + " | ".join(["---"] * len(headers)) + " |"
    body_rows = [
        "| " + " | ".join(str(val) for val in row) + " |"
        for row in df.itertuples(index=False, name=None)
    ]
    return "\n".join([header_row, separator, *body_rows])


def resolve_week_window(
    df: pd.DataFrame, week_start: str | date | None = None
) -> tuple[date, date, date, date]:
    """
    Determine the 7-day target week and the preceding 7-day comparison week.
    If `week_start` is omitted, defaults to the last full 7 days in the dataset.
    """
    min_date = df["timestamp"].dt.date.min()
    max_date = df["timestamp"].dt.date.max()

    if week_start is None:
        end_date = max_date
        start_date = end_date - timedelta(days=6)
    else:
        start_date = (
            pd.to_datetime(week_start).date()
            if isinstance(week_start, str)
            else week_start
        )
        end_date = start_date + timedelta(days=6)

    if start_date < min_date or end_date > max_date:
        raise ValueError(
            f"Requested week {start_date} to {end_date} falls outside dataset "
            f"range ({min_date} to {max_date})."
        )

    prev_end = start_date - timedelta(days=1)
    prev_start = prev_end - timedelta(days=6)
    return start_date, end_date, prev_start, prev_end


def build_kpi_comparison_table(
    week_df: pd.DataFrame, prev_df: pd.DataFrame
) -> pd.DataFrame:
    """
    Compare weekly network-wide KPI averages against the previous week.
    Shows percentage change for standard KPIs and dB difference for RSRP.
    """
    rows = []
    for kpi in KPI_COLUMNS:
        this_val = float(week_df[kpi].mean())
        prev_val = float(prev_df[kpi].mean()) if not prev_df.empty else float("nan")

        if pd.notna(prev_val):
            if kpi == "rsrp_dbm":
                diff_db = this_val - prev_val
                change_str = f"{diff_db:+.2f} dB"
            elif prev_val != 0:
                pct_change = ((this_val - prev_val) / abs(prev_val)) * 100.0
                change_str = f"{pct_change:+.1f}%"
            else:
                change_str = "N/A"
        else:
            change_str = "N/A"

        rows.append(
            {
                "KPI": KPI_DISPLAY_NAMES[kpi],
                "Previous Week": round(prev_val, 2) if pd.notna(prev_val) else None,
                "This Week": round(this_val, 2),
                "Change": change_str,
            }
        )
    return pd.DataFrame(rows)


def _describe_typical_time(hours: list[int]) -> str:
    """Summarize the typical hour-of-day pattern for a site's critical windows."""
    unique_hours = sorted(set(hours))
    if len(unique_hours) >= 18:
        return "continuous (all hours)"
    min_h, max_h = min(unique_hours), max(unique_hours)
    if max_h - min_h <= 5 and len(unique_hours) <= 6:
        return f"around {min_h:02d}:00-{max_h:02d}:59"
    top_hour = int(pd.Series(hours).mode().iloc[0])
    return f"varied hours (most often ~{top_hour:02d}:00)"


def classify_critical_windows(
    period_df: pd.DataFrame,
    period_alarms: pd.DataFrame,
) -> list[dict]:
    """
    Find 3+ hour consecutive Critical threshold windows and distinguish true
    service outages (near-zero throughput or >=50% drop rate) from recurring
    critical windows, grouped per site.
    """
    threshold_alarms = period_alarms[period_alarms["alert_type"] == "threshold"]
    windows = find_outage_windows(threshold_alarms, min_consecutive_hours=3)
    if windows.empty:
        return []

    classified_rows = []
    for _, win in windows.iterrows():
        mask = (
            (period_df["site_id"] == win["site_id"])
            & (period_df["timestamp"] >= win["start_time"])
            & (period_df["timestamp"] <= win["end_time"])
        )
        win_kpis = period_df.loc[mask]
        is_complete_loss = (
            not win_kpis.empty
            and (
                (win_kpis["throughput_mbps"] <= 1.0).mean() >= 0.8
                or (win_kpis["call_drop_rate_pct"] >= 50.0).mean() >= 0.8
            )
        )
        classified_rows.append(
            {
                "site_id": win["site_id"],
                "region": win["region"],
                "window_type": "outage" if is_complete_loss else "recurring critical window",
                "duration_hours": int(win["duration_hours"]),
                "start_time": win["start_time"],
                "end_time": win["end_time"],
                "hours": win_kpis["timestamp"].dt.hour.tolist(),
            }
        )

    grouped: dict[tuple[str, str, str], dict] = {}
    for item in classified_rows:
        key = (item["site_id"], item["region"], item["window_type"])
        if key not in grouped:
            grouped[key] = {
                "site_id": item["site_id"],
                "region": item["region"],
                "window_type": item["window_type"],
                "window_count": 0,
                "total_hours": 0,
                "hours": [],
                "start_time": item["start_time"],
                "end_time": item["end_time"],
            }
        entry = grouped[key]
        entry["window_count"] += 1
        entry["total_hours"] += item["duration_hours"]
        entry["hours"].extend(item["hours"])
        entry["start_time"] = min(entry["start_time"], item["start_time"])
        entry["end_time"] = max(entry["end_time"], item["end_time"])

    summaries = []
    for entry in grouped.values():
        entry["typical_time"] = _describe_typical_time(entry["hours"])
        del entry["hours"]
        summaries.append(entry)

    return sorted(summaries, key=lambda r: (-r["total_hours"], r["site_id"]))


def find_worsening_sites(
    mtd_df: pd.DataFrame,
    week_df: pd.DataFrame,
    threshold_pct: float = 50.0,
) -> list[dict]:
    """
    Flag any site whose weekly average call drop rate or latency is more than
    `threshold_pct`% above its own month-to-date average.
    """
    tracked_kpis = ["call_drop_rate_pct", "latency_ms"]
    mtd_means = mtd_df.groupby("site_id")[tracked_kpis].mean()
    week_means = week_df.groupby("site_id")[tracked_kpis].mean()

    worsening = []
    for site_id in week_means.index:
        for kpi in tracked_kpis:
            mtd_val = float(mtd_means.loc[site_id, kpi])
            week_val = float(week_means.loc[site_id, kpi])
            if mtd_val > 0:
                pct_above = ((week_val - mtd_val) / mtd_val) * 100.0
                if pct_above > threshold_pct:
                    worsening.append(
                        {
                            "site_id": site_id,
                            "kpi": kpi,
                            "kpi_label": KPI_DISPLAY_NAMES[kpi],
                            "week_avg": round(week_val, 2),
                            "mtd_avg": round(mtd_val, 2),
                            "pct_above": round(pct_above, 1),
                        }
                    )
    return sorted(worsening, key=lambda r: -r["pct_above"])


def build_prev_week_outage_note(
    prev_df: pd.DataFrame,
    prev_alarms: pd.DataFrame,
    prev_start: date,
    prev_end: date,
) -> str | None:
    """Return an explanatory note if the previous week had a complete service outage."""
    if prev_df.empty or prev_alarms.empty:
        return None
    prev_windows = classify_critical_windows(prev_df, prev_alarms)
    outages = [w for w in prev_windows if w["window_type"] == "outage"]
    if not outages:
        return None

    parts = [
        f"{w['site_id']} ({w['total_hours']}h total, {w['start_time']} to {w['end_time']})"
        for w in outages
    ]
    return (
        f"Previous week ({prev_start} to {prev_end}) includes a major service outage at "
        + ", ".join(parts)
        + ", which inflates prior-week call drop rate and packet loss and distorts "
        "week-over-week percentage improvements."
    )


def is_network_wide_congestion(congestion_per_site: pd.DataFrame) -> bool:
    """Return True when all sites experience congestion and top sites tie at the same cap."""
    total_sites = len(congestion_per_site)
    affected_sites = int((congestion_per_site["congestion_hours"] > 0).sum())
    if total_sites == 0 or affected_sites < total_sites:
        return False
    return (
        congestion_per_site["congestion_hours"].nunique() == 1
        or congestion_per_site.head(5)["congestion_hours"].nunique() == 1
    )


def generate_recommendations(
    week_df: pd.DataFrame,
    critical_windows: list[dict],
    congestion_per_site: pd.DataFrame,
    congestion_per_hour: pd.DataFrame,
) -> list[str]:
    """Apply simple rule-based checks to generate actionable recommendations."""
    recommendations: list[str] = []
    site_means = week_df.groupby("site_id", as_index=False)[KPI_COLUMNS].mean()

    # Rule 1: Weak RSRP -> check antenna tilt / coverage
    weak_rf_sites = site_means[site_means["rsrp_dbm"] < -100.0]["site_id"].tolist()
    if weak_rf_sites:
        sites_str = ", ".join(weak_rf_sites)
        recommendations.append(
            f"**Weak Signal Coverage ({sites_str})**: Average RSRP is below -100 dBm — "
            "check antenna tilt/coverage and inspect RF obstructions."
        )

    # Rule 2: High Call Drop Rate -> inspect for interference or handover problems
    high_drop_sites = site_means[site_means["call_drop_rate_pct"] > 2.0]["site_id"].tolist()
    if high_drop_sites:
        sites_str = ", ".join(high_drop_sites)
        recommendations.append(
            f"**High Call Drop Rate ({sites_str})**: Weekly drop rate exceeds 2% — "
            "inspect for interference or handover problems."
        )

    # Rule 3: Evening Congestion -> consider capacity expansion
    affected_congestion_sites = int((congestion_per_site["congestion_hours"] > 0).sum())
    peak_hours = congestion_per_hour[congestion_per_hour["congestion_count"] > 0]["hour"].tolist()
    if affected_congestion_sites > 0:
        hour_range = f"{min(peak_hours):02d}:00-{max(peak_hours):02d}:59" if peak_hours else "evening peak"
        recommendations.append(
            f"**Evening Peak Congestion ({affected_congestion_sites} sites affected during {hour_range})**: "
            "High PRB utilization (>70%) paired with elevated latency (>40 ms) — consider capacity expansion."
        )

    # Rule 4: Outages vs recurring critical windows -> check backhaul / power
    true_outage_sites = sorted({w["site_id"] for w in critical_windows if w["window_type"] == "outage"})
    if true_outage_sites:
        sites_str = ", ".join(true_outage_sites)
        recommendations.append(
            f"**Service Outage ({sites_str})**: Complete service loss detected for 3+ consecutive hours — "
            "check backhaul/power and radio unit health immediately."
        )

    recurring_sites = sorted(
        {w["site_id"] for w in critical_windows if w["window_type"] == "recurring critical window"}
    )
    if recurring_sites:
        sites_str = ", ".join(recurring_sites)
        recommendations.append(
            f"**Recurring Critical Windows ({sites_str})**: Sustained critical KPI thresholds reached — "
            "check backhaul/power stability and site-level hardware/RF alarms."
        )

    # Rule 5: High average latency / packet loss -> audit backhaul transport
    high_latency_sites = site_means[site_means["latency_ms"] > 40.0]["site_id"].tolist()
    if high_latency_sites:
        sites_str = ", ".join(high_latency_sites)
        recommendations.append(
            f"**Elevated Latency ({sites_str})**: Weekly average latency exceeds 40 ms — "
            "audit backhaul link utilization and QoS routing."
        )

    if not recommendations:
        recommendations.append("Network KPIs are within healthy operating ranges; continue routine monitoring.")

    return recommendations


def extract_key_issues(
    week_alarms: pd.DataFrame,
    critical_windows: list[dict],
    worsening_sites: list[dict],
    congestion_per_site: pd.DataFrame,
    congestion_per_hour: pd.DataFrame,
) -> list[str]:
    """Build a concise bullet list of the main issues observed during the week."""
    issues: list[str] = []

    if not week_alarms.empty:
        top_alarm_sites = (
            week_alarms.groupby("site_id", as_index=False)
            .size()
            .rename(columns={"size": "alarms"})
            .sort_values("alarms", ascending=False)
            .head(4)
        )
        for _, row in top_alarm_sites.iterrows():
            site = row["site_id"]
            site_alarms = week_alarms[week_alarms["site_id"] == site]
            top_kpi = site_alarms["kpi"].value_counts().index[0]
            crit_count = int((site_alarms["severity"] == "Critical").sum())
            issues.append(
                f"`{site}` generated **{int(row['alarms'])}** alarms "
                f"({crit_count} Critical), primarily driven by `{top_kpi}`."
            )

    for item in worsening_sites:
        issues.append(
            f"**Trend vs. Month Average**: `{item['site_id']}` is worsening — weekly {item['kpi_label']} "
            f"is **{item['week_avg']}** vs. **{item['mtd_avg']}** month-to-date (**+{item['pct_above']}%**)."
        )

    for win in critical_windows:
        if win["window_count"] == 1 and win["total_hours"] >= 120:
            span = "the whole week" if win["total_hours"] >= 160 else "most of the week"
            issues.append(
                f"`{win['site_id']}` ({win['region']}) was **continuously in critical state "
                f"for {span} ({win['total_hours']} hours)**."
            )
        else:
            win_label = "outage" if win["window_type"] == "outage" else "recurring critical window"
            plural = "s" if win["window_count"] != 1 else ""
            issues.append(
                f"`{win['site_id']}` ({win['region']}) had **{win['window_count']} {win_label}{plural}** "
                f"totaling **{win['total_hours']} hours** ({win['typical_time']})."
            )

    if is_network_wide_congestion(congestion_per_site):
        min_h = int(congestion_per_site["congestion_hours"].min())
        max_h = int(congestion_per_site["congestion_hours"].max())
        active_hrs = congestion_per_hour[congestion_per_hour["congestion_count"] > 0]["hour"].tolist()
        peak_desc = f"{min(active_hrs):02d}:00-{max(active_hrs):02d}:59" if active_hrs else "evening peak"
        range_desc = f"{max_h}h each" if min_h == max_h else f"{min_h}–{max_h}h per site"
        issues.append(
            f"Evening peak congestion ({peak_desc}) was **network-wide** across all "
            f"{len(congestion_per_site)} sites ({range_desc})."
        )
    else:
        top_congested = congestion_per_site[congestion_per_site["congestion_hours"] > 0].head(3)
        if not top_congested.empty:
            names = ", ".join(
                f"`{r['site_id']}` ({int(r['congestion_hours'])}h)"
                for _, r in top_congested.iterrows()
            )
            issues.append(f"Highest evening congestion recorded at: {names}.")

    return issues or ["No major network issues detected during this period."]


def build_executive_summary(
    start_date: date,
    end_date: date,
    week_df: pd.DataFrame,
    kpi_table: pd.DataFrame,
    week_alarms: pd.DataFrame,
    congestion_per_site: pd.DataFrame,
    congestion_per_hour: pd.DataFrame,
    worsening_sites: list[dict],
) -> str:
    """Create a 3-4 sentence plain-English executive summary."""
    num_sites = week_df["site_id"].nunique()
    total_alarms = len(week_alarms)
    critical_alarms = int((week_alarms["severity"] == "Critical").sum())

    drop_row = kpi_table[kpi_table["KPI"] == "Call Drop Rate (%)"].iloc[0]
    lat_row = kpi_table[kpi_table["KPI"] == "Latency (ms)"].iloc[0]
    tp_row = kpi_table[kpi_table["KPI"] == "Throughput (Mbps)"].iloc[0]

    affected_sites = int((congestion_per_site["congestion_hours"] > 0).sum())
    peak_hours = congestion_per_hour[congestion_per_hour["congestion_count"] > 0]["hour"].tolist()
    peak_desc = f"{min(peak_hours):02d}:00-{max(peak_hours):02d}:59" if peak_hours else "none"

    top_site = (
        week_alarms["site_id"].value_counts().index[0]
        if not week_alarms.empty
        else "None"
    )

    if worsening_sites:
        worsening_desc = ", ".join(
            f"{w['site_id']} ({w['kpi_label']} +{w['pct_above']}% vs. month-to-date avg)"
            for w in worsening_sites
        )
        trend_sentence = (
            f"Site {top_site} accounted for the highest alarm volume, and worsening trends "
            f"above month-to-date baselines (>50%) were flagged at {worsening_desc}."
        )
    else:
        trend_sentence = (
            f"Site {top_site} accounted for the highest alarm volume and requires priority "
            "engineering review."
        )

    return (
        f"Between {start_date} and {end_date}, the mobile network across {num_sites} cell sites "
        f"recorded {total_alarms:,} total alarms ({critical_alarms:,} Critical). "
        f"Network-wide average call drop rate was {drop_row['This Week']}% ({drop_row['Change']} vs. prior week), "
        f"latency averaged {lat_row['This Week']} ms ({lat_row['Change']}), and download throughput averaged "
        f"{tp_row['This Week']} Mbps ({tp_row['Change']}). "
        f"Peak-hour congestion affected {affected_sites} of {num_sites} sites (concentrated during {peak_desc}). "
        + trend_sentence
    )


def format_markdown_report(
    start_date: date,
    end_date: date,
    exec_summary: str,
    kpi_table: pd.DataFrame,
    kpi_comparison_note: str | None,
    worst_sites: dict[str, pd.DataFrame],
    congestion_per_site: pd.DataFrame,
    congestion_per_hour: pd.DataFrame,
    severity_counts: pd.DataFrame,
    type_counts: pd.DataFrame,
    key_issues: list[str],
    recommendations: list[str],
) -> str:
    """Assemble the complete weekly report as a Markdown string."""
    lines: list[str] = [
        f"# Weekly Network Performance Report ({start_date} to {end_date})",
        "",
        "## 1. Executive Summary",
        exec_summary,
        "",
        "## 2. Network KPI Summary (This Week vs. Previous Week)",
        df_to_markdown(kpi_table),
    ]

    if kpi_comparison_note:
        lines.extend(["", f"> **Note:** {kpi_comparison_note}"])

    lines.extend(["", "## 3. Top 5 Worst Sites by KPI"])
    for kpi, table in worst_sites.items():
        lines.append(f"### {WORST_KPI_RULES[kpi]['label']}")
        lines.append(df_to_markdown(table))
        lines.append("")

    total_sites = len(congestion_per_site)
    affected_sites = int((congestion_per_site["congestion_hours"] > 0).sum())
    total_congested_hrs = int(congestion_per_site["congestion_hours"].sum())
    active_hours = congestion_per_hour[congestion_per_hour["congestion_count"] > 0]
    peak_hours_str = (
        ", ".join(f"{int(h):02d}:00" for h in active_hours["hour"].tolist())
        if not active_hours.empty
        else "None"
    )

    lines.extend(
        [
            "## 4. Congestion Summary (PRB > 70% & Latency > 40 ms)",
            f"- **Sites Affected**: {affected_sites} of {total_sites} sites",
            f"- **Total Congested Site-Hours**: {total_congested_hrs}",
            f"- **Congested Hours of Day**: {peak_hours_str}",
        ]
    )

    if is_network_wide_congestion(congestion_per_site):
        min_h = int(congestion_per_site["congestion_hours"].min())
        max_h = int(congestion_per_site["congestion_hours"].max())
        if min_h == max_h:
            lines.append(
                f"- **Scope**: Congestion is **network-wide** — all {total_sites} sites "
                f"experienced {max_h} congested hours each."
            )
        else:
            top_tied = int((congestion_per_site["congestion_hours"] == max_h).sum())
            lines.append(
                f"- **Scope**: Congestion is **network-wide** — all {total_sites} sites were affected "
                f"({min_h}–{max_h} congested hours per site; {top_tied} sites tied at {max_h} hours)."
            )
    else:
        lines.extend(
            [
                "",
                "**Top 5 Most Congested Sites:**",
                df_to_markdown(congestion_per_site.head(5)),
            ]
        )

    lines.extend(
        [
            "",
            "## 5. Alarm Summary",
            "### By Severity",
            df_to_markdown(severity_counts),
            "",
            "### By Alert Type",
            df_to_markdown(type_counts),
            "",
            "## 6. Key Issues",
            *[f"- {issue}" for issue in key_issues],
            "",
            "## 7. Automated Recommendations",
            *[f"- {rec}" for rec in recommendations],
            "",
            "---",
            "*Generated from synthetic telecom KPI data by `src/report.py`.*",
        ]
    )
    return "\n".join(lines)


def save_pdf_report(
    pdf_path: Path,
    start_date: date,
    end_date: date,
    exec_summary: str,
    kpi_table: pd.DataFrame,
    kpi_comparison_note: str | None,
    week_df: pd.DataFrame,
    worst_sites: dict[str, pd.DataFrame],
    week_alarms: pd.DataFrame,
    recommendations: list[str],
) -> None:
    """Create a 2-page PDF report containing tables, recommendations, and two charts."""
    with PdfPages(pdf_path) as pdf:
        # ---- Page 1: Summary Text, KPI Table, Recommendations ----
        fig = plt.figure(figsize=(8.5, 11))
        fig.patch.set_facecolor("white")
        ax = fig.add_axes([0.07, 0.05, 0.86, 0.90])
        ax.axis("off")

        y = 0.98
        ax.text(0.0, y, "Weekly Telecom Network Performance Report", fontsize=16, fontweight="bold", va="top")
        y -= 0.035
        ax.text(0.0, y, f"Reporting Period: {start_date} to {end_date}", fontsize=10, color="#444444", va="top")
        y -= 0.045

        ax.text(0.0, y, "Executive Summary", fontsize=12, fontweight="bold", va="top")
        y -= 0.028
        wrapped_summary = textwrap.fill(exec_summary, width=95)
        ax.text(0.0, y, wrapped_summary, fontsize=9.5, va="top", linespacing=1.4)
        y -= 0.025 * (wrapped_summary.count("\n") + 2)

        # Network KPI Comparison Table
        ax.text(0.0, y, "Network KPI Summary (This Week vs. Previous Week)", fontsize=12, fontweight="bold", va="top")
        y -= 0.02
        table_ax = fig.add_axes([0.07, max(y - 0.23, 0.35), 0.86, 0.21])
        table_ax.axis("off")
        tbl = table_ax.table(
            cellText=kpi_table.values,
            colLabels=kpi_table.columns,
            loc="center",
            cellLoc="center",
        )
        tbl.auto_set_font_size(False)
        tbl.set_fontsize(9)
        tbl.scale(1, 1.4)
        for (row_idx, _), cell in tbl.get_celld().items():
            if row_idx == 0:
                cell.set_facecolor("#1f4e78")
                cell.set_text_props(color="white", fontweight="bold")

        y = max(y - 0.25, 0.34)
        if kpi_comparison_note:
            wrapped_note = textwrap.fill(f"Note: {kpi_comparison_note}", width=95)
            ax.text(0.0, y, wrapped_note, fontsize=8.5, style="italic", color="#555555", va="top", linespacing=1.3)
            y -= 0.022 * (wrapped_note.count("\n") + 1.5)

        ax.text(0.0, y, "Automated Recommendations", fontsize=12, fontweight="bold", va="top")
        y -= 0.03
        for rec in recommendations:
            clean_rec = rec.replace("**", "")
            wrapped_rec = textwrap.fill(f"- {clean_rec}", width=95, subsequent_indent="  ")
            ax.text(0.0, y, wrapped_rec, fontsize=9, va="top", linespacing=1.35)
            y -= 0.022 * (wrapped_rec.count("\n") + 1.3)

        pdf.savefig(fig)
        plt.close(fig)

        # ---- Page 2: Two Charts (Daily Call Drop Rate + Top 5 Worst Sites) ----
        fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(8.5, 11))
        fig.subplots_adjust(hspace=0.38, top=0.92, bottom=0.08, left=0.11, right=0.95)
        fig.suptitle(f"Network Performance Charts ({start_date} to {end_date})", fontsize=14, fontweight="bold")

        # Chart 1: Daily Call Drop Rate (%) - Top 3 worst sites vs. network average
        daily_site = compute_daily_site_kpis(week_df)
        daily_avg = daily_site.groupby("date", as_index=False)["call_drop_rate_pct"].mean()
        ax1.plot(daily_avg["date"], daily_avg["call_drop_rate_pct"], label="Network Avg", linewidth=2.5, color="#1f77b4")

        top3_drop_sites = worst_sites["call_drop_rate_pct"]["site_id"].head(3).tolist()
        for site_id in top3_drop_sites:
            s_df = daily_site[daily_site["site_id"] == site_id]
            ax1.plot(s_df["date"], s_df["call_drop_rate_pct"], marker="o", linestyle="--", label=site_id)

        ax1.set_title("Daily Call Drop Rate (%) — Top 3 Worst Sites vs. Network Average", fontsize=11, fontweight="bold")
        ax1.set_ylabel("Call Drop Rate (%)")
        ax1.grid(True, alpha=0.3)
        ax1.legend()
        ax1.tick_params(axis="x", rotation=25)

        # Chart 2: Top 5 Worst Sites by Latency (ms) or Total Alarms
        if not week_alarms.empty:
            top_alarms = (
                week_alarms.groupby("site_id", as_index=False)
                .size()
                .rename(columns={"size": "alarms"})
                .sort_values("alarms", ascending=False)
                .head(5)
            )
            bars = ax2.bar(top_alarms["site_id"], top_alarms["alarms"], color="#d62728", alpha=0.85)
            ax2.set_title("Top 5 Most Alarmed Sites (Weekly Alarm Count)", fontsize=11, fontweight="bold")
            ax2.set_ylabel("Number of Alarms")
            ax2.grid(True, axis="y", alpha=0.3)
            for bar in bars:
                height = bar.get_height()
                ax2.text(
                    bar.get_x() + bar.get_width() / 2.0,
                    height + 1,
                    f"{int(height)}",
                    ha="center",
                    va="bottom",
                    fontsize=9,
                )
        else:
            worst_lat = worst_sites["latency_ms"]
            ax2.bar(worst_lat["site_id"], worst_lat["latency_ms"], color="#ff7f0e")
            ax2.set_title("Top 5 Worst Sites by Average Latency (ms)", fontsize=11, fontweight="bold")
            ax2.set_ylabel("Latency (ms)")

        pdf.savefig(fig)
        plt.close(fig)


def generate_weekly_report(
    week_start: str | date | None = None,
    df: pd.DataFrame | None = None,
    alarms: pd.DataFrame | None = None,
    output_dir: Path = REPORTS_DIR,
) -> tuple[Path, Path, str]:
    """
    Generate both Markdown and PDF weekly reports and return
    `(md_path, pdf_path, markdown_content)`.
    """
    df = df if df is not None else load_kpi_data()
    # Build alarms on full history so 30-day baselines and outage windows stay intact
    alarms = alarms if alarms is not None else build_alarm_table(df)

    start_date, end_date, prev_start, prev_end = resolve_week_window(df, week_start)
    dates = df["timestamp"].dt.date
    week_df = df[(dates >= start_date) & (dates <= end_date)]
    prev_df = df[(dates >= prev_start) & (dates <= prev_end)]
    mtd_df = df[dates <= end_date]

    alarm_dates = alarms["timestamp"].dt.date
    week_alarms = alarms[(alarm_dates >= start_date) & (alarm_dates <= end_date)]
    prev_alarms = alarms[(alarm_dates >= prev_start) & (alarm_dates <= prev_end)]

    kpi_table = build_kpi_comparison_table(week_df, prev_df)
    kpi_comparison_note = build_prev_week_outage_note(prev_df, prev_alarms, prev_start, prev_end)
    worst_sites = rank_worst_sites(week_df, top_n=5)
    congestion_per_site, congestion_per_hour = find_congestion_hours(week_df)
    critical_windows = classify_critical_windows(week_df, week_alarms)
    worsening_sites = find_worsening_sites(mtd_df, week_df, threshold_pct=50.0)

    severity_counts = (
        week_alarms["severity"].value_counts().rename_axis("Severity").reset_index(name="Count")
        if not week_alarms.empty
        else pd.DataFrame(columns=["Severity", "Count"])
    )
    type_counts = (
        week_alarms["alert_type"].value_counts().rename_axis("Alert Type").reset_index(name="Count")
        if not week_alarms.empty
        else pd.DataFrame(columns=["Alert Type", "Count"])
    )

    key_issues = extract_key_issues(
        week_alarms, critical_windows, worsening_sites, congestion_per_site, congestion_per_hour
    )
    recommendations = generate_recommendations(
        week_df, critical_windows, congestion_per_site, congestion_per_hour
    )
    exec_summary = build_executive_summary(
        start_date,
        end_date,
        week_df,
        kpi_table,
        week_alarms,
        congestion_per_site,
        congestion_per_hour,
        worsening_sites,
    )

    markdown_text = format_markdown_report(
        start_date=start_date,
        end_date=end_date,
        exec_summary=exec_summary,
        kpi_table=kpi_table,
        kpi_comparison_note=kpi_comparison_note,
        worst_sites=worst_sites,
        congestion_per_site=congestion_per_site,
        congestion_per_hour=congestion_per_hour,
        severity_counts=severity_counts,
        type_counts=type_counts,
        key_issues=key_issues,
        recommendations=recommendations,
    )

    output_dir.mkdir(parents=True, exist_ok=True)
    stem = f"weekly_report_{start_date.isoformat()}"
    md_path = output_dir / f"{stem}.md"
    pdf_path = output_dir / f"{stem}.pdf"

    md_path.write_text(markdown_text, encoding="utf-8")
    save_pdf_report(
        pdf_path=pdf_path,
        start_date=start_date,
        end_date=end_date,
        exec_summary=exec_summary,
        kpi_table=kpi_table,
        kpi_comparison_note=kpi_comparison_note,
        week_df=week_df,
        worst_sites=worst_sites,
        week_alarms=week_alarms,
        recommendations=recommendations,
    )

    return md_path, pdf_path, markdown_text


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate weekly Telecom Network Performance reports (Markdown + PDF)."
    )
    parser.add_argument(
        "--week",
        type=str,
        default=None,
        help="Start date of the 7-day report week (YYYY-MM-DD). Defaults to last full week.",
    )
    args = parser.parse_args()

    md_path, pdf_path, markdown_text = generate_weekly_report(week_start=args.week)
    print(f"Markdown report saved to: {md_path}")
    print(f"PDF report saved to:      {pdf_path}\n")
    print(markdown_text)


if __name__ == "__main__":
    main()
