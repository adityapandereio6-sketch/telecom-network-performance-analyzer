# Weekly Network Performance Report (2026-11-17 to 2026-11-23)

## 1. Executive Summary
Between 2026-11-17 and 2026-11-23, the mobile network across 25 cell sites recorded 899 total alarms (231 Critical). Network-wide average call drop rate was 1.2% (+40.3% vs. prior week), latency averaged 32.47 ms (+4.1%), and download throughput averaged 65.42 Mbps (-0.4%). Peak-hour congestion affected 25 of 25 sites (concentrated during 18:00-21:59). Site SITE_23 accounted for the highest alarm volume, and worsening trends above month-to-date baselines (>50%) were flagged at SITE_18 (Call Drop Rate (%) +175.3% vs. month-to-date avg), SITE_04 (Call Drop Rate (%) +63.2% vs. month-to-date avg), SITE_18 (Latency (ms) +58.5% vs. month-to-date avg).

## 2. Network KPI Summary (This Week vs. Previous Week)
| KPI | Previous Week | This Week | Change |
| --- | --- | --- | --- |
| Call Drop Rate (%) | 0.85 | 1.2 | +40.3% |
| Latency (ms) | 31.18 | 32.47 | +4.1% |
| Throughput (Mbps) | 65.65 | 65.42 | -0.4% |
| Packet Loss (%) | 0.35 | 0.65 | +88.2% |
| RSRP (dBm) | -83.48 | -83.57 | -0.10 dB |
| PRB Utilization (%) | 44.13 | 44.05 | -0.2% |

## 3. Top 5 Worst Sites by KPI
### Highest Call Drop Rate (%)
| site_id | region | call_drop_rate_pct |
| --- | --- | --- |
| SITE_18 | South | 7.76 |
| SITE_04 | West | 3.76 |
| SITE_23 | East | 3.16 |
| SITE_12 | West | 0.74 |
| SITE_16 | West | 0.73 |

### Highest Latency (ms)
| site_id | region | latency_ms |
| --- | --- | --- |
| SITE_18 | South | 63.4 |
| SITE_11 | East | 48.0 |
| SITE_02 | South | 31.81 |
| SITE_16 | West | 31.62 |
| SITE_20 | West | 31.54 |

### Highest Packet Loss (%)
| site_id | region | packet_loss_pct |
| --- | --- | --- |
| SITE_18 | South | 7.42 |
| SITE_04 | West | 1.39 |
| SITE_11 | East | 0.79 |
| SITE_12 | West | 0.33 |
| SITE_01 | North | 0.32 |

### Lowest Throughput (Mbps)
| site_id | region | throughput_mbps |
| --- | --- | --- |
| SITE_23 | East | 32.22 |
| SITE_04 | West | 60.21 |
| SITE_08 | West | 61.85 |
| SITE_11 | East | 62.11 |
| SITE_18 | South | 63.08 |

### Weakest Signal - Lowest RSRP (dBm)
| site_id | region | rsrp_dbm |
| --- | --- | --- |
| SITE_23 | East | -109.21 |
| SITE_13 | North | -87.89 |
| SITE_08 | West | -87.45 |
| SITE_24 | West | -87.32 |
| SITE_18 | South | -87.0 |

## 4. Congestion Summary (PRB > 70% & Latency > 40 ms)
- **Sites Affected**: 25 of 25 sites
- **Total Congested Site-Hours**: 662
- **Congested Hours of Day**: 18:00, 19:00, 20:00, 21:00
- **Scope**: Congestion is **network-wide** — all 25 sites were affected (22–28 congested hours per site; 10 sites tied at 28 hours).

## 5. Alarm Summary
### By Severity
| Severity | Count |
| --- | --- |
| Major | 594 |
| Critical | 231 |
| Warning | 74 |

### By Alert Type
| Alert Type | Count |
| --- | --- |
| threshold | 784 |
| anomaly | 98 |
| outage | 17 |

## 6. Key Issues
- `SITE_23` generated **348** alarms (70 Critical), primarily driven by `rsrp_dbm`.
- `SITE_04` generated **334** alarms (59 Critical), primarily driven by `call_drop_rate_pct`.
- `SITE_18` generated **111** alarms (61 Critical), primarily driven by `latency_ms`.
- `SITE_11` generated **93** alarms (41 Critical), primarily driven by `multivariate_iforest`.
- **Trend vs. Month Average**: `SITE_18` is worsening — weekly Call Drop Rate (%) is **7.76** vs. **2.82** month-to-date (**+175.3%**).
- **Trend vs. Month Average**: `SITE_04` is worsening — weekly Call Drop Rate (%) is **3.76** vs. **2.3** month-to-date (**+63.2%**).
- **Trend vs. Month Average**: `SITE_18` is worsening — weekly Latency (ms) is **63.4** vs. **40.0** month-to-date (**+58.5%**).
- `SITE_04` (West) had **5 recurring critical windows** totaling **49 hours** (continuous (all hours)).
- `SITE_11` (East) had **6 recurring critical windows** totaling **23 hours** (around 18:00-21:59).
- `SITE_23` (East) had **5 recurring critical windows** totaling **20 hours** (varied hours (most often ~19:00)).
- `SITE_18` (South) had **1 outage** totaling **12 hours** (varied hours (most often ~06:00)).
- Evening peak congestion (18:00-21:59) was **network-wide** across all 25 sites (22–28h per site).

## 7. Automated Recommendations
- **Weak Signal Coverage (SITE_23)**: Average RSRP is below -100 dBm — check antenna tilt/coverage and inspect RF obstructions.
- **High Call Drop Rate (SITE_04, SITE_18, SITE_23)**: Weekly drop rate exceeds 2% — inspect for interference or handover problems.
- **Evening Peak Congestion (25 sites affected during 18:00-21:59)**: High PRB utilization (>70%) paired with elevated latency (>40 ms) — consider capacity expansion.
- **Service Outage (SITE_18)**: Complete service loss detected for 3+ consecutive hours — check backhaul/power and radio unit health immediately.
- **Recurring Critical Windows (SITE_04, SITE_11, SITE_23)**: Sustained critical KPI thresholds reached — check backhaul/power stability and site-level hardware/RF alarms.
- **Elevated Latency (SITE_11, SITE_18)**: Weekly average latency exceeds 40 ms — audit backhaul link utilization and QoS routing.

---
*Generated from synthetic telecom KPI data by `src/report.py`.*