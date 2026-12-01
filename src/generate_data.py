"""
Synthetic Mobile Network KPI Data Generator
===========================================
Generates 30 days of hourly Key Performance Indicator (KPI) data for 25 cell sites
across 4 regions, including evening peak congestion, weekend traffic differences,
and 4 deliberately faulty sites for anomaly/fault analysis.
"""

from pathlib import Path
import numpy as np
import pandas as pd

# Fixed random seed so the generated dataset is identical every time you run this script.
RANDOM_SEED = 42

# Project paths (resolved relative to this file so it works from any working directory)
PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data"
OUTPUT_FILE = DATA_DIR / "kpi_data.csv"

# Simulation settings
NUM_SITES = 25
NUM_DAYS = 30
REGIONS = ["North", "South", "East", "West"]


def assign_sites_to_regions(num_sites: int, regions: list[str]) -> dict[str, str]:
    """Assign each cell site (SITE_01..SITE_25) to one of the 4 regions."""
    site_regions = {}
    for i in range(1, num_sites + 1):
        site_id = f"SITE_{i:02d}"
        # Round-robin assignment spreads sites evenly across regions
        region = regions[(i - 1) % len(regions)]
        site_regions[site_id] = region
    return site_regions


def compute_hourly_traffic_factor(hours: np.ndarray, is_weekend: np.ndarray) -> np.ndarray:
    """
    Return a traffic load multiplier (0.0 to 1.0+) based on time of day and weekday/weekend.

    - Late night (00:00-05:59): very low user activity (~0.20-0.30)
    - Daytime (09:00-17:59): moderate business/general traffic (~0.55-0.70)
    - Evening peak (18:00-21:59 / 6-10 pm): heavy streaming & residential usage (~0.90-1.00)
    - Weekends: slightly lower morning traffic, slightly higher afternoon/evening load
    """
    load = np.full(len(hours), 0.50, dtype=float)

    # Late night trough (midnight to 5 am)
    load[(hours >= 0) & (hours <= 5)] = 0.22
    # Morning ramp-up (6 am to 8 am)
    load[(hours >= 6) & (hours <= 8)] = 0.45
    # Daytime baseline (9 am to 5 pm)
    load[(hours >= 9) & (hours <= 17)] = 0.62
    # Evening peak congestion window: 6 pm to 10 pm (hours 18, 19, 20, 21)
    load[(hours >= 18) & (hours <= 21)] = 0.95
    # Late evening wind-down (10 pm to 11 pm)
    load[(hours >= 22) & (hours <= 23)] = 0.48

    # Weekend differences: quieter mornings (commute drops), busier afternoon/evening
    weekend_morning = is_weekend & (hours >= 6) & (hours <= 11)
    weekend_afternoon_evening = is_weekend & (hours >= 12) & (hours <= 22)
    load[weekend_morning] -= 0.12
    load[weekend_afternoon_evening] += 0.08

    return np.clip(load, 0.15, 1.05)


