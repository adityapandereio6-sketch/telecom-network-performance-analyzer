"""
Telecom Network Alert & Anomaly Detection Module
================================================
Detects network issues using three complementary approaches:
  1. Static KPI threshold rules (Major / Critical)
  2. Statistical & ML anomaly detection (per-site hourly Z-score + IsolationForest)
  3. Outage window detection (3+ consecutive hours with Critical alerts)
"""

from pathlib import Path
import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import StandardScaler

# Support running both as `python src/alerts.py` and `from src.alerts import ...`
try:
    from src.analysis import KPI_COLUMNS, load_kpi_data
except ImportError:
    from analysis import KPI_COLUMNS, load_kpi_data

# Standard alarm table column order
ALARM_COLUMNS = [
    "timestamp",
    "site_id",
    "region",
    "kpi",
    "value",
    "severity",
    "alert_type",
]

# Static threshold rules per KPI:
#   "above" -> alert when value > threshold
#   "below" -> alert when value < threshold
THRESHOLD_RULES = {
    "call_drop_rate_pct": {"direction": "above", "major": 2.0, "critical": 4.0},
    "latency_ms": {"direction": "above", "major": 80.0, "critical": 150.0},
    "packet_loss_pct": {"direction": "above", "major": 1.0, "critical": 3.0},
    "rsrp_dbm": {"direction": "below", "major": -100.0, "critical": -110.0},
    "throughput_mbps": {"direction": "below", "major": 20.0, "critical": 10.0},
}

ZSCORE_KPIS = ["latency_ms", "call_drop_rate_pct", "throughput_mbps"]


def detect_threshold_alarms(df: pd.DataFrame) -> pd.DataFrame:
    """
    Evaluate each hourly row against static Major and Critical KPI thresholds.
    If a row breaches Critical, only Critical is recorded (not a duplicate Major).
    """
    alarm_parts = []

    for kpi, rule in THRESHOLD_RULES.items():
        values = df[kpi]
        if rule["direction"] == "above":
            is_critical = values > rule["critical"]
            is_major = (values > rule["major"]) & (~is_critical)
        else:
            is_critical = values < rule["critical"]
            is_major = (values < rule["major"]) & (~is_critical)

        triggered = is_critical | is_major
        if not triggered.any():
            continue

        part = df.loc[triggered, ["timestamp", "site_id", "region"]].copy()
        part["kpi"] = kpi
        part["value"] = df.loc[triggered, kpi].round(2)
        part["severity"] = np.where(is_critical.loc[triggered], "Critical", "Major")
        part["alert_type"] = "threshold"
        alarm_parts.append(part)

    if not alarm_parts:
        return pd.DataFrame(columns=ALARM_COLUMNS)

    return pd.concat(alarm_parts, ignore_index=True)[ALARM_COLUMNS]


def detect_zscore_anomalies(
    df: pd.DataFrame,
    kpis: list[str] | None = None,
    z_threshold: float = 3.0,
) -> pd.DataFrame:
    """
    Compare each site's hourly KPI against that same site's normal behavior
    for the same hour of day (0-23) using a Z-score: z = (x - mean) / std.
    Flags rows where |z| > z_threshold.
    """
    kpis = kpis or ZSCORE_KPIS
    work = df.copy()
    work["hour"] = work["timestamp"].dt.hour

    alarm_parts = []
    for kpi in kpis:
        grouped = work.groupby(["site_id", "hour"])[kpi]
        hour_mean = grouped.transform("mean")
        hour_std = grouped.transform("std").replace(0, np.nan)

        z_scores = (work[kpi] - hour_mean) / hour_std
        flagged = z_scores.abs() > z_threshold
        if not flagged.any():
            continue

        part = work.loc[flagged, ["timestamp", "site_id", "region"]].copy()
        part["kpi"] = kpi
        part["value"] = work.loc[flagged, kpi].round(2)
        part["severity"] = np.where(z_scores.loc[flagged].abs() > 5.0, "Major", "Warning")
        part["alert_type"] = "anomaly"
        alarm_parts.append(part)

    if not alarm_parts:
        return pd.DataFrame(columns=ALARM_COLUMNS)

    return pd.concat(alarm_parts, ignore_index=True)[ALARM_COLUMNS]


def detect_isolation_forest_anomalies(
    df: pd.DataFrame,
    contamination: float = 0.01,
    random_state: int = 42,
) -> pd.DataFrame:
    """
    Run scikit-learn IsolationForest across all numeric KPIs to catch unusual
    combinations of metrics (multivariate anomalies).
    """
    features = df[KPI_COLUMNS].copy()
    scaled_features = StandardScaler().fit_transform(features)

    model = IsolationForest(
        contamination=contamination,
        random_state=random_state,
    )
    # IsolationForest returns -1 for anomalies and 1 for normal observations
    predictions = model.fit_predict(scaled_features)
    # Lower (more negative) decision_function score means more anomalous
    anomaly_scores = -model.decision_function(scaled_features)

    flagged = predictions == -1
    if not flagged.any():
        return pd.DataFrame(columns=ALARM_COLUMNS)

    alarms = df.loc[flagged, ["timestamp", "site_id", "region"]].copy()
    alarms["kpi"] = "multivariate_iforest"
    alarms["value"] = np.round(anomaly_scores[flagged], 3)
    alarms["severity"] = "Warning"
    alarms["alert_type"] = "anomaly"
    return alarms[ALARM_COLUMNS].reset_index(drop=True)


