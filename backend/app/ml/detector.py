"""Isolation Forest + Statistical Baseline + Optional Random Forest Anomaly Detector."""

import json
import subprocess
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import joblib
import numpy as np

from app.core.config import get_settings
from app.core.logging import logger
from app.ml.features import FEATURE_NAMES, build_feature_matrix, feature_dict_to_vector
from app.ml.numpy_iforest import (
    NumpyIsolationForest,
    NumpyPipeline,
    NumpyRandomForestClassifier,
    NumpyStandardScaler,
)


_SKLEARN_CHECKED: Optional[bool] = None


def _is_sklearn_usable(model_dir: Path) -> bool:
    """
    Safely check whether scikit-learn compiled extensions can load on this host.
    Caches the probe result in model_dir so Windows Application Control blocks
    never stall repeated application startups or tests.
    """
    global _SKLEARN_CHECKED
    settings = get_settings()
    if settings.ML_BACKEND == "numpy":
        return False
    if settings.ML_BACKEND == "sklearn":
        return True
    if _SKLEARN_CHECKED is not None:
        return _SKLEARN_CHECKED

    probe_file = model_dir / ".ml_backend_probe.json"
    if probe_file.exists():
        try:
            data = json.loads(probe_file.read_text(encoding="utf-8"))
            if data.get("python_exe") == sys.executable:
                _SKLEARN_CHECKED = bool(data.get("sklearn_ok", False))
                return _SKLEARN_CHECKED
        except Exception:
            pass

    ok = False
    try:
        proc = subprocess.run(
            [sys.executable, "-c", "from sklearn.ensemble import IsolationForest, RandomForestClassifier; print('OK')"],
            capture_output=True,
            text=True,
            timeout=12,
        )
        ok = proc.returncode == 0 and "OK" in proc.stdout
    except Exception:
        ok = False

    try:
        probe_file.write_text(
            json.dumps({"python_exe": sys.executable, "sklearn_ok": ok}),
            encoding="utf-8",
        )
    except Exception:
        pass

    _SKLEARN_CHECKED = ok
    return ok


@dataclass
class DetectionOutcome:
    anomaly_score: float
    risk_category: str
    anomaly_type: str
    detection_reason: str
    recommended_action: str
    inference_mode: str
    model_version: str
    is_ml_trained: bool


def score_to_risk_category(score: float) -> str:
    if score >= 0.88:
        return "Critical"
    if score >= 0.73:
        return "High"
    if score >= 0.55:
        return "Medium"
    if score >= 0.35:
        return "Low"
    return "Normal"


