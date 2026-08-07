"""Data loader for the 3W dataset (Petrobras well event data).

Provides utilities to load, parse, and feature-engineer the 3W dataset
for use in anomaly detection pipelines.

The 3W dataset contains multivariate time series from oil wells with
8 sensor channels and labels indicating normal operation or one of
8 fault types.

Usage:
    from driftguard.shared.data_loader import load_sample_data, engineer_features

    data = load_sample_data(Path("../input-data/3w_dataset"))
    df = engineer_features(data["normal"])
"""

from __future__ import annotations

import logging
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

# =============================================================================
# Constants
# =============================================================================

COLUMN_MAP: dict[str, str] = {
    "P-PDG": "p_pdg",
    "P-TPT": "p_tpt",
    "T-TPT": "t_tpt",
    "P-MON-CKP": "p_mon_ckp",
    "T-JUS-CKP": "t_jus_ckp",
    "P-JUS-CKGL": "p_jus_ckgl",
    "T-JUS-CKGL": "t_jus_ckgl",
    "QGL": "qgl",
}
"""Mapping from 3W dataset CSV column names to Python-friendly snake_case names."""

SENSOR_COLUMNS: list[str] = list(COLUMN_MAP.values())
"""Ordered list of sensor column names after renaming."""

EVENT_TYPES: dict[int, str] = {
    0: "Normal Operation",
    1: "Abrupt Increase of BSW",
    2: "Spurious Closure of DHSV",
    3: "Severe Slugging",
    4: "Flow Instability",
    5: "Rapid Productivity Loss",
    6: "Quick Restriction in PCK",
    7: "Scaling in PCK",
    8: "Hydrate in Production Line",
}
"""Mapping from numeric event labels to human-readable descriptions."""


# =============================================================================
# Data Loading Functions
# =============================================================================


def load_well_file(path: Path) -> pd.DataFrame:
    """Load a single well CSV file from the 3W dataset.

    Parses the timestamp column as the DataFrame index, renames columns
    to Python-friendly names, and handles missing values.

    Args:
        path: Path to the CSV file.

    Returns:
        DataFrame with timestamp index and renamed sensor columns.

    Raises:
        FileNotFoundError: If the CSV file does not exist.
        ValueError: If the file cannot be parsed as valid 3W data.
    """
    if not path.exists():
        raise FileNotFoundError(f"Well file not found: {path}")

    try:
        df = pd.read_csv(path, index_col=0)
        # Attempt to parse the index as datetime if it looks like timestamps
        # Done separately from read_csv to avoid binary compatibility issues
        # in certain Python/numpy version combinations.
        try:
            df.index = pd.to_datetime(df.index, errors="coerce")
        except (ValueError, TypeError):
            pass  # Keep index as-is if it cannot be parsed
    except Exception as e:
        raise ValueError(f"Failed to parse well file {path}: {e}") from e

    # Rename columns if they match the expected 3W format
    rename_map = {k: v for k, v in COLUMN_MAP.items() if k in df.columns}
    if rename_map:
        df = df.rename(columns=rename_map)

    # Keep only sensor columns that exist in the data
    available_sensors = [col for col in SENSOR_COLUMNS if col in df.columns]
    extra_cols = [col for col in ["class"] if col in df.columns]
    df = df[available_sensors + extra_cols]

    # Handle NaN values: forward-fill then backward-fill for continuity
    nan_count = df.isna().sum().sum()
    if nan_count > 0:
        logger.debug("Filling %d NaN values in %s", nan_count, path.name)
        df = df.ffill().bfill()

    # Replace any remaining NaN (e.g., entirely empty columns) with 0
    df = df.fillna(0.0)

    # Ensure index is named consistently
    df.index.name = "timestamp"

    return df


