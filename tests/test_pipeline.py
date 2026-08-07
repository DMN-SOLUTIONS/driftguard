"""Integration tests for the DriftGuard pipeline.

Tests the full orchestrator pipeline including sentinel detection,
diagnostician analysis, prescriptor recommendations, and compliance checks.

Requires the 3W dataset to be available at ../input-data/3w_dataset/
relative to the project root.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import pytest_asyncio

from driftguard.agents.diagnostician.agent import DiagnosticianAgent
from driftguard.agents.sentinel.agent import SentinelAgent
from driftguard.orchestrator.orchestrator import DriftGuardOrchestrator
from driftguard.orchestrator.state import PipelineState
from driftguard.shared.config import get_settings
from driftguard.shared.data_loader import load_well_file
from driftguard.shared.schemas.events import AnomalyEvent, Severity


# =============================================================================
# Constants
# =============================================================================

# Path to 3W dataset relative to the driftguard project root
_PROJECT_ROOT = Path(__file__).parent.parent
_DATASET_PATH = _PROJECT_ROOT / "input-data" / "3w_dataset"
_NORMAL_DIR = _DATASET_PATH / "0"
_ABNORMAL_DIR = _DATASET_PATH / "1"


# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def config():
    """Application configuration for tests."""
    return get_settings()


@pytest.fixture
def normal_data() -> pd.DataFrame:
    """Load normal operation data from the first 2 files in class 0.

    Falls back to synthetic data if the 3W dataset is not available.
    """
    if _NORMAL_DIR.exists():
        csv_files = sorted(_NORMAL_DIR.glob("*.csv"))[:2]
        if csv_files:
            frames = [load_well_file(f) for f in csv_files]
            return pd.concat(frames, axis=0)

    # Fallback: generate synthetic normal data
    np.random.seed(42)
    n_samples = 1000
    data = {
        "p_pdg": np.random.normal(250.0, 5.0, n_samples),
        "p_tpt": np.random.normal(200.0, 3.0, n_samples),
        "t_tpt": np.random.normal(60.0, 2.0, n_samples),
        "p_mon_ckp": np.random.normal(150.0, 4.0, n_samples),
        "t_jus_ckp": np.random.normal(55.0, 1.5, n_samples),
        "p_jus_ckgl": np.random.normal(100.0, 3.0, n_samples),
        "t_jus_ckgl": np.random.normal(45.0, 1.0, n_samples),
        "qgl": np.random.normal(5000.0, 200.0, n_samples),
    }
    df = pd.DataFrame(data, index=range(n_samples))
    df.index.name = "timestamp"
    return df


@pytest.fixture
def abnormal_data() -> pd.DataFrame:
    """Load abnormal data from the first file in class 1.

    Falls back to synthetic anomalous data if the 3W dataset is not available.
    """
    if _ABNORMAL_DIR.exists():
        csv_files = sorted(_ABNORMAL_DIR.glob("*.csv"))[:1]
        if csv_files:
            return load_well_file(csv_files[0])

    # Fallback: generate synthetic anomalous data
    np.random.seed(99)
    n_samples = 200
    data = {
        "p_pdg": np.random.normal(250.0, 5.0, n_samples),
        "p_tpt": np.random.normal(200.0, 3.0, n_samples),
        "t_tpt": np.random.normal(60.0, 2.0, n_samples),
        "p_mon_ckp": np.random.normal(150.0, 4.0, n_samples),
        "t_jus_ckp": np.random.normal(55.0, 1.5, n_samples),
        "p_jus_ckgl": np.random.normal(100.0, 3.0, n_samples),
        "t_jus_ckgl": np.random.normal(45.0, 1.0, n_samples),
        "qgl": np.random.normal(5000.0, 200.0, n_samples),
    }
    df = pd.DataFrame(data, index=range(n_samples))
    df.index.name = "timestamp"

    # Inject anomalies: sudden pressure drops and temperature spikes
    anomaly_indices = [30, 50, 80, 110, 150]
    for idx in anomaly_indices:
        df.iloc[idx, df.columns.get_loc("p_pdg")] = 100.0  # Severe pressure drop
        df.iloc[idx, df.columns.get_loc("t_tpt")] = 120.0  # Temperature spike
        df.iloc[idx, df.columns.get_loc("qgl")] = 15000.0  # Flow surge

    return df


@pytest.fixture
def trained_sentinel(config, normal_data) -> SentinelAgent:
    """A sentinel agent trained on normal data."""
    agent = SentinelAgent(config=config)
    agent.train(normal_data)
    return agent


@pytest.fixture
def trained_orchestrator(config, normal_data) -> DriftGuardOrchestrator:
    """A fully trained orchestrator."""
    orchestrator = DriftGuardOrchestrator(config=config)
    orchestrator.train(normal_data)
    return orchestrator


# =============================================================================
# Integration Tests
# =============================================================================


@pytest.mark.asyncio
async def test_full_pipeline(trained_orchestrator, abnormal_data):
    """Test the complete pipeline: detect → diagnose → prescribe → compliance.

    Verifies that the orchestrator correctly processes abnormal data through
    all pipeline stages and produces meaningful results.
    """
    # Run the full pipeline
    ctx = await trained_orchestrator.run_pipeline(abnormal_data)

    # Pipeline should complete successfully
    assert ctx.state == PipelineState.COMPLETE
    assert ctx.started_at is not None
    assert ctx.completed_at is not None
    assert ctx.completed_at > ctx.started_at

    # Should detect anomalies
    assert len(ctx.anomaly_events) > 0, "Expected at least one anomaly to be detected"

    # Check that anomaly events have valid structure
    for event in ctx.anomaly_events:
        assert isinstance(event, AnomalyEvent)
        assert event.severity in Severity
        assert 0.0 <= event.confidence <= 1.0
        assert event.sensor_readings is not None

    # If ACT/CRITICAL anomalies were found, we should have diagnoses
    escalatable = [
        e for e in ctx.anomaly_events
        if e.severity in (Severity.ACT, Severity.CRITICAL)
    ]
    if escalatable:
        assert len(ctx.diagnoses) > 0, "Expected diagnoses for ACT/CRITICAL events"
        assert len(ctx.prescriptions) > 0, "Expected prescriptions for diagnosed events"

        # Verify diagnosis quality
        for diag in ctx.diagnoses:
            assert diag.probable_cause
            assert 0.0 <= diag.confidence <= 1.0
            assert diag.recommended_urgency

        # Verify prescriptions have actions
        for presc in ctx.prescriptions:
            assert len(presc.actions) > 0
            assert presc.risk_level

    # Compliance check should always produce results (may be empty list)
    assert isinstance(ctx.compliance_alerts, list)

    # Metadata should be populated
    assert "input_rows" in ctx.metadata
    assert ctx.metadata["input_rows"] == len(abnormal_data)
    assert "escalation_needed" in ctx.metadata


@pytest.mark.asyncio
async def test_pipeline_with_empty_data(trained_orchestrator):
    """Test that pipeline raises ValueError on empty DataFrame."""
    with pytest.raises(ValueError, match="empty"):
        await trained_orchestrator.run_pipeline(pd.DataFrame())


@pytest.mark.asyncio
async def test_pipeline_status_transitions(trained_orchestrator, abnormal_data):
    """Test that the orchestrator reports correct state after pipeline run."""
    # Before pipeline
    status = trained_orchestrator.get_status()
    assert status["orchestrator"]["state"] == "IDLE"
    assert status["orchestrator"]["pipeline_runs"] == 0

    # After pipeline
    await trained_orchestrator.run_pipeline(abnormal_data)
    status = trained_orchestrator.get_status()
    assert status["orchestrator"]["state"] == "COMPLETE"
    assert status["orchestrator"]["pipeline_runs"] == 1


# =============================================================================
# Unit Tests
# =============================================================================


class TestSentinelDetectsAnomalies:
    """Unit tests for the Sentinel agent anomaly detection."""

    def test_sentinel_detects_anomalies(self, trained_sentinel, abnormal_data):
        """Test that the sentinel agent detects anomalies in abnormal data."""
        events = trained_sentinel.analyze(abnormal_data)

        # Should detect at least one anomaly
        assert len(events) > 0, "Sentinel should detect anomalies in abnormal data"

        # All events should be valid AnomalyEvent instances
        for event in events:
            assert isinstance(event, AnomalyEvent)
            assert event.severity in Severity
            assert event.confidence > 0.0

    def test_sentinel_returns_empty_for_normal(self, trained_sentinel, normal_data):
        """Test that sentinel produces few/no anomalies on normal data.

        Note: IsolationForest has a contamination parameter so it may flag
        some normal samples. We just verify it's a small fraction.
        """
        events = trained_sentinel.analyze(normal_data)

        # Should flag at most contamination% of normal data
        anomaly_rate = len(events) / len(normal_data)
        assert anomaly_rate < 0.15, f"Too many false positives: {anomaly_rate:.1%}"

    def test_sentinel_raises_if_untrained(self, config, abnormal_data):
        """Test that analyzing before training raises RuntimeError."""
        agent = SentinelAgent(config=config)
        with pytest.raises(RuntimeError):
            agent.analyze(abnormal_data)


class TestDiagnosticianProducesDiagnosis:
    """Unit tests for the Diagnostician agent."""

    def test_diagnostician_produces_diagnosis(self, config, trained_sentinel, abnormal_data):
        """Test that diagnostician produces valid diagnosis for an anomaly event."""
        # Get an anomaly event from sentinel
        events = trained_sentinel.analyze(abnormal_data)
        assert len(events) > 0, "Need at least one anomaly event"

        # Set up diagnostician with baseline
        diagnostician = DiagnosticianAgent(config=config)
        baseline_stats = {
            "p_pdg": {"mean": 250.0, "std": 5.0},
            "p_tpt": {"mean": 200.0, "std": 3.0},
            "t_tpt": {"mean": 60.0, "std": 2.0},
            "p_mon_ckp": {"mean": 150.0, "std": 4.0},
            "t_jus_ckp": {"mean": 55.0, "std": 1.5},
            "p_jus_ckgl": {"mean": 100.0, "std": 3.0},
            "t_jus_ckgl": {"mean": 45.0, "std": 1.0},
            "qgl": {"mean": 5000.0, "std": 200.0},
        }
        diagnostician.set_baseline(baseline_stats)

        # Diagnose the first event
        diagnosis = diagnostician.diagnose(events[0])

        # Verify diagnosis structure
        assert diagnosis.event_id == events[0].id
        assert diagnosis.probable_cause
        assert 0.0 <= diagnosis.confidence <= 1.0
        assert isinstance(diagnosis.contributing_sensors, list)
        assert isinstance(diagnosis.evidence, list)
        assert len(diagnosis.evidence) > 0
        assert diagnosis.recommended_urgency in (
            "immediate", "next_shift", "routine", "monitor"
        )

    def test_diagnostician_raises_without_baseline(self, config):
        """Test that diagnosing without baseline raises ValueError."""
        diagnostician = DiagnosticianAgent(config=config)
        # Create a minimal event
        from datetime import datetime, timezone
        from driftguard.shared.schemas.events import SensorReading

        event = AnomalyEvent(
            timestamp=datetime.now(tz=timezone.utc),
            severity=Severity.ACT,
            confidence=0.8,
            sensor_readings=SensorReading(
                timestamp=datetime.now(tz=timezone.utc),
                p_pdg=250.0, p_tpt=200.0, t_tpt=60.0,
                p_mon_ckp=150.0, t_jus_ckp=55.0,
                p_jus_ckgl=100.0, t_jus_ckgl=45.0, qgl=5000.0,
            ),
        )

        with pytest.raises(ValueError, match="[Bb]aseline"):
            diagnostician.diagnose(event)


# =============================================================================
# Orchestrator Unit Tests
# =============================================================================


class TestOrchestratorTraining:
    """Unit tests for orchestrator training."""

    def test_train_sets_sentinel_and_baseline(self, config, normal_data):
        """Test that training configures both sentinel and diagnostician."""
        orchestrator = DriftGuardOrchestrator(config=config)

        # Before training
        assert not orchestrator.sentinel.is_trained
        assert not orchestrator.diagnostician.baseline_stats

        # Train
        orchestrator.train(normal_data)

        # After training
        assert orchestrator.sentinel.is_trained
        assert len(orchestrator.diagnostician.baseline_stats) > 0

    def test_train_raises_on_empty_data(self, config):
        """Test that training with empty data raises ValueError."""
        orchestrator = DriftGuardOrchestrator(config=config)
        with pytest.raises(ValueError, match="empty"):
            orchestrator.train(pd.DataFrame())

    def test_get_status_returns_valid_structure(self, config):
        """Test that get_status returns expected keys."""
        orchestrator = DriftGuardOrchestrator(config=config)
        status = orchestrator.get_status()

        assert "orchestrator" in status
        assert "agents" in status
        assert "sentinel" in status["agents"]
        assert "diagnostician" in status["agents"]
        assert "prescriptor" in status["agents"]
        assert "compliance" in status["agents"]
        assert status["orchestrator"]["state"] == "IDLE"
