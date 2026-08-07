"""Anomaly detection engine for the Sentinel Agent.

Uses Isolation Forest to identify anomalous sensor readings from well
operations data. The detector is trained on normal operational data and
then scores new readings against learned patterns.

Usage:
    from driftguard.agents.sentinel.detector import AnomalyDetector

    detector = AnomalyDetector(contamination=0.05)
    detector.fit(normal_data)
    predictions = detector.predict(new_readings)
    scores = detector.score_samples(new_readings)
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest

from driftguard.shared.logging import get_logger

logger = get_logger(__name__)


class AnomalyDetector:
    """Isolation Forest-based anomaly detector for well sensor data.

    Wraps scikit-learn's IsolationForest with production-ready error handling,
    data validation, and logging. Designed to detect drift and anomalies in
    multivariate time-series sensor readings.

    Attributes:
        contamination: Expected proportion of anomalies in training data.
        model: The underlying IsolationForest estimator.
        is_fitted: Whether the model has been trained.
        feature_names: Column names from the training data.
    """

    def __init__(self, contamination: float = 0.05) -> None:
        """Initialize the anomaly detector with an Isolation Forest model.

        Args:
            contamination: The proportion of outliers in the training dataset.
                Must be in the range (0, 0.5]. Defaults to 0.05 (5%).

        Raises:
            ValueError: If contamination is outside valid range.
        """
        if not 0.0 < contamination <= 0.5:
            raise ValueError(
                f"contamination must be in (0, 0.5], got {contamination}"
            )

        self.contamination = contamination
        self.model = IsolationForest(
            n_estimators=200,
            contamination=contamination,
            random_state=42,
            n_jobs=-1,
        )
        self.is_fitted: bool = False
        self.feature_names: list[str] = []

        logger.info(
            "detector_initialized",
            contamination=contamination,
            n_estimators=200,
        )

    def _validate_input(self, df: pd.DataFrame) -> pd.DataFrame:
        """Validate and clean input DataFrame for model consumption.

        Args:
            df: Input DataFrame with sensor readings.

        Returns:
            Cleaned DataFrame with numeric columns only, NaN values filled.

        Raises:
            ValueError: If DataFrame is empty or has no numeric columns.
        """
        if df.empty:
            raise ValueError("Input DataFrame is empty")

        # Select only numeric columns
        numeric_df = df.select_dtypes(include=[np.number])

        if numeric_df.empty:
            raise ValueError("Input DataFrame contains no numeric columns")

        # Handle missing values by forward-filling then back-filling
        if numeric_df.isna().any().any():
            nan_count = int(numeric_df.isna().sum().sum())
            logger.warning(
                "missing_values_detected",
                nan_count=nan_count,
                total_cells=int(numeric_df.size),
            )
            numeric_df = numeric_df.ffill().bfill()

            # If still NaN (entire column is NaN), fill with 0
            if numeric_df.isna().any().any():
                numeric_df = numeric_df.fillna(0.0)

        return numeric_df

    def fit(self, df: pd.DataFrame) -> None:
        """Train the Isolation Forest on normal operational data.

        The model learns the distribution of normal sensor readings and
        builds isolation trees to identify future deviations.

        Args:
            df: DataFrame containing normal operation sensor readings.
                Should represent typical, non-anomalous well behavior.

        Raises:
            ValueError: If input data is empty or invalid.
            RuntimeError: If model fitting fails.
        """
        logger.info("detector_training_started", n_samples=len(df))

        clean_df = self._validate_input(df)
        self.feature_names = list(clean_df.columns)

        try:
            self.model.fit(clean_df)
            self.is_fitted = True
            logger.info(
                "detector_training_complete",
                n_samples=len(clean_df),
                n_features=len(self.feature_names),
                features=self.feature_names[:10],  # Log first 10 for brevity
            )
        except Exception as exc:
            logger.error(
                "detector_training_failed",
                error=str(exc),
                n_samples=len(clean_df),
                n_features=len(self.feature_names),
            )
            raise RuntimeError(f"Model training failed: {exc}") from exc

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Predict anomaly labels for new sensor readings.

        Args:
            df: DataFrame containing sensor readings to classify.

        Returns:
            NumPy array of predictions: -1 for anomalies, 1 for normal.

        Raises:
            RuntimeError: If the model has not been fitted yet.
            ValueError: If input data is empty or invalid.
        """
        if not self.is_fitted:
            raise RuntimeError(
                "Detector has not been trained. Call fit() first."
            )

        clean_df = self._validate_input(df)

        # Align columns with training data
        clean_df = self._align_features(clean_df)

        predictions = self.model.predict(clean_df)

        n_anomalies = int(np.sum(predictions == -1))
        logger.debug(
            "predictions_generated",
            n_samples=len(predictions),
            n_anomalies=n_anomalies,
            anomaly_rate=round(n_anomalies / len(predictions), 4),
        )

        return predictions

    def score_samples(self, df: pd.DataFrame) -> np.ndarray:
        """Compute continuous anomaly scores for sensor readings.

        Returns the anomaly score for each sample. The lower the score,
        the more anomalous the sample. Scores are typically in the range
        [-1, 0] where more negative values indicate stronger anomalies.

        Args:
            df: DataFrame containing sensor readings to score.

        Returns:
            NumPy array of anomaly scores (more negative = more anomalous).

        Raises:
            RuntimeError: If the model has not been fitted yet.
            ValueError: If input data is empty or invalid.
        """
        if not self.is_fitted:
            raise RuntimeError(
                "Detector has not been trained. Call fit() first."
            )

        clean_df = self._validate_input(df)

        # Align columns with training data
        clean_df = self._align_features(clean_df)

        scores = self.model.score_samples(clean_df)

        logger.debug(
            "scores_computed",
            n_samples=len(scores),
            min_score=round(float(np.min(scores)), 4),
            max_score=round(float(np.max(scores)), 4),
            mean_score=round(float(np.mean(scores)), 4),
        )

        return scores

    def _align_features(self, df: pd.DataFrame) -> pd.DataFrame:
        """Align input features with training feature set.

        Ensures the input DataFrame has the same columns in the same order
        as the training data. Missing columns are filled with zeros; extra
        columns are dropped.

        Args:
            df: Input DataFrame to align.

        Returns:
            DataFrame aligned with training feature names.
        """
        missing_cols = set(self.feature_names) - set(df.columns)
        extra_cols = set(df.columns) - set(self.feature_names)

        if missing_cols:
            logger.warning(
                "missing_features_filled",
                missing_columns=sorted(missing_cols),
            )
            for col in missing_cols:
                df[col] = 0.0

        if extra_cols:
            logger.debug(
                "extra_features_dropped",
                dropped_columns=sorted(extra_cols),
            )

        return df[self.feature_names]
