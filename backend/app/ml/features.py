"""Feature extraction and validation for electricity anomaly detection."""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd


FEATURE_NAMES: List[str] = [
    "current_energy_kwh",
    "previous_energy_kwh",
    "rolling_avg_kwh",
    "rolling_std_kwh",
    "hour_of_day",
    "day_of_week",
    "historical_deviation",
    "comm_status_code",
    "feeder_consumer_diff_kwh",
    "has_feeder_ref",
    "night_load_ratio",
]

COMM_STATUS_MAP: Dict[str, float] = {
    "Online": 0.0,
    "Warning": 1.0,
    "Maintenance": 1.0,
    "Offline": 2.0,
}


def extract_features_for_reading(
    *,
    current_energy_kwh: float,
    historical_kwh: Sequence[float],
    recorded_at: datetime,
    comm_status: str = "Online",
    feeder_energy_kwh: Optional[float] = None,
    voltage: float = 230.0,
    current_amp: float = 0.0,
    power_w: float = 0.0,
) -> Dict[str, Any]:
    """
    Build a validated, missing-data-safe feature dictionary for a single reading.
    historical_kwh should be ordered oldest -> newest (excluding current reading).
    """
    ts = recorded_at if recorded_at.tzinfo else recorded_at.replace(tzinfo=timezone.utc)
    clean_hist = [float(x) for x in historical_kwh if x is not None and np.isfinite(x) and x >= 0.0]

    curr = max(0.0, float(current_energy_kwh))
    prev = clean_hist[-1] if clean_hist else curr

    if len(clean_hist) >= 2:
        window = clean_hist[-24:]
        rolling_avg = float(np.mean(window))
        rolling_std = float(max(np.std(window), 0.05))
    elif len(clean_hist) == 1:
        rolling_avg = float(clean_hist[0])
        rolling_std = 0.15
    else:
        rolling_avg = curr
        rolling_std = 0.25

    historical_deviation = float((curr - rolling_avg) / max(rolling_std, 0.05))
    hour_of_day = float(ts.hour)
    day_of_week = float(ts.weekday())
    comm_status_code = COMM_STATUS_MAP.get(comm_status, 1.0)

    has_feeder_ref = 1.0 if (feeder_energy_kwh is not None and np.isfinite(feeder_energy_kwh)) else 0.0
    if has_feeder_ref == 1.0:
        feeder_diff = float(feeder_energy_kwh - curr)
    else:
        feeder_diff = 0.0

    is_night = 0 <= ts.hour <= 4
    night_load_ratio = float(curr / max(rolling_avg, 0.05)) if is_night else 1.0

    features = {
        "current_energy_kwh": round(curr, 4),
        "previous_energy_kwh": round(prev, 4),
        "rolling_avg_kwh": round(rolling_avg, 4),
        "rolling_std_kwh": round(rolling_std, 4),
        "hour_of_day": hour_of_day,
        "day_of_week": day_of_week,
        "historical_deviation": round(historical_deviation, 4),
        "comm_status_code": comm_status_code,
        "feeder_consumer_diff_kwh": round(feeder_diff, 4),
        "has_feeder_ref": has_feeder_ref,
        "night_load_ratio": round(night_load_ratio, 4),
        # Diagnostic context (not passed into IsolationForest vector)
        "_voltage": round(float(voltage), 2),
        "_current_amp": round(float(current_amp), 3),
        "_power_w": round(float(power_w), 2),
        "_history_points": len(clean_hist),
    }
    return features


def feature_dict_to_vector(feature_dict: Dict[str, Any]) -> np.ndarray:
    """Convert feature dictionary into an ordered, finite numpy vector."""
    values = []
    for name in FEATURE_NAMES:
        raw = feature_dict.get(name, 0.0)
        val = 0.0 if raw is None or not np.isfinite(float(raw)) else float(raw)
        values.append(val)
    return np.asarray(values, dtype=np.float64)


def build_feature_matrix(feature_dicts: List[Dict[str, Any]]) -> pd.DataFrame:
    """Build a sanitized pandas DataFrame matching FEATURE_NAMES order."""
    rows = []
    for fd in feature_dicts:
        row = {name: float(fd.get(name, 0.0) or 0.0) for name in FEATURE_NAMES}
        rows.append(row)
    df = pd.DataFrame(rows, columns=FEATURE_NAMES)
    df = df.replace([np.inf, -np.inf], np.nan).fillna(0.0)
    return df