def find_outage_windows(
    threshold_alarms: pd.DataFrame,
    min_consecutive_hours: int = 3,
) -> pd.DataFrame:
    """
    Identify consecutive runs of `min_consecutive_hours` or more where a site
    has at least one Critical threshold alert.

    Returns a summary table with start_time, end_time, and duration_hours.
    """
    critical = threshold_alarms[threshold_alarms["severity"] == "Critical"]
    if critical.empty:
        return pd.DataFrame(
            columns=["site_id", "region", "start_time", "end_time", "duration_hours"]
        )

    # Deduplicate to one row per (site_id, timestamp) that had any Critical alert
    critical_hours = (
        critical[["site_id", "region", "timestamp"]]
        .drop_duplicates()
        .sort_values(["site_id", "timestamp"])
        .reset_index(drop=True)
    )

    # Start a new run whenever the site changes or the gap is not 1 hour
    same_site = critical_hours["site_id"] == critical_hours["site_id"].shift(1)
    is_next_hour = (critical_hours["timestamp"] - critical_hours["timestamp"].shift(1)) == pd.Timedelta(hours=1)
    critical_hours["run_id"] = (~(same_site & is_next_hour)).cumsum()

    windows = (
        critical_hours.groupby(["run_id", "site_id", "region"], as_index=False)
        .agg(
            start_time=("timestamp", "min"),
            end_time=("timestamp", "max"),
            duration_hours=("timestamp", "count"),
        )
    )
    windows = windows[windows["duration_hours"] >= min_consecutive_hours].copy()
    return windows.drop(columns=["run_id"]).sort_values("start_time").reset_index(drop=True)


def detect_outage_alarms(
    threshold_alarms: pd.DataFrame,
    min_consecutive_hours: int = 3,
) -> pd.DataFrame:
    """Convert detected outage windows into rows matching the unified alarm schema."""
    windows = find_outage_windows(threshold_alarms, min_consecutive_hours)
    if windows.empty:
        return pd.DataFrame(columns=ALARM_COLUMNS)

    alarms = pd.DataFrame(
        {
            "timestamp": windows["start_time"],
            "site_id": windows["site_id"],
            "region": windows["region"],
            "kpi": "outage_duration_hrs",
            "value": windows["duration_hours"].astype(float),
            "severity": "Critical",
            "alert_type": "outage",
        }
    )
    return alarms[ALARM_COLUMNS].reset_index(drop=True)


def build_alarm_table(df: pd.DataFrame) -> pd.DataFrame:
    """
    Run all alert detectors (threshold, Z-score, IsolationForest, outage windows)
    and combine results into one sorted alarm DataFrame.
    """
    threshold_alarms = detect_threshold_alarms(df)
    zscore_alarms = detect_zscore_anomalies(df)
    iforest_alarms = detect_isolation_forest_anomalies(df)
    outage_alarms = detect_outage_alarms(threshold_alarms)

    all_alarms = pd.concat(
        [threshold_alarms, zscore_alarms, iforest_alarms, outage_alarms],
        ignore_index=True,
    )
    return all_alarms.sort_values(["timestamp", "site_id", "alert_type"]).reset_index(drop=True)


def main() -> None:
    """Run all alert detections and print summary counts plus sample alarms."""
    df = load_kpi_data()
    alarms = build_alarm_table(df)

    print(f"Total alarms generated: {len(alarms):,}\n")

    print("=== 1. Total Alarms by Severity ===")
    severity_counts = alarms["severity"].value_counts().rename_axis("severity").reset_index(name="count")
    print(severity_counts.to_string(index=False))

    print("\n=== 2. Total Alarms by Alert Type ===")
    type_counts = alarms["alert_type"].value_counts().rename_axis("alert_type").reset_index(name="count")
    print(type_counts.to_string(index=False))

    print("\n=== 3. Top 10 Most Alarmed Sites ===")
    site_counts = (
        alarms.groupby(["site_id", "region"], as_index=False)
        .size()
        .rename(columns={"size": "alarm_count"})
        .sort_values("alarm_count", ascending=False)
        .head(10)
    )
    print(site_counts.to_string(index=False))

    print("\n=== 4. Detected Outage Windows (3+ Consecutive Critical Hours) ===")
    threshold_only = alarms[alarms["alert_type"] == "threshold"]
    outage_windows = find_outage_windows(threshold_only)
    print(outage_windows.to_string(index=False))

    print("\n=== 5. First 15 Alarms ===")
    print(alarms.head(15).to_string(index=False))


if __name__ == "__main__":
    main()
