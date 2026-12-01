"""
Telecom KPI Analysis Module
===========================
Reusable pandas functions to summarize cell site performance, daily trends,
hourly traffic patterns, worst-performing sites, and peak congestion hours.
"""

from pathlib import Path
import pandas as pd

# Default path to the generated KPI dataset
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DATA_PATH = PROJECT_ROOT / "data" / "kpi_data.csv"

# Core numeric KPI columns used across aggregations
KPI_COLUMNS = [
    "call_drop_rate_pct",
    "latency_ms",
    "throughput_mbps",
    "packet_loss_pct",
    "rsrp_dbm",
    "prb_utilization_pct",
]

# Defines "worst" direction for each ranked KPI:
#   ascending=False -> highest values are worst (e.g., drop rate, latency, packet loss)
#   ascending=True  -> lowest values are worst (e.g., throughput, or more-negative RSRP dBm)
WORST_KPI_RULES = {
    "call_drop_rate_pct": {"ascending": False, "label": "Highest Call Drop Rate (%)"},
    "latency_ms": {"ascending": False, "label": "Highest Latency (ms)"},
    "packet_loss_pct": {"ascending": False, "label": "Highest Packet Loss (%)"},
    "throughput_mbps": {"ascending": True, "label": "Lowest Throughput (Mbps)"},
    "rsrp_dbm": {"ascending": True, "label": "Weakest Signal - Lowest RSRP (dBm)"},
}


def load_kpi_data(filepath: str | Path = DEFAULT_DATA_PATH) -> pd.DataFrame:
    """Load KPI data from CSV and parse the timestamp column as datetime."""
    df = pd.read_csv(filepath, parse_dates=["timestamp"])
    return df


def compute_daily_site_kpis(df: pd.DataFrame) -> pd.DataFrame:
    """Compute daily average KPIs for each cell site (keeping its region)."""
    daily_df = df.copy()
    daily_df["date"] = daily_df["timestamp"].dt.date

    return (
        daily_df.groupby(["date", "site_id", "region"], as_index=False)[KPI_COLUMNS]
        .mean()
        .round(2)
    )


def compute_daily_region_kpis(df: pd.DataFrame) -> pd.DataFrame:
    """Compute daily average KPIs for each region."""
    daily_df = df.copy()
    daily_df["date"] = daily_df["timestamp"].dt.date

    return (
        daily_df.groupby(["date", "region"], as_index=False)[KPI_COLUMNS]
        .mean()
        .round(2)
    )


def compute_hourly_pattern(df: pd.DataFrame) -> pd.DataFrame:
    """Compute average KPIs by hour of day (0-23) across all sites and days."""
    hourly_df = df.copy()
    hourly_df["hour"] = hourly_df["timestamp"].dt.hour

    return (
        hourly_df.groupby("hour", as_index=False)[KPI_COLUMNS]
        .mean()
        .sort_values("hour")
        .round(2)
    )


def rank_worst_sites(df: pd.DataFrame, top_n: int = 5) -> dict[str, pd.DataFrame]:
    """
    Rank the worst `top_n` sites for each key KPI based on 30-day site averages.

    Returns a dictionary mapping each KPI name to a DataFrame of the worst sites.
    """
    site_means = (
        df.groupby(["site_id", "region"], as_index=False)[KPI_COLUMNS]
        .mean()
        .round(2)
    )

    worst_by_kpi: dict[str, pd.DataFrame] = {}
    for kpi, rule in WORST_KPI_RULES.items():
        ranked = (
            site_means[["site_id", "region", kpi]]
            .sort_values(kpi, ascending=rule["ascending"])
            .head(top_n)
            .reset_index(drop=True)
        )
        worst_by_kpi[kpi] = ranked

    return worst_by_kpi


def find_congestion_hours(
    df: pd.DataFrame,
    prb_threshold: float = 70.0,
    latency_threshold: float = 40.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """
    Identify congested hours where PRB utilization > prb_threshold AND latency > latency_threshold.

    Returns two DataFrames:
      1. congestion_per_site: count of congested hours per site_id (sorted highest first)
      2. congestion_per_hour: count of congested site-hours for each hour of day (0-23)
    """
    congested = df[
        (df["prb_utilization_pct"] > prb_threshold)
        & (df["latency_ms"] > latency_threshold)
    ].copy()
    congested["hour"] = congested["timestamp"].dt.hour

    # Count per site (include all sites so healthy sites with 0 are visible too)
    all_sites = df[["site_id", "region"]].drop_duplicates()
    site_counts = (
        congested.groupby(["site_id", "region"], as_index=False)
        .size()
        .rename(columns={"size": "congestion_hours"})
    )
    congestion_per_site = (
        all_sites.merge(site_counts, on=["site_id", "region"], how="left")
        .fillna({"congestion_hours": 0})
    )
    congestion_per_site["congestion_hours"] = congestion_per_site["congestion_hours"].astype(int)
    congestion_per_site = congestion_per_site.sort_values(
        ["congestion_hours", "site_id"], ascending=[False, True]
    ).reset_index(drop=True)

    # Count per hour of day (0-23), filling hours with no congestion as 0
    all_hours = pd.DataFrame({"hour": range(24)})
    hour_counts = (
        congested.groupby("hour", as_index=False)
        .size()
        .rename(columns={"size": "congestion_count"})
    )
    congestion_per_hour = (
        all_hours.merge(hour_counts, on="hour", how="left")
        .fillna({"congestion_count": 0})
    )
    congestion_per_hour["congestion_count"] = congestion_per_hour["congestion_count"].astype(int)

    return congestion_per_site, congestion_per_hour


def main() -> None:
    """Run all KPI analyses and print readable summary tables."""
    df = load_kpi_data()
    print(f"Loaded {len(df):,} rows across {df['site_id'].nunique()} sites "
          f"({df['timestamp'].min()} to {df['timestamp'].max()})\n")

    daily_site = compute_daily_site_kpis(df)
    print("=== 1. Daily Site Averages (First 10 Rows) ===")
    print(daily_site.head(10).to_string(index=False))

    daily_region = compute_daily_region_kpis(df)
    print("\n=== 2. Daily Region Averages (First 12 Rows) ===")
    print(daily_region.head(12).to_string(index=False))

    hourly_pattern = compute_hourly_pattern(df)
    print("\n=== 3. Hourly Traffic Pattern (0-23h Average Across All Sites) ===")
    print(hourly_pattern.to_string(index=False))

    print("\n=== 4. Top 5 Worst Sites by KPI ===")
    worst_sites = rank_worst_sites(df, top_n=5)
    for kpi, table in worst_sites.items():
        print(f"\n-- {WORST_KPI_RULES[kpi]['label']} --")
        print(table.to_string(index=False))

    congestion_per_site, congestion_per_hour = find_congestion_hours(df)
    print("\n=== 5a. Congestion Hours per Site (PRB > 70% & Latency > 40 ms) - Top 10 ===")
    print(congestion_per_site.head(10).to_string(index=False))

    print("\n=== 5b. Congestion Count by Hour of Day (0-23h) ===")
    print(congestion_per_hour.to_string(index=False))


if __name__ == "__main__":
    main()
