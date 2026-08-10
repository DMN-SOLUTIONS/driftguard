"""DriftGuard Dashboard — Main Streamlit Application.

Professional industrial monitoring dashboard for the DriftGuard
agentic AI pipeline. Provides real-time pipeline execution,
sensor data visualization, and process logging.

Run with:
    streamlit run dashboard/app.py
"""

from __future__ import annotations

import logging as _logging
import os
import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import streamlit as st

# ---------------------------------------------------------------------------
# Suppress agent logging BEFORE any driftguard imports
# ---------------------------------------------------------------------------
os.environ.setdefault("DRIFTGUARD_LOG_LEVEL", "CRITICAL")
_logging.getLogger("").setLevel(_logging.CRITICAL)
_logging.getLogger("driftguard").setLevel(_logging.CRITICAL)

# ---------------------------------------------------------------------------
# Path setup: ensure driftguard package is importable
# ---------------------------------------------------------------------------
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))
if str(_PROJECT_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT.parent))

# Dashboard modules (use relative path since we run from project root)
sys.path.insert(0, str(_PROJECT_ROOT))

# Suppress structlog before importing driftguard
import structlog  # noqa: E402
structlog.configure(wrapper_class=structlog.make_filtering_bound_logger(_logging.CRITICAL))

# Import driftguard modules at top level (avoids re-import segfaults on reruns)
from driftguard.orchestrator.orchestrator import DriftGuardOrchestrator  # noqa: E402
from driftguard.orchestrator.state import PipelineState, PipelineContext  # noqa: E402
from driftguard.shared.schemas.events import Severity  # noqa: E402

from dashboard.logger import ProcessLogger  # noqa: E402
from dashboard.components import (  # noqa: E402
    COLORS,
    PIPELINE_STAGES,
    render_actions_table,
    render_compliance_status,
    render_diagnoses_table,
    render_header,
    render_log_panel,
    render_metric_row,
    render_pipeline_progress,
    render_severity_chart,
)

# ---------------------------------------------------------------------------
# Page Configuration
# ---------------------------------------------------------------------------
st.set_page_config(
    page_title="DriftGuard",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="expanded",
)