def generate_site_kpis(
    timestamps: pd.DatetimeIndex,
    site_id: str,
    region: str,
    rng: np.random.Generator,
) -> pd.DataFrame:
    """Generate 30 days of hourly KPIs for a single cell site."""
    n = len(timestamps)
    hours = np.asarray(timestamps.hour)
    is_weekend = np.asarray(timestamps.dayofweek >= 5)
    is_evening_peak = (hours >= 18) & (hours <= 21)

    # Progress from 0.0 (start of day 1) to 1.0 (end of day 30)
    progress = np.linspace(0.0, 1.0, n)

    # Base traffic load pattern for this site (with slight per-site variation)
    traffic_factor = compute_hourly_traffic_factor(hours, is_weekend)
    site_load_offset = rng.uniform(-0.05, 0.05)
    load = np.clip(traffic_factor + site_load_offset, 0.10, 1.05)

    # 1. PRB Utilization (%): percentage of radio frequency resource blocks in use (0-100%)
    prb_utilization = np.clip(load * 82.0 + rng.normal(0, 4.0, n), 5.0, 99.0)

    # 2. RSRP (dBm): signal strength (-120 dBm is very weak, -65 dBm is very strong)
    site_rsrp_base = rng.uniform(-88.0, -76.0)
    rsrp_dbm = np.clip(site_rsrp_base + rng.normal(0, 1.8, n), -120.0, -60.0)

    # 3. Latency (ms): round-trip delay; rises when PRB utilization / congestion is high
    latency_ms = 16.0 + 0.30 * prb_utilization + rng.normal(0, 2.5, n)
    latency_ms[is_evening_peak] += rng.uniform(5.0, 10.0, is_evening_peak.sum())
    latency_ms = np.clip(latency_ms, 10.0, 500.0)

    # 4. Throughput (Mbps): download speed; drops as more users share the cell (higher PRB)
    site_capacity_offset = rng.uniform(-6.0, 6.0)
    throughput_mbps = (
        95.0
        + site_capacity_offset
        - 0.62 * prb_utilization
        + rng.normal(0, 4.0, n)
    )
    throughput_mbps = np.clip(throughput_mbps, 5.0, 120.0)

    # 5. Call Drop Rate (%): percentage of calls/sessions that drop unexpectedly
    call_drop_rate = 0.25 + 0.009 * prb_utilization + rng.normal(0, 0.12, n)
    call_drop_rate[is_evening_peak] += 0.25
    call_drop_rate = np.clip(call_drop_rate, 0.05, 100.0)

    # 6. Packet Loss (%): percentage of data packets lost in transit
    packet_loss = 0.06 + 0.005 * prb_utilization + rng.normal(0, 0.06, n)
    packet_loss[is_evening_peak] += 0.15
    packet_loss = np.clip(packet_loss, 0.01, 100.0)

    # -------------------------------------------------------------------------
    # Deliberate Faulty Sites (4 sites with distinct, realistic network faults)
    # -------------------------------------------------------------------------
    if site_id == "SITE_04":
        # Fault 1: Gradual hardware/interference degradation -> steadily rising call drop rate
        degradation = 5.5 * (progress ** 1.4)
        call_drop_rate = np.clip(call_drop_rate + degradation, 0.05, 100.0)
        packet_loss = np.clip(packet_loss + 0.35 * degradation, 0.01, 100.0)

    elif site_id == "SITE_11":
        # Fault 2: Backhaul congestion during evening peak (6-10 pm) -> severe latency & loss spikes
        peak_count = is_evening_peak.sum()
        latency_ms[is_evening_peak] += rng.uniform(75.0, 130.0, peak_count)
        packet_loss[is_evening_peak] += rng.uniform(1.8, 3.8, peak_count)
        throughput_mbps[is_evening_peak] = np.clip(
            throughput_mbps[is_evening_peak] * 0.55, 2.0, 120.0
        )

    elif site_id == "SITE_18":
        # Fault 3: Complete 12-hour cell site outage on Day 18 (hours 414 to 426)
        outage_mask = (np.arange(n) >= 414) & (np.arange(n) < 426)
        prb_utilization[outage_mask] = 0.0
        throughput_mbps[outage_mask] = 0.0
        packet_loss[outage_mask] = 100.0
        call_drop_rate[outage_mask] = 100.0
        latency_ms[outage_mask] = 500.0
        rsrp_dbm[outage_mask] = -120.0

    elif site_id == "SITE_23":
        # Fault 4: Poor RF coverage / antenna tilt issue -> weak RSRP, low throughput, higher drops
        rsrp_dbm = np.clip(-109.0 + rng.normal(0, 2.2, n), -120.0, -95.0)
        throughput_mbps = np.clip(throughput_mbps * 0.45, 2.0, 120.0)
        call_drop_rate = np.clip(call_drop_rate + rng.uniform(1.8, 3.2, n), 0.05, 100.0)

    return pd.DataFrame(
        {
            "timestamp": timestamps,
            "site_id": site_id,
            "region": region,
            "call_drop_rate_pct": np.round(call_drop_rate, 2),
            "latency_ms": np.round(latency_ms, 2),
            "throughput_mbps": np.round(throughput_mbps, 2),
            "packet_loss_pct": np.round(packet_loss, 2),
            "rsrp_dbm": np.round(rsrp_dbm, 2),
            "prb_utilization_pct": np.round(prb_utilization, 2),
        }
    )


def generate_dataset(
    num_sites: int = NUM_SITES,
    num_days: int = NUM_DAYS,
    seed: int = RANDOM_SEED,
) -> pd.DataFrame:
    """Generate the full multi-site KPI dataset and return it as a DataFrame."""
    rng = np.random.default_rng(seed)

    # Hourly timestamps for 30 days (24 * 30 = 720 hours per site)
    timestamps = pd.date_range(
        start="2026-11-01 00:00:00",
        periods=num_days * 24,
        freq="h",
    )

    site_regions = assign_sites_to_regions(num_sites, REGIONS)
    site_frames = [
        generate_site_kpis(timestamps, site_id, region, rng)
        for site_id, region in site_regions.items()
    ]

    df = pd.concat(site_frames, ignore_index=True)
    # Sort chronologically, then by site_id for clean reading
    df = df.sort_values(["timestamp", "site_id"]).reset_index(drop=True)
    return df


def main() -> None:
    """Generate the synthetic KPI dataset and save it to data/kpi_data.csv."""
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    df = generate_dataset()
    df.to_csv(OUTPUT_FILE, index=False)
    print(f"Saved {len(df):,} rows to {OUTPUT_FILE}")


if __name__ == "__main__":
    main()
