"""DriftGuard API routes.

Defines all REST endpoints for the DriftGuard anomaly detection pipeline.
Routes handle request validation, orchestrator invocation, and response formatting.

Endpoints:
    POST /analyze       - Run full pipeline on sensor readings (JSON)
    POST /analyze/file  - Run full pipeline on a 3W CSV file
    POST /train         - Train the sentinel agent on normal data
    GET  /status        - Get system status
    GET  /health        - Health check
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from driftguard.shared.logging import get_logger

logger = get_logger(__name__)

router = APIRouter()


# =============================================================================
# Request/Response Models
# =============================================================================


class AnalyzeRequest(BaseModel):
    """Request body for the /analyze endpoint."""

    readings: list[dict[str, Any]] = Field(
        ..., description="List of sensor reading dictionaries"
    )
    time_window_hours: float = Field(
        default=24.0, description="Time window for compliance assessment (hours)"
    )


class AnalyzeFileRequest(BaseModel):
    """Request body for the /analyze/file endpoint."""

    file_path: str = Field(
        ..., description="Path to a 3W CSV file to analyze"
    )
    time_window_hours: float = Field(
        default=24.0, description="Time window for compliance assessment (hours)"
    )


class TrainRequest(BaseModel):
    """Request body for the /train endpoint."""

    data_path: str = Field(
        ..., description="Path to the directory containing normal operation CSV files"
    )
    max_files: int = Field(
        default=3, ge=1, le=20, description="Maximum number of files to load for training"
    )


class HealthResponse(BaseModel):
    """Response for the /health endpoint."""

    status: str = "healthy"
    version: str = "0.1.0"
    service: str = "DriftGuard"


class StatusResponse(BaseModel):
    """Response for the /status endpoint."""

    orchestrator: dict[str, Any]
    agents: dict[str, Any]


class PipelineResponse(BaseModel):
    """Response for pipeline execution endpoints."""

    success: bool
    state: str
    summary: dict[str, Any]
    anomaly_events: list[dict[str, Any]] = Field(default_factory=list)
    diagnoses: list[dict[str, Any]] = Field(default_factory=list)
    prescriptions: list[dict[str, Any]] = Field(default_factory=list)
    compliance_alerts: list[dict[str, Any]] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class TrainResponse(BaseModel):
    """Response for the /train endpoint."""

    success: bool
    message: str
    rows_trained: int = 0


# =============================================================================
# Endpoints
# =============================================================================


@router.get("/health", response_model=HealthResponse, tags=["System"])
async def health_check() -> HealthResponse:
    """Health check endpoint.

    Returns service status for load balancers and monitoring systems.
    """
    return HealthResponse()


@router.get("/status", response_model=StatusResponse, tags=["System"])
async def get_status(request: Request) -> StatusResponse:
    """Get the current system status.

    Returns the state of the orchestrator and all agents,
    including training status and pipeline run counts.
    """
    orchestrator = request.app.state.orchestrator
    status = orchestrator.get_status()
    return StatusResponse(
        orchestrator=status["orchestrator"],
        agents=status["agents"],
    )


@router.post("/analyze", response_model=PipelineResponse, tags=["Pipeline"])
async def analyze_readings(
    body: AnalyzeRequest, request: Request
) -> PipelineResponse:
    """Run the full anomaly detection pipeline on sensor readings.

    Accepts a JSON array of sensor readings and runs the complete
    DriftGuard pipeline: detection → triage → diagnosis → prescription →
    compliance check.

    The orchestrator must be trained before analysis can run.
    """
    orchestrator = request.app.state.orchestrator

    if not orchestrator.sentinel.is_trained:
        raise HTTPException(
            status_code=422,
            detail="Sentinel agent is not trained. Call POST /train first.",
        )

    # Convert JSON readings to DataFrame
    try:
        df = pd.DataFrame(body.readings)
        if "timestamp" in df.columns:
            df["timestamp"] = pd.to_datetime(df["timestamp"])
            df = df.set_index("timestamp")
        elif not isinstance(df.index, pd.DatetimeIndex):
            # Generate synthetic timestamps if none provided
            df.index = pd.date_range(
                start="2024-01-01", periods=len(df), freq="s"
            )
            df.index.name = "timestamp"
    except Exception as e:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to parse readings: {e}",
        )

    logger.info("analyze_request", rows=len(df), columns=list(df.columns))

    # Run the pipeline
    ctx = await orchestrator.run_pipeline(df)

    return PipelineResponse(
        success=ctx.state.value == "COMPLETE",
        state=ctx.state.value,
        summary=ctx.to_dict()["summary"],
        anomaly_events=[e.model_dump(mode="json") for e in ctx.anomaly_events],
        diagnoses=[d.model_dump(mode="json") for d in ctx.diagnoses],
        prescriptions=[p.model_dump(mode="json") for p in ctx.prescriptions],
        compliance_alerts=[a.model_dump(mode="json") for a in ctx.compliance_alerts],
        metadata=ctx.metadata,
    )


@router.post("/analyze/file", response_model=PipelineResponse, tags=["Pipeline"])
async def analyze_file(
    body: AnalyzeFileRequest, request: Request
) -> PipelineResponse:
    """Run the full pipeline on a 3W CSV file.

    Accepts a file path to a CSV file in 3W dataset format,
    loads the data, and runs the complete DriftGuard pipeline.
    """
    from driftguard.shared.data_loader import load_well_file

    orchestrator = request.app.state.orchestrator

    if not orchestrator.sentinel.is_trained:
        raise HTTPException(
            status_code=422,
            detail="Sentinel agent is not trained. Call POST /train first.",
        )

    # Load the file
    file_path = Path(body.file_path)
    if not file_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"File not found: {body.file_path}",
        )

    try:
        df = load_well_file(file_path)
    except (ValueError, FileNotFoundError) as e:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to load file: {e}",
        )

    logger.info("analyze_file_request", file=str(file_path), rows=len(df))

    # Run the pipeline
    ctx = await orchestrator.run_pipeline(df)

    return PipelineResponse(
        success=ctx.state.value == "COMPLETE",
        state=ctx.state.value,
        summary=ctx.to_dict()["summary"],
        anomaly_events=[e.model_dump(mode="json") for e in ctx.anomaly_events],
        diagnoses=[d.model_dump(mode="json") for d in ctx.diagnoses],
        prescriptions=[p.model_dump(mode="json") for p in ctx.prescriptions],
        compliance_alerts=[a.model_dump(mode="json") for a in ctx.compliance_alerts],
        metadata=ctx.metadata,
    )


@router.post("/train", response_model=TrainResponse, tags=["Pipeline"])
async def train_model(body: TrainRequest, request: Request) -> TrainResponse:
    """Train the sentinel agent on normal operation data.

    Accepts a path to a directory containing normal operation CSV files
    (typically the 3W dataset class 0 directory). Loads the data and
    trains the anomaly detection model.
    """
    from driftguard.shared.data_loader import load_event_type

    orchestrator = request.app.state.orchestrator

    data_path = Path(body.data_path)
    if not data_path.exists():
        raise HTTPException(
            status_code=404,
            detail=f"Data path not found: {body.data_path}",
        )

    try:
        # Load normal operation data (event type 0)
        normal_data = load_event_type(
            data_path=data_path.parent if data_path.name == "0" else data_path,
            event_type=0,
            max_files=body.max_files,
        )
    except (FileNotFoundError, ValueError) as e:
        raise HTTPException(
            status_code=400,
            detail=f"Failed to load training data: {e}",
        )

    logger.info("train_request", data_path=str(data_path), rows=len(normal_data))

    # Train the orchestrator (trains sentinel + sets diagnostician baseline)
    orchestrator.train(normal_data)

    return TrainResponse(
        success=True,
        message=f"Successfully trained on {len(normal_data)} normal operation samples",
        rows_trained=len(normal_data),
    )
