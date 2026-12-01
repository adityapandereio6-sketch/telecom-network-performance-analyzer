"""
Telecom Network Performance Analyzer - Streamlit Dashboard
==========================================================
Interactive dashboard built on top of src/analysis.py and src/alerts.py
to explore mobile network KPIs, congestion patterns, worst sites, and alarms.
"""

import pandas as pd
import plotly.express as px
import streamlit as st

from src.alerts import build_alarm_table
from src.analysis import (
    WORST_KPI_RULES,
    compute_daily_region_kpis,
    compute_daily_site_kpis,
    compute_hourly_pattern,
    find_congestion_hours,
    load_kpi_data,
    rank_worst_sites,
)
from src.report import generate_weekly_report

# Friendly display names for KPI columns
KPI_LABELS = {
    "call_drop_rate_pct": "Call Drop Rate (%)",
    "latency_ms": "Latency (ms)",
    "throughput_mbps": "Throughput (Mbps)",
    "packet_loss_pct": "Packet Loss (%)",
    "rsrp_dbm": "RSRP Signal (dBm)",
    "prb_utilization_pct": "PRB Utilization (%)",
}


@st.cache_data
def get_kpi_and_alarm_data() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Load KPI data and compute alarms once per session/cache."""
    df = load_kpi_data()
    alarms = build_alarm_table(df)
    return df, alarms


@st.cache_data
def get_weekly_report_files(_df: pd.DataFrame, _alarms: pd.DataFrame) -> tuple[str, bytes, str]:
    """Generate the latest full-week Markdown and PDF reports once and return download payloads."""
    md_path, pdf_path, md_text = generate_weekly_report(df=_df, alarms=_alarms)
    return md_path.name, pdf_path.read_bytes(), md_text


def render_sidebar_filters(df: pd.DataFrame) -> tuple[list[str], list[str], tuple]:
    """Render region, site, and date range filters in the sidebar."""
    st.sidebar.header("Filters")

    all_regions = sorted(df["region"].unique().tolist())
    selected_regions = st.sidebar.multiselect(
        "Region",
        options=all_regions,
        default=all_regions,
    )

    # Available sites depend on the selected regions
    region_sites = sorted(
        df.loc[df["region"].isin(selected_regions), "site_id"].unique().tolist()
    )
    selected_sites = st.sidebar.multiselect(
        "Cell Site",
        options=region_sites,
        default=region_sites,
    )

    min_date = df["timestamp"].dt.date.min()
    max_date = df["timestamp"].dt.date.max()
    date_selection = st.sidebar.date_input(
        "Date Range",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date,
    )

    # Handle partial selection while the user is picking a start/end date
    if isinstance(date_selection, tuple) and len(date_selection) == 2:
        start_date, end_date = date_selection
    elif isinstance(date_selection, tuple) and len(date_selection) == 1:
        start_date = end_date = date_selection[0]
    else:
        start_date = end_date = date_selection

    return selected_regions, selected_sites, (start_date, end_date)


def render_kpi_summary(filtered_df: pd.DataFrame, filtered_alarms: pd.DataFrame) -> None:
    """Display top-row summary metric tiles for the filtered selection."""
    col1, col2, col3, col4, col5 = st.columns(5)
    col1.metric("Avg Call Drop Rate", f"{filtered_df['call_drop_rate_pct'].mean():.2f}%")
    col2.metric("Avg Latency", f"{filtered_df['latency_ms'].mean():.1f} ms")
    col3.metric("Avg Throughput", f"{filtered_df['throughput_mbps'].mean():.1f} Mbps")
    col4.metric("Avg Packet Loss", f"{filtered_df['packet_loss_pct'].mean():.2f}%")
    col5.metric("Total Alarms", f"{len(filtered_alarms):,}")


def render_trends_tab(filtered_df: pd.DataFrame) -> None:
    """Render daily KPI trend line charts by region or by site."""
    col_kpi, col_group = st.columns([2, 1])
    selected_kpi = col_kpi.selectbox(
        "Select KPI",
        options=list(KPI_LABELS.keys()),
        format_func=lambda k: KPI_LABELS[k],
    )
    group_by = col_group.radio(
        "Group Lines By",
        options=["Region", "Site"],
        horizontal=True,
    )

    if group_by == "Region":
        daily_df = compute_daily_region_kpis(filtered_df)
        color_col = "region"
    else:
        daily_df = compute_daily_site_kpis(filtered_df)
        color_col = "site_id"

    fig = px.line(
        daily_df,
        x="date",
        y=selected_kpi,
        color=color_col,
        title=f"Daily Average {KPI_LABELS[selected_kpi]} by {group_by}",
        labels={"date": "Date", selected_kpi: KPI_LABELS[selected_kpi], color_col: group_by},
    )
    st.plotly_chart(fig, width="stretch")


def render_congestion_tab(filtered_df: pd.DataFrame) -> None:
    """Render PRB utilization heatmap (hour vs date) and hourly traffic bar chart."""
    heat_df = filtered_df.copy()
    heat_df["date"] = heat_df["timestamp"].dt.date
    heat_df["hour"] = heat_df["timestamp"].dt.hour

    prb_pivot = (
        heat_df.pivot_table(
            index="hour",
            columns="date",
            values="prb_utilization_pct",
            aggfunc="mean",
        )
        .sort_index()
        .round(1)
    )

    fig_heatmap = px.imshow(
        prb_pivot,
        origin="lower",
        aspect="auto",
        color_continuous_scale="YlOrRd",
        title="Average PRB Utilization (%) — Hour of Day vs. Date",
        labels={"x": "Date", "y": "Hour of Day", "color": "PRB Util (%)"},
    )
    st.plotly_chart(fig_heatmap, width="stretch")

    hourly_df = compute_hourly_pattern(filtered_df)
    fig_bar = px.bar(
        hourly_df,
        x="hour",
        y="prb_utilization_pct",
        color="latency_ms",
        color_continuous_scale="Blues",
        title="Hourly Traffic Pattern (Average PRB Utilization & Latency by Hour of Day)",
        labels={
            "hour": "Hour of Day (0-23)",
            "prb_utilization_pct": "Avg PRB Utilization (%)",
            "latency_ms": "Avg Latency (ms)",
        },
    )
    fig_bar.update_xaxes(dtick=1)
    st.plotly_chart(fig_bar, width="stretch")

    congestion_per_site, _ = find_congestion_hours(filtered_df)
    st.caption(
        f"Sites with highest peak congestion hours (PRB > 70% & Latency > 40 ms): "
        f"top site has {congestion_per_site['congestion_hours'].max()} congested hours."
    )


def render_worst_sites_tab(filtered_df: pd.DataFrame) -> None:
    """Display top 5 worst sites tables for each tracked KPI."""
    worst_by_kpi = rank_worst_sites(filtered_df, top_n=5)
    items = list(worst_by_kpi.items())

    for idx in range(0, len(items), 2):
        cols = st.columns(2)
        for col, (kpi, table) in zip(cols, items[idx : idx + 2]):
            with col:
                st.subheader(WORST_KPI_RULES[kpi]["label"])
                st.dataframe(table, hide_index=True, width="stretch")


def render_alarms_tab(filtered_alarms: pd.DataFrame) -> None:
    """Display alarm filters, alarms-per-site bar chart, alarm table, and CSV download."""
    if filtered_alarms.empty:
        st.info("No alarms match the current sidebar filters.")
        return

    col1, col2 = st.columns(2)
    severities = sorted(filtered_alarms["severity"].unique().tolist())
    alert_types = sorted(filtered_alarms["alert_type"].unique().tolist())

    selected_severities = col1.multiselect("Severity", options=severities, default=severities)
    selected_types = col2.multiselect("Alert Type", options=alert_types, default=alert_types)

    view_alarms = filtered_alarms[
        filtered_alarms["severity"].isin(selected_severities)
        & filtered_alarms["alert_type"].isin(selected_types)
    ]

    if view_alarms.empty:
        st.info("No alarms match the selected severity and alert type filters.")
        return

    site_alarm_counts = (
        view_alarms.groupby(["site_id", "severity"], as_index=False)
        .size()
        .rename(columns={"size": "alarm_count"})
    )
    fig_alarms = px.bar(
        site_alarm_counts,
        x="site_id",
        y="alarm_count",
        color="severity",
        title="Alarms per Site",
        labels={"site_id": "Cell Site", "alarm_count": "Alarm Count", "severity": "Severity"},
        color_discrete_map={"Critical": "#d62728", "Major": "#ff7f0e", "Warning": "#1f77b4"},
    )
    fig_alarms.update_xaxes(categoryorder="total descending")
    st.plotly_chart(fig_alarms, width="stretch")

    st.dataframe(view_alarms, hide_index=True, width="stretch")

    csv_bytes = view_alarms.to_csv(index=False).encode("utf-8")
    st.download_button(
        label="Download Filtered Alarms as CSV",
        data=csv_bytes,
        file_name="filtered_alarms.csv",
        mime="text/csv",
    )


def main() -> None:
    st.set_page_config(
        page_title="Telecom Network Performance Analyzer",
        layout="wide",
    )
    st.title("Telecom Network Performance Analyzer")
    st.markdown(
        "Monitor 25 cell sites across 4 regions: explore daily KPI trends, "
        "evening peak congestion, worst-performing sites, and automated network alarms."
    )

    df, alarms = get_kpi_and_alarm_data()
    selected_regions, selected_sites, (start_date, end_date) = render_sidebar_filters(df)

    st.sidebar.divider()
    st.sidebar.subheader("Weekly Report")
    md_filename, pdf_bytes, md_text = get_weekly_report_files(df, alarms)
    pdf_filename = md_filename.replace(".md", ".pdf")
    st.sidebar.download_button(
        label="Download Report (Markdown)",
        data=md_text.encode("utf-8"),
        file_name=md_filename,
        mime="text/markdown",
    )
    st.sidebar.download_button(
        label="Download Report (PDF)",
        data=pdf_bytes,
        file_name=pdf_filename,
        mime="application/pdf",
    )

    # Filter both KPI and alarm tables consistently
    kpi_mask = (
        df["region"].isin(selected_regions)
        & df["site_id"].isin(selected_sites)
        & (df["timestamp"].dt.date >= start_date)
        & (df["timestamp"].dt.date <= end_date)
    )
    filtered_df = df.loc[kpi_mask]

    alarm_mask = (
        alarms["region"].isin(selected_regions)
        & alarms["site_id"].isin(selected_sites)
        & (alarms["timestamp"].dt.date >= start_date)
        & (alarms["timestamp"].dt.date <= end_date)
    )
    filtered_alarms = alarms.loc[alarm_mask]

    if filtered_df.empty:
        st.warning("No data matches your selected filters. Please adjust the sidebar filters.")
        return

    render_kpi_summary(filtered_df, filtered_alarms)
    st.divider()

    tab_trends, tab_congestion, tab_worst, tab_alarms = st.tabs(
        ["Trends", "Congestion", "Worst sites", "Alarms"]
    )
    with tab_trends:
        render_trends_tab(filtered_df)
    with tab_congestion:
        render_congestion_tab(filtered_df)
    with tab_worst:
        render_worst_sites_tab(filtered_df)
    with tab_alarms:
        render_alarms_tab(filtered_alarms)


if __name__ == "__main__":
    main()
