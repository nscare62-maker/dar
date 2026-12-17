"""Machine learning feature extraction, baseline fallback, IsolationForest training & prediction tests."""

import tempfile
from datetime import datetime, timezone

import numpy as np
import pytest

from app.ml.detector import GridAnomalyDetector
from app.ml.features import extract_features_for_reading, feature_dict_to_vector


def test_missing_data_handling_and_feature_validation():
    feat = extract_features_for_reading(
        current_energy_kwh=1.8,
        historical_kwh=[1.0, np.nan, float("inf"), 1.2, None, 1.1],
        recorded_at=datetime(2026, 12, 17, 2, 30, tzinfo=timezone.utc),
        comm_status="Online",
        feeder_energy_kwh=3.4,
        voltage=231.0,
        current_amp=7.8,
        power_w=1800.0,
    )
    vec = feature_dict_to_vector(feat)
    assert np.all(np.isfinite(vec))
    assert feat["_history_points"] == 3
    assert feat["feeder_consumer_diff_kwh"] == pytest.approx(1.6, abs=0.01)


def test_untrained_statistical_baseline_and_no_confirmed_theft_claim():
    with tempfile.TemporaryDirectory() as tmpdir:
        det = GridAnomalyDetector(model_dir=tmpdir)
        assert det.is_ml_trained is False

        # Spike during 02:00 AM with normal history -> High/Critical indicator via baseline
        feat = extract_features_for_reading(
            current_energy_kwh=4.5,
            historical_kwh=[0.8, 0.9, 0.85, 0.92, 0.88],
            recorded_at=datetime(2026, 12, 17, 2, 15, tzinfo=timezone.utc),
            comm_status="Online",
            feeder_energy_kwh=6.2,
            voltage=230.0,
            current_amp=19.5,
            power_w=4500.0,
        )
        out = det.predict(feat)
        assert out.inference_mode == "statistical_baseline"
        assert out.is_ml_trained is False
        assert out.risk_category in ("Medium", "High", "Critical")
        assert "not yet trained" in out.detection_reason.lower()
        assert "confirmed theft" not in out.detection_reason.lower()


def test_isolation_forest_training_persistence_and_scoring():
    with tempfile.TemporaryDirectory() as tmpdir:
        det = GridAnomalyDetector(model_dir=tmpdir)
        rng = np.random.default_rng(7)
        samples = []
        for i in range(60):
            base = float(rng.normal(1.1, 0.12))
            samples.append(
                extract_features_for_reading(
                    current_energy_kwh=max(0.2, base),
                    historical_kwh=[1.05, 1.12, 1.08, 1.15, 1.09],
                    recorded_at=datetime(2026, 12, 17, (i % 16) + 6, 0, tzinfo=timezone.utc),
                    comm_status="Online",
                    feeder_energy_kwh=1.18,
                    voltage=231.0,
                    current_amp=4.8,
                    power_w=1100.0,
                )
            )
        meta = det.fit(samples, contamination=0.08)
        assert meta["training_samples"] == 60
        assert det.is_ml_trained is True

        # Reload from disk to verify persistence
        reloaded = GridAnomalyDetector(model_dir=tmpdir)
        assert reloaded.is_ml_trained is True
        assert reloaded.model_version == meta["model_version"]

        # Unexplained drop while voltage energized -> high anomaly score
        drop_feat = extract_features_for_reading(
            current_energy_kwh=0.02,
            historical_kwh=[1.1, 1.15, 1.08, 1.12, 1.1],
            recorded_at=datetime(2026, 12, 17, 14, 0, tzinfo=timezone.utc),
            comm_status="Online",
            feeder_energy_kwh=1.2,
            voltage=232.0,
            current_amp=0.1,
            power_w=20.0,
        )
        drop_out = reloaded.predict(drop_feat)
        assert drop_out.inference_mode == "isolation_forest"
        assert drop_out.anomaly_score >= 0.55
        assert drop_out.risk_category in ("Medium", "High", "Critical")
