"""DriftGuard Dashboard Reusable UI Components.

Provides styled, production-quality UI components for the Streamlit dashboard
including headers, metric cards, pipeline progress trackers, and data tables.
"""

from __future__ import annotations

from typing import Any, Optional

import pandas as pd
import streamlit as st

from dashboard.logger import LogEntry, LogLevel


# =============================================================================
# Color Constants
# =============================================================================

COLORS = {
    "primary": "#0EA5E9",
    "accent": "#F59E0B",
    "success": "#10B981",
    "danger": "#EF4444",
    "muted": "#64748B",
    "bg_dark": "#0F172A",
    "bg_card": "#1E293B",
    "text": "#F1F5F9",
    "border": "#334155",
}

LOG_LEVEL_COLORS = {
    LogLevel.INFO: COLORS["primary"],
    LogLevel.WARNING: COLORS["accent"],
    LogLevel.ERROR: COLORS["danger"],
    LogLevel.SUCCESS: COLORS["success"],
}

PIPELINE_STAGES = [
    ("🔍", "Detection"),
    ("⚖️", "Triage"),
    ("🔬", "Diagnosis"),
    ("💊", "Prescription"),
    ("📋", "Compliance"),
]


# =============================================================================
# Header Component
# =============================================================================


def render_header() -> None:
    """Render the DriftGuard application header with branding."""
    st.markdown(
        """
        <div class="dg-header">
            <div class="dg-header-content">
                <div class="dg-header-title">
                    <span class="dg-header-icon">🛡️</span>
                    <h1>DriftGuard</h1>
                </div>
                <p class="dg-header-subtitle">Agentic AI Pipeline for Industrial Anomaly Detection</p>
            </div>
            <div class="dg-header-badge">
                <span class="dg-status-dot"></span>
                <span>System Online</span>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


# =============================================================================
# Metric Card Component
# =============================================================================


def render_metric_card(title: str, value: Any, delta: Optional[str] = None, color: str = "primary") -> str:
    """Render a styled metric card.

    Args:
        title: Card title label.
        value: Main metric value to display.
        delta: Optional delta/subtitle text below value.
        color: Color key from COLORS dict for left border accent.

    Returns:
        HTML string for the metric card.
    """
    accent = COLORS.get(color, COLORS["primary"])
    delta_html = f'<p class="dg-metric-delta">{delta}</p>' if delta else ""

    return f"""
    <div class="dg-metric-card" style="border-left: 4px solid {accent};">
        <p class="dg-metric-title">{title}</p>
        <p class="dg-metric-value" style="color: {accent};">{value}</p>
        {delta_html}
    </div>
    """


def render_metric_row(metrics: list[tuple[str, Any, Optional[str], str]]) -> None:
    """Render a row of metric cards.

    Args:
        metrics: List of (title, value, delta, color) tuples.
    """
    cols = st.columns(len(metrics))
    for col, (title, value, delta, color) in zip(cols, metrics):
        with col:
            st.markdown(render_metric_card(title, value, delta, color), unsafe_allow_html=True)


# =============================================================================
# Log Entry Component
# =============================================================================


def render_log_entry(entry: LogEntry) -> str:
    """Format a single log entry as styled HTML.

    Args:
        entry: LogEntry instance to render.

    Returns:
        HTML string for the log line.
    """
    color = LOG_LEVEL_COLORS.get(entry.level, COLORS["muted"])
    return (
        f'<div class="dg-log-entry">'
        f'<span class="dg-log-time">[{entry.timestamp}]</span> '
        f'<span class="dg-log-level" style="color:{color};">[{entry.level.value:8s}]</span> '
        f'<span class="dg-log-agent">[{entry.agent:14s}]</span> '
        f'<span class="dg-log-msg">{entry.message}</span>'
        f'</div>'
    )


def render_log_panel(logs: list[LogEntry]) -> None:
    """Render the full process log panel with auto-scroll.

    Args:
        logs: List of all log entries to display.
    """
    if not logs:
        st.info("No log entries yet. Run the pipeline to see activity.")
        return

    log_html = "\n".join(render_log_entry(entry) for entry in logs)
    st.markdown(
        f"""
        <div class="dg-log-container" id="dg-log-panel">
            {log_html}
        </div>
        <script>
            var logPanel = document.getElementById('dg-log-panel');
            if (logPanel) logPanel.scrollTop = logPanel.scrollHeight;
        </script>
        """,
        unsafe_allow_html=True,
    )


# =============================================================================
# Pipeline Progress Tracker
# =============================================================================


def render_pipeline_progress(current_stage: int, stages: Optional[list[tuple[str, str]]] = None) -> None:
    """Render a visual pipeline progress tracker.

    Args:
        current_stage: Zero-based index of the current/completed stage.
                       Use -1 for idle (no stages active),
                       use len(stages) for all complete.
        stages: Optional list of (icon, label) tuples. Defaults to PIPELINE_STAGES.
    """
    if stages is None:
        stages = PIPELINE_STAGES

    stage_html_parts = []
    for i, (icon, label) in enumerate(stages):
        if i < current_stage:
            status_class = "dg-stage-complete"
            status_icon = "✅"
        elif i == current_stage:
            status_class = "dg-stage-active"
            status_icon = "⏳"
        else:
            status_class = "dg-stage-pending"
            status_icon = "⬜"

        stage_html_parts.append(
            f'<div class="dg-stage {status_class}">'
            f'<div class="dg-stage-icon">{status_icon}</div>'
            f'<div class="dg-stage-label">{icon} {label}</div>'
            f'</div>'
        )

        # Add connector between stages
        if i < len(stages) - 1:
            connector_class = "dg-connector-active" if i < current_stage else "dg-connector-pending"
            stage_html_parts.append(f'<div class="dg-stage-connector {connector_class}"></div>')

    stages_html = "\n".join(stage_html_parts)
    st.markdown(
        f"""
        <div class="dg-pipeline-tracker">
            {stages_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


# =============================================================================
# Severity Chart Component
# =============================================================================


def render_severity_chart(events: list[Any]) -> None:
    """Render a severity distribution bar chart.

    Args:
        events: List of AnomalyEvent objects with .severity attribute.
    """
    if not events:
        st.info("No anomaly events to display.")
        return

    severity_counts = {"NOISE": 0, "WATCH": 0, "ACT": 0, "CRITICAL": 0}
    for event in events:
        sev = event.severity.value if hasattr(event.severity, "value") else str(event.severity)
        if sev in severity_counts:
            severity_counts[sev] += 1

    df = pd.DataFrame(
        {"Severity": list(severity_counts.keys()), "Count": list(severity_counts.values())}
    )

    severity_colors = {"NOISE": COLORS["muted"], "WATCH": COLORS["primary"], "ACT": COLORS["accent"], "CRITICAL": COLORS["danger"]}

    # Build HTML bar chart
    max_count = max(severity_counts.values()) if max(severity_counts.values()) > 0 else 1
    bars_html = ""
    for sev, count in severity_counts.items():
        pct = (count / max_count) * 100
        color = severity_colors.get(sev, COLORS["muted"])
        bars_html += f"""
        <div class="dg-bar-row">
            <span class="dg-bar-label">{sev}</span>
            <div class="dg-bar-track">
                <div class="dg-bar-fill" style="width:{pct}%; background:{color};"></div>
            </div>
            <span class="dg-bar-count">{count}</span>
        </div>
        """

    st.markdown(
        f'<div class="dg-chart-container">{bars_html}</div>',
        unsafe_allow_html=True,
    )


# =============================================================================
# Actions Table Component
# =============================================================================


def render_actions_table(prescriptions: list[Any]) -> None:
    """Render a formatted prescriptions/actions table.

    Args:
        prescriptions: List of Prescription objects.
    """
    if not prescriptions:
        st.info("No prescriptions generated.")
        return

    rows = []
    for i, prescription in enumerate(prescriptions, 1):
        risk = prescription.risk_level if hasattr(prescription, "risk_level") else "unknown"
        approval = "✅ Yes" if getattr(prescription, "requires_human_approval", False) else "❌ No"
        cost = f"${prescription.estimated_cost:,.0f}" if getattr(prescription, "estimated_cost", None) else "N/A"
        num_actions = len(prescription.actions) if hasattr(prescription, "actions") else 0

        rows.append({
            "#": i,
            "Risk Level": risk.upper(),
            "Actions": num_actions,
            "Est. Cost": cost,
            "Human Approval": approval,
        })

    df = pd.DataFrame(rows)
    st.dataframe(
        df,
        use_container_width=True,
        hide_index=True,
        column_config={
            "#": st.column_config.NumberColumn(width="small"),
            "Risk Level": st.column_config.TextColumn(width="medium"),
            "Actions": st.column_config.NumberColumn(width="small"),
            "Est. Cost": st.column_config.TextColumn(width="medium"),
            "Human Approval": st.column_config.TextColumn(width="medium"),
        },
    )

    # Expandable detail for each prescription
    for i, prescription in enumerate(prescriptions, 1):
        if hasattr(prescription, "actions") and prescription.actions:
            with st.expander(f"📝 Prescription #{i} — Actions Detail"):
                action_rows = []
                for action in prescription.actions:
                    action_rows.append({
                        "Priority": getattr(action, "priority", "-"),
                        "Type": getattr(action, "action_type", "-"),
                        "Description": getattr(action, "description", "-"),
                    })
                st.dataframe(pd.DataFrame(action_rows), use_container_width=True, hide_index=True)


# =============================================================================
# Diagnoses Table Component
# =============================================================================


def render_diagnoses_table(diagnoses: list[Any]) -> None:
    """Render a formatted diagnoses table showing top causes.

    Args:
        diagnoses: List of Diagnosis objects.
    """
    if not diagnoses:
        st.info("No diagnoses available.")
        return

    rows = []
    for diag in diagnoses:
        rows.append({
            "Probable Cause": getattr(diag, "probable_cause", "Unknown"),
            "Confidence": f"{getattr(diag, 'confidence', 0):.0%}",
            "Urgency": getattr(diag, "recommended_urgency", "N/A"),
            "Key Sensors": ", ".join(getattr(diag, "contributing_sensors", [])),
        })

    df = pd.DataFrame(rows)
    st.dataframe(df, use_container_width=True, hide_index=True)


# =============================================================================
# Compliance Status Component
# =============================================================================


def render_compliance_status(alerts: list[Any]) -> None:
    """Render a compliance status card.

    Args:
        alerts: List of ComplianceAlert objects.
    """
    if not alerts:
        st.markdown(
            f"""
            <div class="dg-compliance-card dg-compliance-pass">
                <div class="dg-compliance-icon">✅</div>
                <div class="dg-compliance-text">
                    <h4>All Clear</h4>
                    <p>No compliance violations detected.</p>
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )
        return

    violations = [a for a in alerts if getattr(a, "violation", False)]
    warnings = [a for a in alerts if not getattr(a, "violation", False)]

    if violations:
        status_class = "dg-compliance-fail"
        icon = "🚨"
        title = f"{len(violations)} Violation(s) Detected"
        subtitle = "Immediate attention required"
    else:
        status_class = "dg-compliance-warn"
        icon = "⚠️"
        title = f"{len(warnings)} Alert(s)"
        subtitle = "Monitoring thresholds approached"

    st.markdown(
        f"""
        <div class="dg-compliance-card {status_class}">
            <div class="dg-compliance-icon">{icon}</div>
            <div class="dg-compliance-text">
                <h4>{title}</h4>
                <p>{subtitle}</p>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    # Detail table
    if alerts:
        rows = []
        for alert in alerts:
            rows.append({
                "Metric": getattr(alert, "metric", "Unknown"),
                "Current": f"{getattr(alert, 'current_value', 0):.2f}",
                "Threshold": f"{getattr(alert, 'threshold', 0):.2f}",
                "Status": "🔴 Violation" if getattr(alert, "violation", False) else "🟡 Warning",
                "Reference": getattr(alert, "report_reference", "N/A") or "N/A",
            })
        st.dataframe(pd.DataFrame(rows), use_container_width=True, hide_index=True)
