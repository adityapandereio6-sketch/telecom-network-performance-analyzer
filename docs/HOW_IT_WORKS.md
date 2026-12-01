# How the Telecom Network Performance Analyzer Works

This project follows a simple five-stage pipeline—from generating realistic cell-site telemetry to visualizing trends and producing weekly executive reports.

```text
generate_data.py  ──▶  analysis.py  ──▶  alerts.py  ──▶  app.py (Dashboard)
                                                    └──▶  report.py (MD + PDF)
```

---

## 1. `src/generate_data.py` — Synthetic Telemetry Generation
Instead of connecting to a live mobile operator OSS/NMS system, this script simulates **25 cell sites (`SITE_01`–`SITE_25`) across 4 regions (`North`, `South`, `East`, `West`)** at **1-hour intervals for 30 days** (`18,000` rows total), saved to `data/kpi_data.csv`.

- **Normal behavior**: Models realistic daily traffic waves (quiet overnight hours, daytime load, and **evening peak congestion between 6:00 pm and 10:00 pm**) plus weekend traffic shifts.
- **Reproducibility**: Uses a fixed random seed (`RANDOM_SEED = 42`) so the exact same dataset is created every time.
- **Faulty sites**: Injects 4 realistic network problems so you can verify your analysis and alarms:
  - `SITE_04`: Gradually rising call drop rate across the month.
  - `SITE_11`: High latency and packet loss during evening peak hours (backhaul bottleneck).
  - `SITE_18`: Complete 12-hour outage window on Day 18.
  - `SITE_23`: Consistently weak radio signal (poor RSRP / coverage issue).

---

## 2. `src/analysis.py` — KPI Aggregation & Congestion Analysis
Loads `data/kpi_data.csv` with `pandas` and turns raw hourly rows into reusable summaries:
- **Daily trends**: Computes daily averages per cell site and per region.
- **Hourly profile**: Averages each KPI by hour of day (`0`–`23`) to expose the evening rush.
- **Worst-site rankings**: Finds the 5 worst sites per KPI (highest drop rate, latency, and packet loss; lowest throughput and weakest RSRP).
- **Congestion hours**: Counts hours where **both** `prb_utilization_pct > 70%` and `latency_ms > 40 ms`, showing when and where radio capacity is saturated.

---

## 3. `src/alerts.py` — Thresholds, Anomalies & Outages
Combines three layers of automated fault detection into one unified alarm table (`timestamp`, `site_id`, `region`, `kpi`, `value`, `severity`, `alert_type`):

1. **Static Thresholds (`threshold`)**: Flags each hour against `Major` and `Critical` telecom SLA limits (for example, Call Drop Rate `> 2%` Major, `> 4%` Critical).
2. **Anomaly Detection (`anomaly`)**:
   - **Per-site hourly Z-score**: Compares a site's metric at a given hour against its *own* 30-day baseline at that same hour of day (`|z| > 3`).
   - **IsolationForest (scikit-learn)**: Looks across all 6 KPIs together to catch unusual combinations of metrics.
3. **Outage Windows (`outage`)**: Groups **3 or more consecutive hours** of `Critical` threshold alerts at the same site into sustained fault windows.

---

## 4. `app.py` — Interactive Streamlit Dashboard
Imports functions directly from `analysis.py`, `alerts.py`, and `report.py` (with `@st.cache_data` so data and alarms load once):
- **Sidebar**: Filter by Region, Cell Site, and Date Range, or download the weekly Markdown/PDF report.
- **Top KPI Tiles**: Instant averages for Call Drop Rate, Latency, Throughput, Packet Loss, and Total Alarms.
- **Tabs**: Interactive Plotly charts for **Trends**, **Congestion** (hour × date heatmap + hourly bar chart), **Worst sites**, and **Alarms** (filterable + CSV export).

---

## 5. `src/report.py` — Weekly Markdown & PDF Reporting
Generates a management-ready weekly summary (`reports/weekly_report_<date>.md` and `.pdf`) comparing the target 7-day window against the prior week:
- Computes week-over-week KPI changes (showing dB difference for RSRP and flagging prior-week outages that distort percentages).
- Flags sites whose weekly drop rate or latency is **>50% above their own month-to-date average**.
- Distinguishes true **service outages** (complete traffic loss) from **recurring critical windows**, groups them per site, and generates plain-English engineering recommendations.