def load_event_type(
    data_path: Path,
    event_type: int,
    max_files: int = 5,
) -> pd.DataFrame:
    """Load multiple well files for a specific event type.

    Scans the event type subdirectory and concatenates up to max_files
    into a single DataFrame.

    Args:
        data_path: Root path to the 3W dataset directory.
        event_type: Event type label (0-8).
        max_files: Maximum number of files to load (default 5).

    Returns:
        Concatenated DataFrame from multiple well files.

    Raises:
        FileNotFoundError: If the event type directory does not exist.
        ValueError: If event_type is not in the valid range 0-8.
    """
    if event_type not in EVENT_TYPES:
        raise ValueError(
            f"Invalid event_type {event_type}. Must be 0-8. "
            f"Valid types: {EVENT_TYPES}"
        )

    event_dir = data_path / str(event_type)
    if not event_dir.exists():
        raise FileNotFoundError(
            f"Event type directory not found: {event_dir}. "
            f"Ensure the 3W dataset is available at {data_path}"
        )

    csv_files = sorted(event_dir.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {event_dir}")

    files_to_load = csv_files[:max_files]
    logger.info(
        "Loading %d/%d files for event type %d (%s)",
        len(files_to_load),
        len(csv_files),
        event_type,
        EVENT_TYPES[event_type],
    )

    frames: list[pd.DataFrame] = []
    for file_path in files_to_load:
        try:
            df = load_well_file(file_path)
            frames.append(df)
        except (ValueError, FileNotFoundError) as e:
            logger.warning("Skipping file %s: %s", file_path.name, e)
            continue

    if not frames:
        raise ValueError(f"No valid data loaded for event type {event_type}")

    return pd.concat(frames, axis=0)


def load_sample_data(data_path: Path) -> dict[str, pd.DataFrame]:
    """Load a balanced sample of normal and abnormal data for testing.

    Loads a small subset from normal operation (type 0) and a selection
    of abnormal event types to provide a representative sample for
    model development and testing.

    Args:
        data_path: Root path to the 3W dataset directory.

    Returns:
        Dictionary with keys 'normal', 'abnormal', and individual event
        type names mapping to their respective DataFrames.

    Raises:
        FileNotFoundError: If the dataset directory is not accessible.
    """
    if not data_path.exists():
        raise FileNotFoundError(
            f"Dataset directory not found: {data_path}. "
            "Please ensure the 3W dataset is downloaded and the "
            "DRIFTGUARD_DATA_PATH setting is correct."
        )

    result: dict[str, pd.DataFrame] = {}

    # Load normal operation data
    try:
        normal_df = load_event_type(data_path, event_type=0, max_files=3)
        result["normal"] = normal_df
        logger.info("Loaded normal data: %d rows", len(normal_df))
    except (FileNotFoundError, ValueError) as e:
        logger.warning("Could not load normal data: %s", e)

    # Load a selection of abnormal event types
    abnormal_frames: list[pd.DataFrame] = []
    abnormal_types = [1, 2, 3, 5, 8]  # Representative fault types

    for evt_type in abnormal_types:
        try:
            df = load_event_type(data_path, event_type=evt_type, max_files=2)
            event_name = EVENT_TYPES[evt_type].lower().replace(" ", "_")
            result[event_name] = df
            abnormal_frames.append(df)
            logger.info(
                "Loaded event type %d (%s): %d rows",
                evt_type,
                EVENT_TYPES[evt_type],
                len(df),
            )
        except (FileNotFoundError, ValueError) as e:
            logger.warning("Could not load event type %d: %s", evt_type, e)
            continue

    # Combine all abnormal data
    if abnormal_frames:
        result["abnormal"] = pd.concat(abnormal_frames, axis=0)
        logger.info("Total abnormal data: %d rows", len(result["abnormal"]))

    if not result:
        raise FileNotFoundError(
            f"No data could be loaded from {data_path}. "
            "Check that the directory contains numbered subdirectories (0-8) with CSV files."
        )

    return result


# =============================================================================
# Feature Engineering
# =============================================================================


def engineer_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add lag and rolling statistical features to sensor data.

    Generates time-series features for each sensor column:
        - Lag features: t-1, t-5, t-60 (capturing short and medium-term history)
        - Rolling statistics: 60-window mean, std, max (capturing trends and volatility)

    Args:
        df: Input DataFrame with sensor columns (must have time-ordered index).

    Returns:
        DataFrame with original columns plus engineered features.
        Rows with NaN from lag/rolling operations are dropped.

    Raises:
        ValueError: If the DataFrame is empty or has no sensor columns.
    """
    if df.empty:
        raise ValueError("Cannot engineer features from an empty DataFrame")

    # Identify sensor columns present in the data
    sensor_cols = [col for col in SENSOR_COLUMNS if col in df.columns]
    if not sensor_cols:
        raise ValueError(
            f"No sensor columns found in DataFrame. "
            f"Expected columns: {SENSOR_COLUMNS}. "
            f"Found: {list(df.columns)}"
        )

    result = df.copy()
    lag_periods = [1, 5, 60]
    rolling_window = 60

    for col in sensor_cols:
        # Lag features - capture temporal dependencies
        for lag in lag_periods:
            result[f"{col}_lag_{lag}"] = result[col].shift(lag)

        # Rolling statistics - capture trends and volatility
        rolling = result[col].rolling(window=rolling_window, min_periods=1)
        result[f"{col}_rolling_mean"] = rolling.mean()
        result[f"{col}_rolling_std"] = rolling.std()
        result[f"{col}_rolling_max"] = rolling.max()

    # Drop rows where lag features are NaN (first 60 rows)
    max_lag = max(lag_periods)
    result = result.iloc[max_lag:]

    # Fill any remaining NaN in rolling std (can occur with constant values)
    result = result.fillna(0.0)

    logger.info(
        "Engineered features: %d original cols -> %d total cols, %d rows",
        len(sensor_cols),
        len(result.columns),
        len(result),
    )

    return result