# ---------------------------------------------------------------------------
# Custom CSS Injection
# ---------------------------------------------------------------------------
st.markdown(
    """
    <style>
    /* ===== Global ===== */
    .stApp {
        font-family: 'Inter', -apple-system, BlinkMacSystemFont, sans-serif;
    }

    /* ===== Header ===== */
    .dg-header {
        display: flex;
        justify-content: space-between;
        align-items: center;
        padding: 1.2rem 1.5rem;
        margin-bottom: 1.5rem;
        background: linear-gradient(135deg, #0F172A 0%, #1E293B 100%);
        border: 1px solid #334155;
        border-radius: 12px;
        box-shadow: 0 4px 20px rgba(0,0,0,0.3);
    }
    .dg-header-content { flex: 1; }
    .dg-header-title {
        display: flex;
        align-items: center;
        gap: 0.75rem;
    }
    .dg-header-title h1 {
        margin: 0;
        font-size: 1.8rem;
        font-weight: 700;
        background: linear-gradient(90deg, #0EA5E9, #38BDF8);
        -webkit-background-clip: text;
        -webkit-text-fill-color: transparent;
    }
    .dg-header-icon { font-size: 2rem; }
    .dg-header-subtitle {
        margin: 0.25rem 0 0 0;
        color: #94A3B8;
        font-size: 0.9rem;
    }
    .dg-header-badge {
        display: flex;
        align-items: center;
        gap: 0.5rem;
        padding: 0.4rem 1rem;
        background: rgba(16, 185, 129, 0.1);
        border: 1px solid rgba(16, 185, 129, 0.3);
        border-radius: 20px;
        color: #10B981;
        font-size: 0.8rem;
        font-weight: 500;
    }
    .dg-status-dot {
        width: 8px;
        height: 8px;
        border-radius: 50%;
        background: #10B981;
        animation: pulse 2s infinite;
    }
    @keyframes pulse {
        0%, 100% { opacity: 1; }
        50% { opacity: 0.5; }
    }

    /* ===== Metric Cards ===== */
    .dg-metric-card {
        background: #1E293B;
        border: 1px solid #334155;
        border-radius: 10px;
        padding: 1.2rem;
        box-shadow: 0 2px 10px rgba(0,0,0,0.2);
        transition: transform 0.2s ease;
    }
    .dg-metric-card:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 15px rgba(0,0,0,0.3);
    }
    .dg-metric-title {
        margin: 0;
        font-size: 0.8rem;
        font-weight: 500;
        color: #94A3B8;
        text-transform: uppercase;
        letter-spacing: 0.05em;
    }
    .dg-metric-value {
        margin: 0.4rem 0 0 0;
        font-size: 2rem;
        font-weight: 700;
    }
    .dg-metric-delta {
        margin: 0.2rem 0 0 0;
        font-size: 0.75rem;
        color: #64748B;
    }

    /* ===== Pipeline Tracker ===== */
    .dg-pipeline-tracker {
        display: flex;
        align-items: center;
        justify-content: center;
        padding: 1.5rem;
        margin: 1rem 0;
        background: #1E293B;
        border: 1px solid #334155;
        border-radius: 12px;
    }
    .dg-stage {
        display: flex;
        flex-direction: column;
        align-items: center;
        gap: 0.4rem;
        min-width: 80px;
    }
    .dg-stage-icon { font-size: 1.5rem; }
    .dg-stage-label {
        font-size: 0.75rem;
        color: #94A3B8;
        text-align: center;
        font-weight: 500;
    }
    .dg-stage-complete .dg-stage-label { color: #10B981; }
    .dg-stage-active .dg-stage-label { color: #0EA5E9; font-weight: 700; }
    .dg-stage-connector {
        width: 40px;
        height: 3px;
        border-radius: 2px;
        margin: 0 0.3rem;
        margin-bottom: 1.2rem;
    }
    .dg-connector-active { background: #10B981; }
    .dg-connector-pending { background: #334155; }

    /* ===== Log Panel ===== */
    .dg-log-container {
        background: #0F172A;
        border: 1px solid #1E293B;
        border-radius: 8px;
        padding: 1rem;
        max-height: 500px;
        overflow-y: auto;
        font-family: 'JetBrains Mono', 'Fira Code', monospace;
        font-size: 0.78rem;
        line-height: 1.6;
    }
    .dg-log-entry {
        padding: 2px 0;
        border-bottom: 1px solid rgba(51, 65, 85, 0.3);
    }
    .dg-log-time { color: #64748B; }
    .dg-log-level { font-weight: 600; }
    .dg-log-agent { color: #94A3B8; }
    .dg-log-msg { color: #E2E8F0; }

    /* ===== Bar Chart ===== */
    .dg-chart-container { padding: 0.5rem 0; }
    .dg-bar-row {
        display: flex;
        align-items: center;
        margin: 0.5rem 0;
        gap: 0.75rem;
    }
    .dg-bar-label {
        width: 70px;
        font-size: 0.8rem;
        font-weight: 600;
        color: #CBD5E1;
    }
    .dg-bar-track {
        flex: 1;
        height: 24px;
        background: #1E293B;
        border-radius: 6px;
        overflow: hidden;
    }
    .dg-bar-fill {
        height: 100%;
        border-radius: 6px;
        transition: width 0.5s ease;
    }
    .dg-bar-count {
        width: 30px;
        text-align: right;
        font-size: 0.85rem;
        font-weight: 700;
        color: #E2E8F0;
    }

    /* ===== Compliance Card ===== */
    .dg-compliance-card {
        display: flex;
        align-items: center;
        gap: 1rem;
        padding: 1.2rem;
        border-radius: 10px;
        margin: 0.5rem 0;
    }
    .dg-compliance-pass {
        background: rgba(16, 185, 129, 0.08);
        border: 1px solid rgba(16, 185, 129, 0.3);
    }
    .dg-compliance-warn {
        background: rgba(245, 158, 11, 0.08);
        border: 1px solid rgba(245, 158, 11, 0.3);
    }
    .dg-compliance-fail {
        background: rgba(239, 68, 68, 0.08);
        border: 1px solid rgba(239, 68, 68, 0.3);
    }
    .dg-compliance-icon { font-size: 2rem; }
    .dg-compliance-text h4 { margin: 0; color: #F1F5F9; }
    .dg-compliance-text p { margin: 0.2rem 0 0 0; color: #94A3B8; font-size: 0.85rem; }

    /* ===== Tables ===== */
    .stDataFrame {
        border: 1px solid #334155 !important;
        border-radius: 8px !important;
    }

    /* ===== Sidebar ===== */
    [data-testid="stSidebar"] {
        background: #0F172A;
        border-right: 1px solid #1E293B;
    }
    [data-testid="stSidebar"] .stButton > button {
        width: 100%;
        background: linear-gradient(135deg, #0EA5E9, #0284C7);
        color: white;
        border: none;
        padding: 0.75rem 1.5rem;
        font-size: 1rem;
        font-weight: 600;
        border-radius: 8px;
        cursor: pointer;
        transition: all 0.2s ease;
    }
    [data-testid="stSidebar"] .stButton > button:hover {
        transform: translateY(-1px);
        box-shadow: 0 4px 12px rgba(14, 165, 233, 0.4);
    }

    /* ===== Section titles ===== */
    .dg-section-title {
        font-size: 1.1rem;
        font-weight: 600;
        color: #E2E8F0;
        margin: 1.5rem 0 0.75rem 0;
        padding-bottom: 0.5rem;
        border-bottom: 1px solid #334155;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ---------------------------------------------------------------------------
# Data Loading (safe pattern for Python 3.13)
# ---------------------------------------------------------------------------

SENSOR_COLS = ["p_pdg", "p_tpt", "t_tpt", "p_mon_ckp", "t_jus_ckp", "p_jus_ckgl", "t_jus_ckgl", "qgl"]

COL_MAP = {
    "P-PDG": "p_pdg",
    "P-TPT": "p_tpt",
    "T-TPT": "t_tpt",
    "P-MON-CKP": "p_mon_ckp",
    "T-JUS-CKP": "t_jus_ckp",
    "P-JUS-CKGL": "p_jus_ckgl",
    "T-JUS-CKGL": "t_jus_ckgl",
    "QGL": "qgl",
}

SENSOR_LABELS = {
    "p_pdg": "P-PDG (Pressure at PDG)",
    "p_tpt": "P-TPT (Pressure at TPT)",
    "t_tpt": "T-TPT (Temperature at TPT)",
    "p_mon_ckp": "P-MON-CKP (Upstream Choke Pressure)",
    "t_jus_ckp": "T-JUS-CKP (Downstream Choke Temp)",
    "p_jus_ckgl": "P-JUS-CKGL (Gas-Lift Choke Pressure)",
    "t_jus_ckgl": "T-JUS-CKGL (Gas-Lift Choke Temp)",
    "qgl": "QGL (Gas-Lift Flow Rate)",
}


def load_csv_safe(uploaded_file_or_path) -> pd.DataFrame:
    """Load CSV data safely without pd.to_datetime (avoids Python 3.13 segfault).

    Renames columns to snake_case, keeps only sensor + class columns,
    and fills missing values via forward/backward fill.
    """
    df = pd.read_csv(uploaded_file_or_path)
    rename_map = {k: v for k, v in COL_MAP.items() if k in df.columns}
    df = df.rename(columns=rename_map)
    sensor_cols = [c for c in COL_MAP.values() if c in df.columns]
    extra = [c for c in ["class"] if c in df.columns]
    df = df[sensor_cols + extra].ffill().bfill().fillna(0.0)
    df.index.name = "timestamp"
    return df


# ---------------------------------------------------------------------------
# Session State Initialization
# ---------------------------------------------------------------------------

def init_session_state() -> None:
    """Initialize all session state keys with defaults."""
    defaults = {
        "pipeline_results": None,
        "pipeline_stage": -1,
        "data_loaded": False,
        "df": None,
        "pipeline_running": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


init_session_state()
logger = ProcessLogger()


# ---------------------------------------------------------------------------
# Sample Data Discovery
# ---------------------------------------------------------------------------

SAMPLES_DIR = _PROJECT_ROOT.parent / "input-data" / "Samples CSV Test  Data"
DATASET_DIR = _PROJECT_ROOT.parent / "input-data" / "3w_dataset"

# Docker fallback: data mounted at /app/input-data
if not DATASET_DIR.exists():
    _DOCKER_DATA = Path("/app/input-data")
    if _DOCKER_DATA.exists():
        SAMPLES_DIR = _DOCKER_DATA / "Samples CSV Test  Data"
        DATASET_DIR = _DOCKER_DATA / "3w_dataset"


def get_sample_files() -> dict[str, Path]:
    """Discover available sample CSV files."""
    samples: dict[str, Path] = {}

    # Add 3W dataset files (these have enough rows)
    if DATASET_DIR.exists():
        # Normal operation file
        normal_dir = DATASET_DIR / "0"
        if normal_dir.exists():
            normal_files = sorted(normal_dir.glob("WELL-*.csv"))
            if normal_files:
                samples["Normal Operation (WELL-00001)"] = normal_files[0]

        # Abnormal event files
        event_labels = {
            "1": "Abrupt BSW Increase",
            "2": "DHSV Closure",
            "5": "Rapid Productivity Loss",
            "8": "Hydrate Formation",
        }
        for evt_id, label in event_labels.items():
            evt_dir = DATASET_DIR / evt_id
            if evt_dir.exists():
                well_files = sorted(evt_dir.glob("WELL-*.csv"))
                if not well_files:
                    well_files = sorted(evt_dir.glob("DRAWN_*.csv"))
                if well_files:
                    samples[f"{label} (Event {evt_id})"] = well_files[0]

    # Also add the small sample files (with warning in name)
    if SAMPLES_DIR.exists():
        for f in sorted(SAMPLES_DIR.glob("*.csv")):
            label = f.stem.replace("_", " ").title() + " (⚠️ small file)"
            samples[label] = f

    return samples


# ---------------------------------------------------------------------------
# Sidebar
# ---------------------------------------------------------------------------

render_header()

# Show logo in sidebar
import base64

_logo_path = _PROJECT_ROOT / "assets" / "dmn_solutions_logo.png"
if not _logo_path.exists():
    _logo_path = Path("/app/assets/dmn_solutions_logo.png")
if _logo_path.exists():
    with open(_logo_path, "rb") as f:
        _logo_b64 = base64.b64encode(f.read()).decode()
    st.sidebar.markdown(
        f'<div style="text-align:center;padding:0.5rem 0 1rem 0;">'
        f'<a href="https://www.dmnsolutions.com.au/services" target="_blank">'
        f'<img src="data:image/png;base64,{_logo_b64}" style="max-width:180px;cursor:pointer;"/>'
        f'</a>'
        f'</div>',
        unsafe_allow_html=True,
    )

st.sidebar.markdown("### 🛡️ DriftGuard Control Panel")

# Theme toggle
if "dark_mode" not in st.session_state:
    st.session_state["dark_mode"] = True

dark_mode = st.sidebar.toggle("🌙 Dark Mode", value=st.session_state["dark_mode"], key="dark_mode_toggle")
st.session_state["dark_mode"] = dark_mode

# Inject light mode overrides if dark mode is off
if not dark_mode:
    st.markdown(
        """
        <style>
        .stApp { background-color: #F8FAFC !important; color: #1E293B !important; }
        .dg-header { background: linear-gradient(135deg, #F1F5F9 0%, #E2E8F0 100%) !important; border-color: #CBD5E1 !important; box-shadow: 0 4px 20px rgba(0,0,0,0.05) !important; }
        .dg-header-title h1 { background: linear-gradient(90deg, #0369A1, #0EA5E9) !important; -webkit-background-clip: text !important; -webkit-text-fill-color: transparent !important; }
        .dg-header-subtitle { color: #64748B !important; }
        .dg-metric-card { background: #FFFFFF !important; border-color: #E2E8F0 !important; box-shadow: 0 2px 10px rgba(0,0,0,0.05) !important; }
        .dg-metric-title { color: #64748B !important; }
        .dg-metric-value { color: #1E293B !important; }
        .dg-metric-delta { color: #94A3B8 !important; }
        .dg-section-title { color: #1E293B !important; border-color: #E2E8F0 !important; }
        [data-testid="stSidebar"] { background: #F1F5F9 !important; border-right-color: #E2E8F0 !important; }
        [data-testid="stSidebar"] .stButton > button { background: linear-gradient(135deg, #0EA5E9, #0284C7) !important; }
        </style>
        """,
        unsafe_allow_html=True,
    )
st.sidebar.markdown("---")

# Data source selection
st.sidebar.markdown("#### 📂 Data Source")
sample_files = get_sample_files()
data_options = ["Upload your own"] + list(sample_files.keys())
data_choice = st.sidebar.selectbox("Select data source", data_options, index=0, key="data_source_select")

# Clear previous results if data source changed
if "last_data_choice" not in st.session_state:
    st.session_state["last_data_choice"] = data_choice
elif st.session_state["last_data_choice"] != data_choice:
    st.session_state["last_data_choice"] = data_choice
    st.session_state["pipeline_results"] = None
    st.session_state["pipeline_stage"] = -1
    st.session_state["df"] = None

uploaded_file = None
if data_choice == "Upload your own":
    uploaded_file = st.sidebar.file_uploader(
        "Upload CSV file",
        type=["csv"],
        help="Upload a Petrobras 3W dataset CSV file",
        key="file_uploader",
    )

st.sidebar.markdown("---")

# Settings
st.sidebar.markdown("#### ⚙️ Settings")
confidence_threshold = st.sidebar.slider(
    "Confidence Threshold",
    min_value=0.3,
    max_value=0.99,
    value=0.7,
    step=0.05,
    help="Minimum confidence to trigger anomaly alerts",
)
max_rows = st.sidebar.slider(
    "Max Rows to Process",
    min_value=100,
    max_value=10000,
    value=2000,
    step=100,
    help="Limit input data for faster processing",
)

st.sidebar.markdown("---")

# Run button
run_pipeline = st.sidebar.button("🚀 Run Pipeline", use_container_width=True)

# Live Activity Monitor in sidebar
st.sidebar.markdown("---")
st.sidebar.markdown("#### 📡 Activity Monitor")

_sidebar_logs = logger.get_logs()
if _sidebar_logs:
    # Show last 10 log entries with color coding
    _log_html_parts = []
    _level_colors = {
        "INFO": "#0EA5E9",
        "SUCCESS": "#10B981",
        "WARNING": "#F59E0B",
        "ERROR": "#EF4444",
    }
    for entry in _sidebar_logs[-10:]:
        _color = _level_colors.get(entry.level, "#94A3B8")
        _icon = {"INFO": "ℹ️", "SUCCESS": "✅", "WARNING": "⚠️", "ERROR": "❌"}.get(entry.level, "•")
        _time = entry.timestamp.split(" ")[-1] if " " in entry.timestamp else entry.timestamp
        _log_html_parts.append(
            f'<div style="padding:3px 0;border-bottom:1px solid #1E293B;font-size:0.72rem;line-height:1.4;">'
            f'<span style="color:#64748B;">{_time}</span> '
            f'{_icon} '
            f'<span style="color:{_color};font-weight:600;">[{entry.agent}]</span> '
            f'<span style="color:#CBD5E1;">{entry.message}</span>'
            f'</div>'
        )
    _log_html = (
        '<div style="background:#0F172A;border:1px solid #1E293B;border-radius:8px;'
        'padding:8px;max-height:300px;overflow-y:auto;font-family:monospace;">'
        + "".join(_log_html_parts)
        + '</div>'
    )
    st.sidebar.markdown(_log_html, unsafe_allow_html=True)
    st.sidebar.caption(f"📝 {len(_sidebar_logs)} entries total")
else:
    st.sidebar.markdown(
        '<div style="background:#0F172A;border:1px solid #1E293B;border-radius:8px;'
        'padding:16px;text-align:center;font-size:0.8rem;color:#64748B;">'
        'No activity yet. Click <b>Run Pipeline</b> to begin.'
        '</div>',
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Pipeline Execution
# ---------------------------------------------------------------------------


def execute_pipeline() -> None:
    """Execute the full DriftGuard pipeline with progress tracking."""
    # Determine data source
    if data_choice == "Upload your own":
        if uploaded_file is None:
            st.sidebar.error("⚠️ Please upload a CSV file first.")
            return
        data_source = uploaded_file
        source_name = uploaded_file.name
    else:
        data_source = str(sample_files[data_choice])
        source_name = data_choice

    st.session_state["pipeline_running"] = True
    st.session_state["pipeline_stage"] = 0

    progress_bar = st.progress(0, text="Initializing pipeline...")

    try:
        # Stage 1: Load data
        logger.info("System", f"Loading data from: {source_name}")
        progress_bar.progress(10, text="Loading data...")

        df = load_csv_safe(data_source)

        # Check if we got valid sensor data
        available_sensors = [c for c in SENSOR_COLS if c in df.columns]
        if not available_sensors:
            logger.error("System", "No valid sensor columns found in file. Expected: P-PDG, P-TPT, T-TPT, etc.")
            st.error("❌ No valid sensor columns found. Please upload a 3W dataset CSV with columns like P-PDG, P-TPT, T-TPT, P-MON-CKP, T-JUS-CKP, P-JUS-CKGL, T-JUS-CKGL, QGL.")
            st.session_state["pipeline_running"] = False
            return

        if len(df) < 20:
            logger.error("System", f"File too small ({len(df)} rows). Need at least 20 rows for meaningful analysis.")
            st.error(f"❌ File has only {len(df)} rows. DriftGuard needs at least 20 rows (ideally 100+). Try a larger file from the 3W dataset.")
            st.session_state["pipeline_running"] = False
            return

        if len(df) > max_rows:
            df = df.head(max_rows)
            logger.info("System", f"Truncated to {max_rows} rows (max_rows setting)")

        st.session_state["df"] = df
        st.session_state["data_loaded"] = True
        logger.success("System", f"Loaded {len(df)} rows × {len(df.columns)} columns")
        logger.info("System", f"Sensors detected: {', '.join(available_sensors)}")
        st.session_state["pipeline_stage"] = 1

        # Stage 2: Split data
        progress_bar.progress(25, text="Splitting data...")
        logger.info("System", "Splitting data for training (first 70% as baseline)...")

        split_idx = int(len(df) * 0.7)
        train_df = df.iloc[:split_idx].copy()
        analysis_df = df.iloc[split_idx:].copy()

        # Remove 'class' column for pipeline input
        train_cols = [c for c in train_df.columns if c != "class"]
        train_data = train_df[train_cols]
        analysis_data = analysis_df[train_cols]

        if len(train_data) < 10:
            logger.error("System", f"Training set too small ({len(train_data)} rows). Upload a larger file.")
            st.error(f"❌ After 70/30 split, training set has only {len(train_data)} rows. Need at least 10. Upload a larger file.")
            st.session_state["pipeline_running"] = False
            return

        logger.info("System", f"Training set: {len(train_data)} rows | Analysis set: {len(analysis_data)} rows")

        # Stage 3: Train
        progress_bar.progress(40, text="Training Sentinel Agent...")
        logger.info("Sentinel", "Training anomaly detection model on baseline data...")
        st.session_state["pipeline_stage"] = 2

        # Initialize orchestrator
        config_obj = type("Config", (), {
            "data_path": "../input-data/3w_dataset",
            "confidence_threshold": confidence_threshold,
            "escalation_enabled": True,
            "log_level": "WARNING",
            "openai_api_key": None,
        })()

        orchestrator = DriftGuardOrchestrator(config=config_obj)
        orchestrator.train(train_data)

        logger.success("Sentinel", "Training complete — model ready")

        # Stage 4: Run pipeline
        progress_bar.progress(60, text="Running agentic pipeline...")
        logger.info("Orchestrator", "Running agentic pipeline on analysis data...")
        st.session_state["pipeline_stage"] = 3

        # Run pipeline synchronously (bypass async to avoid Streamlit conflicts)
        pipeline_ctx = PipelineContext(state=PipelineState.DETECTING)
        pipeline_ctx.started_at = datetime.now(tz=timezone.utc)

        # Stage: Detect
        anomaly_events = orchestrator.sentinel.analyze(analysis_data)
        pipeline_ctx.anomaly_events = anomaly_events

        # Stage: Diagnose (only escalatable)
        escalatable = [e for e in anomaly_events if e.severity in (Severity.ACT, Severity.CRITICAL)]
        diagnoses = []
        for event in escalatable[:50]:
            try:
                diag = orchestrator.diagnostician.diagnose(event)
                diagnoses.append(diag)
            except Exception:
                continue
        pipeline_ctx.diagnoses = diagnoses

        # Stage: Prescribe
        prescriptions = []
        for diag in diagnoses:
            try:
                presc = orchestrator.prescriptor.prescribe(diag)
                prescriptions.append(presc)
            except Exception:
                continue
        pipeline_ctx.prescriptions = prescriptions

        # Stage: Compliance
        try:
            alerts = orchestrator.compliance.assess(analysis_data)
            pipeline_ctx.compliance_alerts = alerts
        except Exception:
            pipeline_ctx.compliance_alerts = []

        pipeline_ctx.state = PipelineState.COMPLETE
        pipeline_ctx.completed_at = datetime.now(tz=timezone.utc)
        pipeline_ctx.metadata = {
            "input_rows": len(analysis_data),
            "escalation_needed": len(escalatable) > 0,
        }
        ctx = pipeline_ctx

        logger.success("Sentinel", f"Detection complete — {len(ctx.anomaly_events)} anomalies found")
        st.session_state["pipeline_stage"] = 4

        if ctx.diagnoses:
            logger.success("Diagnostician", f"Diagnosed {len(ctx.diagnoses)} root causes")
        else:
            logger.info("Diagnostician", "No escalatable anomalies — diagnosis skipped")

        if ctx.prescriptions:
            logger.success("Prescriptor", f"Generated {len(ctx.prescriptions)} prescriptions")
        else:
            logger.info("Prescriptor", "No prescriptions needed")

        # Stage 5: Compliance
        progress_bar.progress(85, text="Checking compliance...")
        logger.info("Compliance", "Assessing regulatory compliance...")

        violations = [a for a in ctx.compliance_alerts if a.violation]
        if violations:
            logger.warning("Compliance", f"⚠️ {len(violations)} compliance violation(s) detected!")
        else:
            logger.success("Compliance", "All compliance checks passed ✓")

        st.session_state["pipeline_stage"] = 5

        # Store results as simplified dict (avoid Pydantic serialization crash)
        results = {
            "state": ctx.state.value,
            "anomaly_events": [
                {
                    "severity": e.severity.value,
                    "confidence": e.confidence,
                    "anomaly_scores": e.anomaly_scores,
                }
                for e in ctx.anomaly_events
            ],
            "diagnoses": [
                {
                    "probable_cause": d.probable_cause,
                    "confidence": d.confidence,
                    "contributing_sensors": d.contributing_sensors,
                    "recommended_urgency": d.recommended_urgency,
                    "evidence": d.evidence[:3] if d.evidence else [],
                }
                for d in ctx.diagnoses
            ],
            "prescriptions": [
                {
                    "risk_level": p.risk_level,
                    "requires_human_approval": p.requires_human_approval,
                    "actions": [
                        {"description": a.description, "priority": a.priority, "action_type": a.action_type.value}
                        for a in p.actions[:5]
                    ],
                }
                for p in ctx.prescriptions
            ],
            "compliance_alerts": [
                {
                    "metric": a.metric,
                    "current_value": a.current_value,
                    "threshold": a.threshold,
                    "violation": a.violation,
                }
                for a in ctx.compliance_alerts
            ],
            "metadata": ctx.metadata,
        }
        st.session_state["pipeline_results"] = results
        progress_bar.progress(100, text="Pipeline complete!")
        logger.success("Orchestrator", "Pipeline execution complete")

        # Also save to temp file as backup (survives container restarts)
        import json, tempfile
        _results_file = Path(tempfile.gettempdir()) / "driftguard_last_results.json"
        try:
            with open(_results_file, "w") as f:
                json.dump(results, f)
        except Exception:
            pass

        # Check escalation
        if ctx.metadata.get("escalation_needed"):
            reasons = ctx.metadata.get("escalation_reasons", [])
            for reason in reasons:
                logger.warning("Escalation", reason)

    except Exception as e:
        import traceback
        tb = traceback.format_exc()
        logger.error("System", f"Pipeline error: {str(e)}")
        logger.error("System", f"Traceback: {tb.splitlines()[-2] if len(tb.splitlines()) > 1 else tb}")
        st.error(f"❌ Pipeline execution failed: {str(e)}")
        with st.expander("🔍 Error Details", expanded=True):
            st.code(tb, language="python")
        progress_bar.progress(100, text="Pipeline failed!")

    finally:
        st.session_state["pipeline_running"] = False


if run_pipeline:
    execute_pipeline()


# ---------------------------------------------------------------------------
# Main Content Area — Tabs
# ---------------------------------------------------------------------------
# Results Summary (always visible above tabs)
# ---------------------------------------------------------------------------
_results = st.session_state.get("pipeline_results")

# If session state is empty, try loading from backup file
if _results is None:
    import json, tempfile
    _results_file = Path(tempfile.gettempdir()) / "driftguard_last_results.json"
    if _results_file.exists():
        try:
            with open(_results_file, "r") as f:
                _results = json.load(f)
            st.session_state["pipeline_results"] = _results
        except Exception:
            pass

if _results is not None:
    try:
        st.success(f"✅ **Pipeline Complete** — {len(_results['anomaly_events'])} anomalies | {len(_results['diagnoses'])} diagnoses | {len(_results['prescriptions'])} prescriptions")

        col1, col2, col3, col4 = st.columns(4)
        with col1:
            st.metric("🔍 Anomalies", len(_results["anomaly_events"]))
        with col2:
            st.metric("🩺 Diagnoses", len(_results["diagnoses"]))
        with col3:
            st.metric("💊 Prescriptions", len(_results["prescriptions"]))
        with col4:
            n_viol = sum(1 for a in _results["compliance_alerts"] if a["violation"])
            st.metric("📋 Compliance", "⚠️ Violations" if n_viol > 0 else "✅ OK")
    except Exception as _display_err:
        st.error(f"❌ Error displaying results: {_display_err}")

# ---------------------------------------------------------------------------

tab_pipeline, tab_sensors, tab_logs = st.tabs(["📊 Pipeline", "📈 Sensor Data", "📋 Process Log"])

# ===========================================================================
# TAB 1: Pipeline
# ===========================================================================
with tab_pipeline:
    # Pipeline progress tracker
    st.markdown('<p class="dg-section-title">Pipeline Progress</p>', unsafe_allow_html=True)
    render_pipeline_progress(st.session_state.get("pipeline_stage", -1))

    # Results section
    ctx = st.session_state.get("pipeline_results")
    if ctx is not None:
        try:
            st.markdown('<p class="dg-section-title">Results Summary</p>', unsafe_allow_html=True)

            # Debug info
            st.caption(f"Pipeline state: {ctx.get('state', 'unknown')} | Events: {len(ctx.get('anomaly_events', []))} | Diagnoses: {len(ctx.get('diagnoses', []))}")

            # Metric cards row
            n_anomalies = len(ctx["anomaly_events"])
            n_diagnoses = len(ctx["diagnoses"])
            n_prescriptions = len(ctx["prescriptions"])
            n_violations = sum(1 for a in ctx["compliance_alerts"] if a["violation"])
            compliance_status = "⚠️ Violations" if n_violations > 0 else "✅ Compliant"
            compliance_color = "danger" if n_violations > 0 else "success"

            render_metric_row([
                ("Anomalies Detected", n_anomalies, f"across {n_anomalies} events", "accent"),
                ("Diagnoses", n_diagnoses, f"{sum(1 for d in ctx['diagnoses'] if d['confidence'] > 0.7)} high-confidence", "primary"),
                ("Prescriptions", n_prescriptions, f"{sum(1 for p in ctx['prescriptions'] if p['requires_human_approval'])} need approval", "success"),
                ("Compliance", compliance_status, f"{n_violations} violation(s)", compliance_color),
            ])

            st.markdown("<br>", unsafe_allow_html=True)

            # Expandable agent results
            with st.expander("🔍 Sentinel Agent — Anomaly Detection", expanded=True):
                if ctx["anomaly_events"]:
                    col1, col2 = st.columns([2, 1])
                    with col1:
                        st.markdown("**Severity Distribution**")
                        sev_counts = {"NOISE": 0, "WATCH": 0, "ACT": 0, "CRITICAL": 0}
                        for e in ctx["anomaly_events"]:
                            sev = e["severity"]
                            if sev in sev_counts:
                                sev_counts[sev] += 1
                        total = sum(sev_counts.values()) or 1
                        severity_icons = {"NOISE": "⚪", "WATCH": "🔵", "ACT": "🟠", "CRITICAL": "🔴"}
                        for sev, count in sev_counts.items():
                            pct = count / total
                            icon = severity_icons.get(sev, "•")
                            c1, c2, c3 = st.columns([1, 4, 1])
                            with c1:
                                st.markdown(f"**{icon} {sev}**")
                            with c2:
                                st.progress(pct if pct > 0 else 0.0)
                            with c3:
                                st.markdown(f"**{count}**")
                    with col2:
                        st.markdown("**Summary**")
                        st.metric("Critical", sev_counts.get("CRITICAL", 0))
                        st.metric("Act", sev_counts.get("ACT", 0))
                        st.metric("Watch", sev_counts.get("WATCH", 0))
                        st.metric("Noise", sev_counts.get("NOISE", 0))
                else:
                    st.success("No anomalies detected in the analysis window.")

            with st.expander("🔬 Diagnostician Agent — Root Cause Analysis"):
                if ctx["diagnoses"]:
                    diag_data = []
                    for d in ctx["diagnoses"][:20]:
                        diag_data.append({
                            "Probable Cause": d["probable_cause"][:80],
                            "Confidence": f"{d['confidence']:.1%}",
                            "Key Sensors": ", ".join(d["contributing_sensors"][:3]),
                            "Urgency": d["recommended_urgency"],
                        })
                    st.dataframe(pd.DataFrame(diag_data), use_container_width=True, hide_index=True)
                else:
                    st.info("No diagnoses produced.")

            with st.expander("💊 Prescriptor Agent — Remediation Actions"):
                if ctx["prescriptions"]:
                    action_data = []
                    for p in ctx["prescriptions"][:10]:
                        for a in p["actions"][:3]:
                            action_data.append({
                                "Action": a["description"][:60],
                                "Priority": a["priority"],
                                "Type": a["action_type"],
                                "Risk": p["risk_level"],
                                "Approval": "✅ Required" if p["requires_human_approval"] else "—",
                            })
                    st.dataframe(pd.DataFrame(action_data), use_container_width=True, hide_index=True)
                else:
                    st.info("No prescriptions generated.")

            with st.expander("📋 Compliance Agent — Regulatory Status"):
                if ctx["compliance_alerts"]:
                    for alert in ctx["compliance_alerts"]:
                        status = "⚠️ VIOLATION" if alert["violation"] else "✅ COMPLIANT"
                        st.markdown(f"**{status}** — {alert['metric']}: {alert['current_value']:.4f} (threshold: {alert['threshold']:.4f})")
                else:
                    st.success("✅ No compliance alerts — all clear.")

        except Exception as _tab_err:
            st.error(f"❌ Error rendering results: {_tab_err}")
            import traceback
            st.code(traceback.format_exc())

    else:
        st.info(
            "👈 Select a data source and click **Run Pipeline** in the sidebar to begin analysis.",
            icon="ℹ️",
        )


# ===========================================================================
# TAB 2: Sensor Data
# ===========================================================================
with tab_sensors:
    df = st.session_state.get("df")

    if df is not None and not df.empty:
        st.markdown('<p class="dg-section-title">Sensor Readings Over Time</p>', unsafe_allow_html=True)

        # Determine available sensor columns
        available_sensors = [c for c in SENSOR_COLS if c in df.columns]

        # Interactive charts - 2 columns of 4 charts
        col1, col2 = st.columns(2)
        for i, sensor in enumerate(available_sensors):
            target_col = col1 if i % 2 == 0 else col2
            with target_col:
                label = SENSOR_LABELS.get(sensor, sensor)
                st.markdown(f"**{label}**")
                chart_df = pd.DataFrame({"index": range(len(df)), sensor: df[sensor].values})
                chart_df = chart_df.set_index("index")
                st.line_chart(chart_df, height=200, use_container_width=True)

        # Statistics table
        st.markdown('<p class="dg-section-title">Sensor Statistics</p>', unsafe_allow_html=True)

        stats_data = []
        for sensor in available_sensors:
            series = df[sensor]
            stats_data.append({
                "Sensor": SENSOR_LABELS.get(sensor, sensor),
                "Mean": f"{series.mean():.4f}",
                "Std Dev": f"{series.std():.4f}",
                "Min": f"{series.min():.4f}",
                "Max": f"{series.max():.4f}",
                "Median": f"{series.median():.4f}",
            })

        stats_df = pd.DataFrame(stats_data)
        st.dataframe(stats_df, use_container_width=True, hide_index=True)

        # Raw data preview
        st.markdown('<p class="dg-section-title">Raw Data Preview (first 100 rows)</p>', unsafe_allow_html=True)
        st.dataframe(df.head(100), use_container_width=True, height=400)

    else:
        st.info(
            "Load data by selecting a source in the sidebar and running the pipeline.",
            icon="📊",
        )


# ===========================================================================
# TAB 3: Process Log
# ===========================================================================
with tab_logs:
    st.markdown('<p class="dg-section-title">Process Execution Log</p>', unsafe_allow_html=True)

    # Control buttons
    log_col1, log_col2, log_col3 = st.columns([1, 1, 4])
    with log_col1:
        if st.button("🗑️ Clear Log", use_container_width=True):
            logger.clear()
            st.rerun()
    with log_col2:
        log_text = logger.export_logs()
        st.download_button(
            "📥 Download Log",
            data=log_text,
            file_name="driftguard_pipeline_log.txt",
            mime="text/plain",
            use_container_width=True,
        )

    st.markdown("<br>", unsafe_allow_html=True)

    # Render log panel
    logs = logger.get_logs()
    render_log_panel(logs)

    # Entry count
    if logs:
        st.caption(f"📝 {len(logs)} log entries | Last update: {logs[-1].timestamp}")
