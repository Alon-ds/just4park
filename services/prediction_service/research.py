"""Offline synthetic benchmark only.  Never writes production occupancy.

M4: Synthetic and real evaluations are strictly separated.
 - generate() + tournament() operate on SYNTHETIC data only.
 - Real evaluation (when sufficient data exists) must use a separate
   pipeline that reads from the production DB and returns a report
   with synthetic_only=False.
 - Metrics from this module cannot activate the production release gate.
"""

import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss

FEATURES = [
    "hour_sin",
    "hour_cos",
    "weekday",
    "nightlife",
    "office",
    "culture",
    "holiday",
    "event",
    "closure",
    "neighbor_pressure",
]


def generate(seed: int = 42, days: int = 120) -> pd.DataFrame:
    """Generate a synthetic parking demand DataFrame.

    Returns a DataFrame with an integer 'hour' column alongside the cyclic
    encodings, so the seasonal-mean baseline can group by exact hour rather
    than floating-point (hour_sin, hour_cos) values (B3 fix).
    """
    rng = np.random.default_rng(seed)
    rows = []
    for day in range(days):
        holiday = int(day % 23 == 0)
        for hour in range(24):
            for lot in range(12):
                nightlife, office, culture = [int(lot % 3 == i) for i in range(3)]
                weekday = day % 7
                evening = np.exp(-(((hour - 21) / 3) ** 2))
                business = np.exp(-(((hour - 12) / 4) ** 2))
                event = float(rng.random() < 0.08) * evening * rng.uniform(0.2, 1)
                closure = int(rng.random() < 0.025)
                neighbor = rng.uniform(0, 1)
                demand = (
                    0.18
                    + nightlife * evening * (0.45 + 0.23 * (weekday in [3, 4, 5]))
                    + office * business * (0.65 if weekday < 5 else 0.15)
                    + culture * evening * 0.35
                    + holiday * (0.12 - 0.25 * office)
                    + 0.4 * event
                    + 0.12 * closure
                    + 0.12 * neighbor
                    + rng.normal(0, 0.07)
                )
                available = int(np.clip(demand, 0, 1) < 0.85)
                rows.append(
                    [
                        day,
                        lot,
                        hour,
                        np.sin(hour * np.pi / 12),
                        np.cos(hour * np.pi / 12),
                        weekday,
                        nightlife,
                        office,
                        culture,
                        holiday,
                        event,
                        closure,
                        neighbor,
                        available,
                    ]
                )
    return pd.DataFrame(rows, columns=["day", "lot", "hour", *FEATURES, "available"])


def tournament(frame: pd.DataFrame) -> dict:
    """Evaluate classifier models on the synthetic frame.

    B1: Filter lots with zero availability variation (all-available or all-unavailable)
    before training.  On real data these would be permanently-UNKNOWN lots; on
    synthetic data they are degenerate lots that would corrupt model metrics.

    Returns a dict with synthetic_only=True.  This result CANNOT pass release_gate().
    """
    # Determine eligibility only from the training period to avoid using future labels.
    training_frame = frame[frame.day < 80]
    eligible_lots = (
        training_frame.groupby("lot")["available"].nunique().pipe(lambda s: s[s > 1].index)
    )
    frame = frame[frame.lot.isin(eligible_lots)].copy()

    train = frame[frame.day < 80]
    calibration = frame[(frame.day >= 80) & (frame.day < 100)]
    test = frame[frame.day >= 100]
    results: dict = {}
    for name, cols in [
        ("temporal", FEATURES[:3]),
        ("urban", FEATURES[:6]),
        ("full", FEATURES),
    ]:
        classifier = HistGradientBoostingClassifier(max_iter=80, random_state=42).fit(
            train[cols], train.available
        )
        raw = classifier.predict_proba(calibration[cols])[:, 1]
        calibrator = LogisticRegression().fit(raw.reshape(-1, 1), calibration.available)
        prob = classifier.predict_proba(test[cols])[:, 1]
        calibrated = calibrator.predict_proba(prob.reshape(-1, 1))[:, 1]
        results[name] = {
            "brier_raw": float(brier_score_loss(test.available, prob)),
            "brier_calibrated": float(brier_score_loss(test.available, calibrated)),
            "baseline_improvement": float(
                brier_score_loss(test.available, prob)
                / max(brier_score_loss(test.available, [train.available.mean()] * len(test)), 1e-9)
            ),
        }

    # Seasonal mean baseline: group by integer hour (B3 fix — no float join hazard)
    baseline = train.groupby(["lot", "weekday", "hour"]).available.mean()
    keys = pd.MultiIndex.from_frame(test[["lot", "weekday", "hour"]])
    baseline_pred = baseline.reindex(keys).fillna(train.available.mean())
    results["seasonal_mean"] = {
        "brier": float(brier_score_loss(test.available, baseline_pred)),
    }

    return {
        # M4: explicitly mark as synthetic so release_gate() will block this
        "synthetic_only": True,
        "eligible_lots": int(len(eligible_lots)),
        "rows": len(frame),
        "results": results,
    }


if __name__ == "__main__":
    data = generate()
    report = tournament(data)
    Path("synthetic_results.json").write_text(json.dumps(report, indent=2))
    print(json.dumps(report, indent=2))
