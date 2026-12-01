# Telecom Network Performance Analyzer

A Python portfolio project for monitoring mobile cell-site Key Performance Indicators (KPIs), detecting network anomalies and outages, exploring congestion patterns in an interactive dashboard, and generating automated weekly Markdown/PDF reports.

> **Note on Data:** All KPI records in `data/kpi_data.csv` are **synthetic**, generated locally with a fixed random seed (`RANDOM_SEED = 42`) to simulate 4G/5G cellular traffic, evening peak congestion (6–10 pm), weekend shifts, and 4 deliberately faulty cell sites.

---

## Features

- **Synthetic Network Telemetry (`src/generate_data.py`)**: Simulates 25 cell sites across 4 regions for 30 days at hourly resolution (`18,000` rows), including realistic diurnal curves and 4 distinct site faults (rising drop rate, peak backhaul latency, 12-hour outage, weak RF coverage).
- **Reusable KPI Analytics (`src/analysis.py`)**: Daily site/region rollups, 0–23h traffic profiles, top-5 worst-site rankings, and peak congestion detection (`PRB > 70%` and `Latency > 40 ms`).
- **Multi-Layer Alerting (`src/alerts.py`)**: Static `Major`/`Critical` threshold rules, per-site hourly Z-score anomalies, `IsolationForest` multivariate anomaly detection, and consecutive-hour critical/outage window detection.
- **Interactive Dashboard (`app.py`)**: Streamlit + Plotly UI with region/site/date filters, KPI summary tiles, daily trend charts, congestion heatmap, worst-site tables, alarm explorer with CSV export, and one-click weekly report downloads.
- **Automated Weekly Reports (`src/report.py`)**: Outputs both Markdown and 2-page PDF reports (with embedded Matplotlib charts), week-over-week comparisons, month-to-date worsening-site flags, and rule-based engineering recommendations.

For a plain-English walkthrough of the pipeline, see [docs/HOW_IT_WORKS.md](docs/HOW_IT_WORKS.md).

---

## Project Structure

```text
telecom-analyzer/
├── docs/
│   └── HOW_IT_WORKS.md       # Plain-English data flow walkthrough
├── reports/
│   └── weekly_report_*.md    # Generated weekly Markdown reports (PDFs gitignored)
├── src/
│   ├── generate_data.py      # Step 1: Synthetic KPI dataset generator
│   ├── analysis.py           # Step 2: Daily/hourly aggregations, rankings, congestion
│   ├── alerts.py             # Step 3: Threshold, Z-score, IsolationForest, and outage alerts
│   └── report.py             # Step 5: Weekly Markdown + PDF report generator
├── app.py                    # Step 4: Interactive Streamlit + Plotly dashboard
├── requirements.txt
├── .gitignore
└── README.md
```

---

## Quick Start

```bash
# 1. Install dependencies (Python 3.11+)
pip install -r requirements.txt

# 2. Generate synthetic KPI data (creates data/kpi_data.csv)
python src/generate_data.py

# 3. Launch the interactive Streamlit dashboard
streamlit run app.py

# 4. Generate the weekly Markdown + PDF report
python src/report.py
```

### Additional CLI Commands

```bash
# Print pandas analysis tables to the terminal
python src/analysis.py

# Print alarm summary counts and top alarmed sites
python src/alerts.py

# Generate a weekly report for a specific start date (YYYY-MM-DD)
python src/report.py --week 2026-11-17
```

---

## Screenshots

### KPI Trends (`Trends` Tab)
Daily average Call Drop Rate (%) by region, clearly exposing the Nov 18 outage spike in South (`SITE_18`) and the steady upward degradation in West (`SITE_04`).

![Daily KPI Trends by Region](docs/screenshots/trends.png)

### Congestion Heatmap (`Congestion` Tab)
Hour-of-day vs. date heatmap of PRB Utilization (%), showing recurring evening peak congestion (6–10 pm) and weekend afternoon load shifts.

![PRB Utilization Congestion Heatmap](docs/screenshots/congestion.png)

### Alarms per Site (`Alarms` Tab)
Stacked alarm counts by severity (`Critical`, `Major`, `Warning`) showing the four faulty sites (`SITE_23`, `SITE_04`, `SITE_11`, `SITE_18`) standing out above healthy sites.

![Alarms per Site Bar Chart](docs/screenshots/alarms.png)

---

## KPI Glossary (Plain English)

| KPI Column | Meaning | Healthy vs. Problem Sign |
|---|---|---|
| `call_drop_rate_pct` | Percentage of voice/data sessions that disconnect unexpectedly. | Lower is better (< 1% healthy; > 2% Major, > 4% Critical). |
| `latency_ms` | Round-trip network delay in milliseconds. | Lower is better (~15–35 ms healthy; > 80 ms Major, > 150 ms Critical). |
| `throughput_mbps` | Download speed experienced by users in megabits per second. | Higher is better (~50–90 Mbps healthy; < 20 Mbps Major, < 10 Mbps Critical). |
| `packet_loss_pct` | Percentage of data packets lost in transit before reaching the destination. | Lower is better (< 0.5% healthy; > 1% Major, > 3% Critical). |
| `rsrp_dbm` | **Reference Signal Received Power** (radio signal strength in dBm). Measured in negative numbers; closer to `0` is stronger. | Stronger is better (`-85` to `-70 dBm` good; `< -100 dBm` Major, `< -110 dBm` Critical). |
| `prb_utilization_pct` | **Physical Resource Block Utilization** — percentage of available radio spectrum capacity currently in use (`0–100%`). | Moderate is healthy; `> 70%` paired with `latency_ms > 40` indicates congestion. |