class GridAnomalyDetector:
    """
    Production anomaly detector combining:
    - IsolationForest (scikit-learn when available, or pure-NumPy IsolationForest engine)
    - Optional RandomForestClassifier (when verified inspection labels exist)
    - Transparent configurable statistical baseline when historical data is insufficient.

    Never claims confirmed electricity theft; outputs investigation indicators only.
    """

    def __init__(self, model_dir: Optional[str] = None):
        settings = get_settings()
        self.model_dir = Path(model_dir or settings.ML_MODEL_DIR)
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.bundle_path = self.model_dir / "gridguard_detector.joblib"
        self.meta_path = self.model_dir / "model_metadata.json"

        self.iforest_pipeline: Optional[Any] = None
        self.rf_classifier: Optional[Any] = None
        self.ml_engine: str = "statistical_baseline"
        self.model_version: str = "baseline-v1.0"
        self.training_samples: int = 0
        self.trained_at: Optional[str] = None
        self.score_low: float = -0.25
        self.score_high: float = 0.25
        self.load()

    @property
    def is_ml_trained(self) -> bool:
        return self.iforest_pipeline is not None

    def load(self) -> None:
        if self.bundle_path.exists() and self.meta_path.exists():
            try:
                meta = json.loads(self.meta_path.read_text(encoding="utf-8"))
                engine = meta.get("ml_engine", "sklearn")
                if engine == "sklearn" and not _is_sklearn_usable(self.model_dir):
                    return
                bundle = joblib.load(self.bundle_path)
                self.iforest_pipeline = bundle.get("iforest_pipeline")
                self.rf_classifier = bundle.get("rf_classifier")
                self.ml_engine = engine
                self.model_version = meta.get("model_version", "iforest-v1.0")
                self.training_samples = int(meta.get("training_samples", 0))
                self.trained_at = meta.get("trained_at")
                self.score_low = float(meta.get("score_low", -0.25))
                self.score_high = float(meta.get("score_high", 0.25))
            except Exception as exc:
                logger.warning("Failed to load persisted ML model; falling back to baseline", extra={"extra_data": {"error": str(exc)}})
                self.iforest_pipeline = None
                self.rf_classifier = None

    def fit(
        self,
        feature_dicts: List[Dict[str, Any]],
        labels: Optional[List[int]] = None,
        contamination: float = 0.08,
    ) -> Dict[str, Any]:
        """Train IsolationForest (and optional RandomForest) and persist versioned artifacts."""
        settings = get_settings()
        if len(feature_dicts) < settings.ML_MIN_TRAINING_SAMPLES:
            raise ValueError(
                f"At least {settings.ML_MIN_TRAINING_SAMPLES} valid readings are required to train the ML model "
                f"(received {len(feature_dicts)})."
            )

        X_df = build_feature_matrix(feature_dicts)
        X_arr = X_df.to_numpy(dtype=np.float64)
        use_sklearn = _is_sklearn_usable(self.model_dir)

        rf_model: Optional[Any] = None
        if use_sklearn:
            from sklearn.ensemble import IsolationForest, RandomForestClassifier
            from sklearn.pipeline import Pipeline
            from sklearn.preprocessing import StandardScaler

            pipeline = Pipeline(
                [
                    ("scaler", StandardScaler()),
                    (
                        "iforest",
                        IsolationForest(
                            n_estimators=150,
                            contamination=float(contamination),
                            random_state=42,
                            n_jobs=1,
                        ),
                    ),
                ]
            )
            pipeline.fit(X_df)
            raw_scores = pipeline.decision_function(X_df)
            ml_engine = "sklearn"

            if labels is not None and len(labels) == len(feature_dicts) and len(set(labels)) >= 2 and len(labels) >= 20:
                rf_model = RandomForestClassifier(
                    n_estimators=120,
                    max_depth=8,
                    random_state=42,
                    class_weight="balanced",
                )
                rf_model.fit(X_df, np.asarray(labels, dtype=int))
        else:
            pipeline = NumpyPipeline(
                NumpyStandardScaler(),
                NumpyIsolationForest(
                    n_estimators=150,
                    contamination=float(contamination),
                    random_state=42,
                ),
            )
            pipeline.fit(X_arr)
            raw_scores = pipeline.decision_function(X_arr)
            ml_engine = "numpy_isolation_forest"

            if labels is not None and len(labels) == len(feature_dicts) and len(set(labels)) >= 2 and len(labels) >= 20:
                rf_model = NumpyRandomForestClassifier(n_estimators=40, max_depth=5, random_state=42)
                rf_model.fit(X_arr, np.asarray(labels, dtype=int))

        score_low = float(np.percentile(raw_scores, 2))
        score_high = float(np.percentile(raw_scores, 98))
        if abs(score_high - score_low) < 1e-6:
            score_high = score_low + 0.1

        now_iso = datetime.now(timezone.utc).isoformat()
        version_tag = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
        model_version = f"iforest-rf-{version_tag}" if rf_model is not None else f"iforest-{version_tag}"

        self.iforest_pipeline = pipeline
        self.rf_classifier = rf_model
        self.ml_engine = ml_engine
        self.model_version = model_version
        self.training_samples = len(feature_dicts)
        self.trained_at = now_iso
        self.score_low = score_low
        self.score_high = score_high

        joblib.dump(
            {
                "iforest_pipeline": self.iforest_pipeline,
                "rf_classifier": self.rf_classifier,
            },
            self.bundle_path,
        )
        meta = {
            "model_version": self.model_version,
            "ml_engine": self.ml_engine,
            "training_samples": self.training_samples,
            "trained_at": self.trained_at,
            "has_random_forest": self.rf_classifier is not None,
            "feature_names": FEATURE_NAMES,
            "contamination": contamination,
            "score_low": self.score_low,
            "score_high": self.score_high,
        }
        self.meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
        return meta

    def _explain_pattern(self, f: Dict[str, Any], score: float) -> Tuple[str, str, str]:
        """Translate physical and statistical deviations into clear domain indicators."""
        curr = float(f.get("current_energy_kwh", 0.0))
        avg = float(f.get("rolling_avg_kwh", curr))
        dev = float(f.get("historical_deviation", 0.0))
        hour = int(f.get("hour_of_day", 12))
        comm_code = float(f.get("comm_status_code", 0.0))
        has_feeder = float(f.get("has_feeder_ref", 0.0)) == 1.0
        feeder_diff = float(f.get("feeder_consumer_diff_kwh", 0.0))
        voltage = float(f.get("_voltage", 230.0))
        power_w = float(f.get("_power_w", 0.0))

        reasons: List[str] = []
        anomaly_type = "Normal Usage Pattern"

        if comm_code >= 2.0:
            anomaly_type = "Communication Drop Indicator"
            reasons.append("Meter communication reported offline or interrupted during active cycle")
        elif has_feeder and feeder_diff > max(0.35, curr * 0.22):
            anomaly_type = "Feeder-to-Consumer Mismatch"
            reasons.append(
                f"Upstream feeder delivery exceeds downstream meter reading by {feeder_diff:.2f} kWh"
            )

        if voltage > 180.0 and curr < max(0.08, avg * 0.22) and avg > 0.35:
            anomaly_type = "Unexplained Consumption Drop"
            reasons.append(
                f"Consumption dropped sharply to {curr:.3f} kWh vs rolling baseline {avg:.3f} kWh while line voltage remains {voltage:.1f} V"
            )
        elif dev > 2.4 or (avg > 0.05 and curr > avg * 2.2):
            if 0 <= hour <= 4:
                anomaly_type = "Unusual Night-Time Load"
                reasons.append(
                    f"Elevated overnight consumption ({curr:.3f} kWh at {hour:02d}:00) exceeds baseline {avg:.3f} kWh"
                )
            else:
                anomaly_type = "Sudden Consumption Surge"
                reasons.append(
                    f"Consumption ({curr:.3f} kWh, {power_w:.0f} W) deviated +{dev:.2f} sigma above rolling baseline {avg:.3f} kWh"
                )
        elif 0 <= hour <= 4 and avg > 0.05 and curr > avg * 1.65:
            anomaly_type = "Unusual Night-Time Load"
            reasons.append(
                f"Night-time demand ({curr:.3f} kWh at {hour:02d}:00) is {curr / max(avg, 0.05):.2f}x historical average"
            )
        elif comm_code >= 1.0 and not reasons:
            anomaly_type = "Irregular Telemetry Timing"
            reasons.append("Meter telemetry experienced warning status or delayed interval reporting")

        if not reasons:
            if score >= 0.55:
                anomaly_type = "Multivariate Pattern Deviation"
                reasons.append(
                    f"Multivariate usage pattern diverged from historical profile (score {score:.2f}, deviation {dev:+.2f} sigma)"
                )
            else:
                reasons.append("Readings remain within expected historical operating envelope")

        risk = score_to_risk_category(score)
        if risk in ("Critical", "High"):
            action = (
                "Assign field inspection team to verify meter seal integrity, CT/PZEM wiring, and load balance; "
                "do not classify as theft without physical verification."
            )
        elif risk == "Medium":
            action = (
                "Place meter on priority watch, correlate with upstream feeder transformer log, and schedule verification check."
            )
        elif risk == "Low":
            action = "Continue automated monitoring and compare over next 24-hour load cycle."
        else:
            action = "No intervention required; maintain standard polling interval."

        return anomaly_type, "; ".join(reasons), action

    def _baseline_score(self, f: Dict[str, Any]) -> float:
        """Transparent rule + z-score baseline used when ML model is untrained or history is sparse."""
        curr = float(f.get("current_energy_kwh", 0.0))
        avg = float(f.get("rolling_avg_kwh", curr))
        dev = abs(float(f.get("historical_deviation", 0.0)))
        hour = int(f.get("hour_of_day", 12))
        comm_code = float(f.get("comm_status_code", 0.0))
        has_feeder = float(f.get("has_feeder_ref", 0.0)) == 1.0
        feeder_diff = float(f.get("feeder_consumer_diff_kwh", 0.0))
        voltage = float(f.get("_voltage", 230.0))

        score = 0.08
        score += min(0.45, max(0.0, (dev - 1.2) * 0.14))

        if voltage > 180.0 and avg > 0.35 and curr < avg * 0.25:
            score += 0.42
        if avg > 0.1 and curr > avg * 2.3:
            score += 0.32
        if 0 <= hour <= 4 and avg > 0.1 and curr > avg * 1.65:
            score += 0.25
        if comm_code >= 2.0:
            score += 0.35
        elif comm_code >= 1.0:
            score += 0.18
        if has_feeder and feeder_diff > max(0.35, curr * 0.22):
            score += min(0.40, 0.20 + (feeder_diff / max(curr + 0.5, 1.0)) * 0.25)

        return float(np.clip(score, 0.0, 0.99))

    def predict(self, feature_dict: Dict[str, Any]) -> DetectionOutcome:
        """Score a single reading using trained IsolationForest (plus optional RF) or statistical baseline."""
        history_points = int(feature_dict.get("_history_points", 0))
        baseline = self._baseline_score(feature_dict)

        if not self.is_ml_trained or history_points < 3:
            risk = score_to_risk_category(baseline)
            anomaly_type, reason, action = self._explain_pattern(feature_dict, baseline)
            if not self.is_ml_trained:
                reason = f"[Statistical Baseline — ML model not yet trained] {reason}"
            return DetectionOutcome(
                anomaly_score=round(baseline, 4),
                risk_category=risk,
                anomaly_type=anomaly_type,
                detection_reason=reason,
                recommended_action=action,
                inference_mode="statistical_baseline",
                model_version=self.model_version if self.is_ml_trained else "baseline-v1.0",
                is_ml_trained=self.is_ml_trained,
            )

        vec = feature_dict_to_vector(feature_dict).reshape(1, -1)
        X_input = build_feature_matrix([feature_dict]) if self.ml_engine == "sklearn" else vec
        raw_df = float(self.iforest_pipeline.decision_function(X_input)[0])
        norm_iforest = float(np.clip((self.score_high - raw_df) / max(self.score_high - self.score_low, 1e-4), 0.0, 1.0))

        combined = float(np.clip(0.65 * norm_iforest + 0.35 * baseline, 0.0, 0.99))
        inference_mode = "isolation_forest"

        if self.rf_classifier is not None:
            try:
                rf_prob = float(self.rf_classifier.predict_proba(X_input)[0][1])
                combined = float(np.clip(0.55 * norm_iforest + 0.25 * rf_prob + 0.20 * baseline, 0.0, 0.99))
                inference_mode = "isolation_forest_rf"
            except Exception:
                pass

        risk = score_to_risk_category(combined)
        anomaly_type, reason, action = self._explain_pattern(feature_dict, combined)

        return DetectionOutcome(
            anomaly_score=round(combined, 4),
            risk_category=risk,
            anomaly_type=anomaly_type,
            detection_reason=reason,
            recommended_action=action,
            inference_mode=inference_mode,
            model_version=self.model_version,
            is_ml_trained=True,
        )

    def status_summary(self) -> Dict[str, Any]:
        settings = get_settings()
        return {
            "model_version": self.model_version,
            "is_ml_trained": self.is_ml_trained,
            "active_inference_mode": (
                "isolation_forest_rf"
                if (self.is_ml_trained and self.rf_classifier is not None)
                else ("isolation_forest" if self.is_ml_trained else "statistical_baseline")
            ),
            "training_samples": self.training_samples,
            "min_required_samples": settings.ML_MIN_TRAINING_SAMPLES,
            "has_random_forest": self.rf_classifier is not None,
            "trained_at": self.trained_at,
            "feature_names": FEATURE_NAMES,
            "disclaimer": (
                "Unsupervised anomaly scores are investigation indicators only and never confirm electricity theft."
            ),
        }


detector_singleton = GridAnomalyDetector()
