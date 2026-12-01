# Weekly Network Performance Report (2026-11-24 to 2026-11-30)

## 1. Executive Summary
Between 2026-11-24 and 2026-11-30, the mobile network across 25 cell sites recorded 820 total alarms (272 Critical). Network-wide average call drop rate was 0.98% (-18.3% vs. prior week), latency averaged 31.13 ms (-4.1%), and download throughput averaged 65.66 Mbps (+0.4%). Peak-hour congestion affected 25 of 25 sites (concentrated during 18:00-21:59). Site SITE_04 accounted for the highest alarm volume, and worsening trends above month-to-date baselines (>50%) were flagged at SITE_04 (Call Drop Rate (%) +78.0% vs. month-to-date avg).

## 2. Network KPI Summary (This Week vs. Previous Week)
| KPI | Previous Week | This Week | Change |
| --- | --- | --- | --- |
| Call Drop Rate (%) | 1.2 | 0.98 | -18.3% |
| Latency (ms) | 32.47 | 31.13 | -4.1% |
| Throughput (Mbps) | 65.42 | 65.66 | +0.4% |
| Packet Loss (%) | 0.65 | 0.39 | -40.8% |
| RSRP (dBm) | -83.57 | -83.4 | +0.17 dB |
| PRB Utilization (%) | 44.05 | 44.02 | -0.1% |

> **Note:** Previous week (2026-11-17 to 2026-11-23) includes a major service outage at SITE_18 (12h total, 2026-11-18 06:00:00 to 2026-11-18 17:00:00), which inflates prior-week call drop rate and packet loss and distorts week-over-week percentage improvements.

## 3. Top 5 Worst Sites by KPI
### Highest Call Drop Rate (%)
| site_id | region | call_drop_rate_pct |
| --- | --- | --- |
| SITE_04 | West | 5.37 |
| SITE_23 | East | 3.2 |
| SITE_02 | South | 0.74 |
| SITE_12 | West | 0.72 |
| SITE_01 | North | 0.72 |

### Highest Latency (ms)
| site_id | region | latency_ms |
| --- | --- | --- |
| SITE_11 | East | 47.35 |
| SITE_02 | South | 31.86 |
| SITE_20 | West | 31.74 |
| SITE_12 | West | 31.72 |
| SITE_16 | West | 31.58 |

### Highest Packet Loss (%)
| site_id | region | packet_loss_pct |
| --- | --- | --- |
| SITE_04 | West | 1.95 |
| SITE_11 | East | 0.73 |
| SITE_20 | West | 0.34 |
| SITE_02 | South | 0.33 |
| SITE_16 | West | 0.33 |

### Lowest Throughput (Mbps)
| site_id | region | throughput_mbps |
| --- | --- | --- |
| SITE_23 | East | 32.4 |
| SITE_04 | West | 60.38 |
| SITE_08 | West | 61.75 |
| SITE_11 | East | 62.23 |
| SITE_02 | South | 62.63 |

### Weakest Signal - Lowest RSRP (dBm)
| site_id | region | rsrp_dbm |
| --- | --- | --- |
| SITE_23 | East | -109.07 |
| SITE_13 | North | -87.85 |
| SITE_08 | West | -87.17 |
| SITE_24 | West | -87.14 |
| SITE_19 | East | -86.8 |

## 4. Congestion Summary (PRB > 70% & Latency > 40 ms)
- **Sites Affected**: 25 of 25 sites
- **Total Congested Site-Hours**: 652
- **Congested Hours of Day**: 18:00, 19:00, 20:00, 21:00
- **Scope**: Congestion is **network-wide** — all 25 sites were affected (21–28 congested hours per site; 9 sites tied at 28 hours).

## 5. Alarm Summary
### By Severity
| Severity | Count |
| --- | --- |
| Major | 473 |
| Critical | 272 |
| Warning | 75 |

### By Alert Type
| Alert Type | Count |
| --- | --- |
| threshold | 734 |
| anomaly | 75 |
| outage | 11 |

## 6. Key Issues
- `SITE_04` generated **372** alarms (168 Critical), primarily driven by `call_drop_rate_pct`.
- `SITE_23` generated **347** alarms (75 Critical), primarily driven by `call_drop_rate_pct`.
- `SITE_11` generated **90** alarms (29 Critical), primarily driven by `multivariate_iforest`.
- `SITE_21` generated **2** alarms (0 Critical), primarily driven by `throughput_mbps`.
- **Trend vs. Month Average**: `SITE_04` is worsening — weekly Call Drop Rate (%) is **5.37** vs. **3.02** month-to-date (**+78.0%**).
- `SITE_04` (West) was **continuously in critical state for the whole week (168 hours)**.
- `SITE_23` (East) had **7 recurring critical windows** totaling **24 hours** (varied hours (most often ~20:00)).
- `SITE_11` (East) had **4 recurring critical windows** totaling **15 hours** (around 18:00-21:59).
- Evening peak congestion (18:00-21:59) was **network-wide** across all 25 sites (21–28h per site).

## 7. Automated Recommendations
- **Weak Signal Coverage (SITE_23)**: Average RSRP is below -100 dBm — check antenna tilt/coverage and inspect RF obstructions.
- **High Call Drop Rate (SITE_04, SITE_23)**: Weekly drop rate exceeds 2% — inspect for interference or handover problems.
- **Evening Peak Congestion (25 sites affected during 18:00-21:59)**: High PRB utilization (>70%) paired with elevated latency (>40 ms) — consider capacity expansion.
- **Recurring Critical Windows (SITE_04, SITE_11, SITE_23)**: Sustained critical KPI thresholds reached — check backhaul/power stability and site-level hardware/RF alarms.
- **Elevated Latency (SITE_11)**: Weekly average latency exceeds 40 ms — audit backhaul link utilization and QoS routing.

---
*Generated from synthetic telecom KPI data by `src/report.py`.*