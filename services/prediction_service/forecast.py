"""Forecasting data engineering and model tournament (DS-024 through DS-035).

DS-024: Prediction target — binary availability N minutes in the future.
DS-025: Forecast horizons — 15, 30, 60, 120 minutes.
DS-026: Point-in-time dataset construction (no future leakage).
DS-027: Feature engineering (all causal, no future-leaked features).
DS-028: Chronological dataset splits (see pipeline.py for split logic).
DS-029: Persistence baseline — predict current state persists.
DS-030: Historical seasonal baseline — mean availability by (lot, weekday, hour).
DS-031: Markov forecasting — transition matrix from training data.
DS-032: Logistic regression.
DS-033: Random forest.
DS-034: Histogram gradient boosting.
DS-035: Model evaluation dict (Brier, log loss, PR-AUC, calibration error).

None of the models in this module are activated in production.
All results carry synthetic_only: True when trained on synthetic data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.utils.class_weight import compute_class_weight

# ---------------------------------------------------------------------------
# DS-024 / DS-025: Prediction target and horizons
# ---------------------------------------------------------------------------

FORECAST_HORIZONS_MINUTES: list[int] = [15, 30, 60, 120]

# Feature columns used for all models (must be causally available at issue time)
FEATURE_COLS = [
    "hour_sin",
    "hour_cos",
    "hour",
    "weekday",
    "is_friday",
    "is_saturday",
    "is_shabbat_approach",
    "is_holiday",
    "is_holiday_eve",
    "current_available",  # most recent known status at issue time
    "neighbor_pressure",  # mean availability of same-zone lots (lagged)
]

# A subset without zone-spatial features, for the ablation study (DS-038)
TEMPORAL_FEATURE_COLS = [
    "hour_sin",
    "hour_cos",
    "hour",
    "weekday",
    "is_friday",
    "is_saturday",
    "current_available",
]


@dataclass
class PredictionTarget:
    """The answer we want to predict: will the lot be available `horizon_minutes` after the
    observation?

    target = 1 means "available", target = 0 means "not available".
    """

    horizon_minutes: int
    feature_cols: list[str]


def build_horizon_targets(
    df: pd.DataFrame,
    horizon_minutes: int,
    tolerance_seconds: int = 150,
) -> pd.DataFrame:
    """Add a "target" column: what the lot's availability really was `horizon` minutes after each
    observation.

    For each row it looks for the observation closest to (observed_at + horizon), within a small
    tolerance. Rows with no such observation (end of the data, or a gap in collection) are dropped.
    Nothing is shifted by row position and nothing is filled forward, so the target is always real
    data.
    """
    horizon = pd.Timedelta(minutes=horizon_minutes)
    result_rows = []
    for _, lot_df in df.groupby("lot_id"):
        stamps = pd.to_datetime(lot_df["observed_at"], utc=True, format="ISO8601")
        lot_df = lot_df.assign(_arrival=stamps + horizon, _at=stamps).sort_values("_at")
        future = lot_df[["_at", "available"]].rename(
            columns={"_at": "_target_at", "available": "target"}
        )
        joined = pd.merge_asof(
            lot_df,
            future,
            left_on="_arrival",
            right_on="_target_at",
            direction="nearest",
            tolerance=pd.Timedelta(seconds=tolerance_seconds),
        )
        joined = joined[joined["_target_at"] > joined["_at"]]
        result_rows.append(joined.drop(columns=["_arrival", "_at", "_target_at"]))
    if not result_rows:
        return df.assign(target=pd.NA)
    out = pd.concat(result_rows, ignore_index=True)
    out["target"] = out["target"].astype(int)
    return out


def build_features(df: pd.DataFrame) -> pd.DataFrame:
    """Add the model's input columns, calculated only from information that was known at prediction
    time (no peeking at the future).

    If the columns is_friday and is_saturday are missing, they are calculated from the weekday.
    """
    out = df.copy()
    if "is_friday" not in out.columns:
        out["is_friday"] = (out["weekday"] == 4).astype(float)
    if "is_saturday" not in out.columns:
        out["is_saturday"] = (out["weekday"] == 5).astype(float)
    if "is_shabbat_approach" not in out.columns:
        out["is_shabbat_approach"] = ((out["weekday"] == 4) & (out["hour"] >= 12)).astype(float)
    if "is_holiday" not in out.columns:
        out["is_holiday"] = 0.0
    if "is_holiday_eve" not in out.columns:
        out["is_holiday_eve"] = 0.0
    # current_available = most recent known status = 'available' at issue time
    if "current_available" not in out.columns:
        out["current_available"] = out["available"].astype(float)
    # neighbor_pressure = mean availability of the OTHER lots in the zone one step earlier
    if "neighbor_pressure" not in out.columns and "zone" in out.columns:
        by_step = out.groupby(["zone", "observed_at"])["available"]
        others = (by_step.transform("sum") - out["available"]) / (by_step.transform("count") - 1)
        out = out.assign(_others=others).sort_values(["lot_id", "observed_at"])
        # No earlier step or no neighbor: neutral, never a value computed from later data.
        out["neighbor_pressure"] = out.groupby("lot_id")["_others"].shift(1).fillna(0.5)
        out = out.drop(columns=["_others"]).reset_index(drop=True)
    elif "neighbor_pressure" not in out.columns:
        out["neighbor_pressure"] = 0.5
    return out


# ---------------------------------------------------------------------------
# DS-029: Persistence baseline
# ---------------------------------------------------------------------------


class PersistenceBaseline:
    """The simplest baseline: "the lot will stay as it is now". Any real model should beat it."""

    name = "persistence"

    def predict_proba_col(self, df: pd.DataFrame) -> np.ndarray:
        """Use the current availability (0 or 1) as the predicted probability of future availability.
        If the current state is unknown, use 0.5.
        """
        return df["current_available"].fillna(0.5).to_numpy(dtype=float)


# ---------------------------------------------------------------------------
# DS-030: Historical seasonal baseline
# ---------------------------------------------------------------------------


class SeasonalMeanBaseline:
    """A baseline that predicts the average availability for the same lot, weekday and hour."""

    name = "seasonal_mean"
    _means: pd.Series | None = None

    def fit(self, train_df: pd.DataFrame) -> SeasonalMeanBaseline:
        """Learn the average availability for each lot, weekday and hour from the training data,
        and the overall average to fall back on.
        """
        self._means = train_df.groupby(["lot_id", "weekday", "hour"])["target"].mean()
        self._global_mean = float(train_df["target"].mean())
        return self

    def predict_proba(self, df: pd.DataFrame) -> np.ndarray:
        """Probability of availability for each row: the mean for its lot, weekday and hour, or the
        overall mean when that combination was never seen.
        """
        if self._means is None:
            return np.full(len(df), self._global_mean)
        keys = pd.MultiIndex.from_frame(df[["lot_id", "weekday", "hour"]])
        return self._means.reindex(keys).fillna(self._global_mean).to_numpy(dtype=float)


# ---------------------------------------------------------------------------
# DS-031: Markov forecasting
# ---------------------------------------------------------------------------


class MarkovForecaster:
    """A forecaster based on how a lot's status changes from one reading to the next (a Markov chain).

    From the training data it learns, for each lot (or for all lots together), the chance that
    "available" stays available and that "full" becomes available. To forecast further ahead it
    applies these chances many times, once per sampling step.
    """

    name = "markov"

    def __init__(self, use_per_lot: bool = True) -> None:
        """Create an empty Markov forecaster. With `use_per_lot` each lot gets its own transition
        matrix, otherwise one global matrix is used; the global matrix starts as a neutral
        default.
        """
        self.use_per_lot = use_per_lot
        self._matrices: dict[str, np.ndarray] = {}
        self._global_matrix: np.ndarray = np.eye(2) * 0.5 + 0.25

    def fit(self, train_df: pd.DataFrame, interval_seconds: int = 120) -> MarkovForecaster:
        """Learn the transition chances from the training data.

        For each lot, readings are sorted by time. Every pair of consecutive readings is counted
        (available->available, available->full, and so on), and the counts are turned into shares.
        All lots together give the global matrix used for lots without enough data.
        """
        global_counts = np.zeros((2, 2))
        lots = train_df["lot_id"].unique() if self.use_per_lot else []
        for lot_id in lots:
            lot_df = train_df[train_df["lot_id"] == lot_id].sort_values("observed_at")
            curr = lot_df["available"].to_numpy(dtype=int)
            if len(curr) < 2:
                continue
            counts = np.zeros((2, 2))
            for a, b in zip(curr[:-1], curr[1:], strict=False):
                counts[a, b] += 1
            global_counts += counts
            row_sums = counts.sum(axis=1, keepdims=True)
            row_sums = np.where(row_sums == 0, 1, row_sums)
            self._matrices[lot_id] = counts / row_sums
        row_sums = global_counts.sum(axis=1, keepdims=True)
        row_sums = np.where(row_sums == 0, 1, row_sums)
        self._global_matrix = global_counts / row_sums
        return self

    def _propagate(self, matrix: np.ndarray, state: int, n_steps: int) -> float:
        """Calculate the chance that the lot is available after `n_steps` steps, starting from the
        given state.

        It multiplies the transition matrix by itself n times (matrix power). If that fails, it uses
        a single step.
        """
        import numpy.linalg as la

        try:
            m_n = la.matrix_power(matrix, n_steps)
            return float(np.clip(m_n[state, 1], 0.0, 1.0))
        except Exception:
            return float(matrix[state, 1])

    def predict_proba(
        self,
        df: pd.DataFrame,
        horizon_minutes: int = 30,
        interval_seconds: int = 120,
    ) -> np.ndarray:
        """Probability of availability after `horizon_minutes` for each row: start from the row's
        current state (available or not) and apply the lot's transition matrix once per sampling
        step (`interval_seconds`).
        """
        n_steps = max(1, (horizon_minutes * 60) // interval_seconds)
        probs = np.empty(len(df), dtype=float)
        for i, (_, row) in enumerate(df.iterrows()):
            lot_id = str(row.get("lot_id", ""))
            matrix = self._matrices.get(lot_id, self._global_matrix)
            state = int(row.get("current_available", 0.5) >= 0.5)
            probs[i] = self._propagate(matrix, state, n_steps)
        return probs


# ---------------------------------------------------------------------------
# DS-032 / DS-033 / DS-034: Sklearn classifiers
# ---------------------------------------------------------------------------


def _fit_sklearn(
    clf: Any,
    train_df: pd.DataFrame,
    feature_cols: list[str],
    calibrate: bool = True,
) -> Any:
    """Train a scikit-learn classifier on the training data. Optionally, wrap it so its probabilities
    are calibrated (isotonic calibration).

    Returns the trained model and the columns it used, or None if the training target has only one
    class (nothing to learn).
    """
    available_cols = [c for c in feature_cols if c in train_df.columns]
    X = train_df[available_cols].fillna(0.0).to_numpy(dtype=float)
    y = train_df["target"].to_numpy(dtype=int)
    classes = np.unique(y)
    if len(classes) < 2:
        return None  # degenerate split
    if calibrate:
        clf = CalibratedClassifierCV(clf, method="isotonic", cv=2)
    clf.fit(X, y)
    return clf, available_cols


def _predict_proba_sklearn(
    clf_tuple: tuple | None,
    df: pd.DataFrame,
) -> np.ndarray:
    """Probability of availability from a fitted scikit-learn classifier and its feature columns.
    Missing features count as 0, and a missing model gives 0.5.
    """
    if clf_tuple is None:
        return np.full(len(df), 0.5)
    clf, cols = clf_tuple
    X = df[cols].fillna(0.0).to_numpy(dtype=float)
    return clf.predict_proba(X)[:, 1]


def build_logistic_regression(
    train_df: pd.DataFrame,
    feature_cols: list[str] = FEATURE_COLS,
) -> tuple | None:
    """Create a logistic regression model, a simple and easy-to-explain classifier, with calibrated
    probabilities.
    """
    classes = np.unique(train_df["target"].to_numpy(dtype=int))
    if len(classes) < 2:
        return None
    weights = compute_class_weight("balanced", classes=classes, y=train_df["target"].to_numpy())
    class_weight = {int(c): float(w) for c, w in zip(classes, weights, strict=False)}
    clf = LogisticRegression(max_iter=500, C=1.0, class_weight=class_weight, solver="lbfgs")
    return _fit_sklearn(clf, train_df, feature_cols)


def build_random_forest(
    train_df: pd.DataFrame,
    feature_cols: list[str] = FEATURE_COLS,
) -> tuple | None:
    """Create a random forest model (many decision trees voting together), with calibrated
    probabilities.
    """
    if train_df["target"].nunique() < 2:
        return None
    clf = RandomForestClassifier(
        n_estimators=100, max_depth=8, min_samples_leaf=5, n_jobs=1, random_state=42
    )
    return _fit_sklearn(clf, train_df, feature_cols)


def build_hgb(
    train_df: pd.DataFrame,
    feature_cols: list[str] = FEATURE_COLS,
) -> tuple | None:
    """Create a histogram gradient boosting model (trees added one after another, each fixing the
    mistakes of the previous ones), with calibrated probabilities.
    """
    if train_df["target"].nunique() < 2:
        return None
    clf = HistGradientBoostingClassifier(
        max_iter=20, max_leaf_nodes=15, learning_rate=0.1, random_state=42
    )
    return _fit_sklearn(clf, train_df, feature_cols)


# ---------------------------------------------------------------------------
# DS-035 / DS-036: Evaluation metrics
# ---------------------------------------------------------------------------


def calibration_error(y_true: np.ndarray, probs: np.ndarray, n_bins: int = 10) -> float:
    """Measure how honest the probabilities are (expected calibration error, ECE).

    Predictions are put into 10 equal groups by probability. In each group it compares the average
    predicted probability with the share of cases that really happened. A small number means that
    "70%" really means about 70%.
    """
    ece = 0.0
    n = len(y_true)
    if n == 0:
        return float("nan")
    bins = np.linspace(0, 1, n_bins + 1)
    for i in range(n_bins):
        upper = probs <= bins[i + 1] if i == n_bins - 1 else probs < bins[i + 1]
        mask = (probs >= bins[i]) & upper
        if mask.sum() == 0:
            continue
        bin_acc = float(y_true[mask].mean())
        bin_conf = float(probs[mask].mean())
        ece += (mask.sum() / n) * abs(bin_acc - bin_conf)
    return ece


def pr_auc(y_true: np.ndarray, probs: np.ndarray) -> float:
    """Calculate the area under the precision-recall curve. Higher is better; 1.0 is perfect."""
    from sklearn.metrics import average_precision_score

    if len(np.unique(y_true)) < 2:
        return float("nan")
    return float(average_precision_score(y_true, probs))


def false_availability_rate(y_true: np.ndarray, probs: np.ndarray) -> float:
    """Of the cases where the model said "available" (probability 0.5 or more), return the share where
    the lot was really full. This is the costly mistake for a driver.
    """
    predicted = probs >= 0.5
    if not predicted.any():
        return float("nan")
    return float((y_true[predicted] == 0).mean())


def false_unavailability_rate(y_true: np.ndarray, probs: np.ndarray) -> float:
    """Of the cases where the model said "not available" (probability below 0.5), return the share
    where the lot was really available.
    """
    predicted = probs < 0.5
    if not predicted.any():
        return float("nan")
    return float((y_true[predicted] == 1).mean())


def evaluate_model(
    name: str,
    y_true: np.ndarray,
    probs: np.ndarray,
    baseline_brier: float | None = None,
) -> dict:
    """Calculate all the quality scores of one model on a test set (Brier score, log loss, PR-AUC,
    calibration error, false-availability rate and more).

    `baseline_improvement` says how much better the model is than the baseline: the share of the
    baseline's Brier score that was removed. 0 means no better, a negative number means worse. The
    release gate checks this number.
    """
    brier = float(brier_score_loss(y_true, probs))
    ll = float(log_loss(y_true, np.clip(probs, 1e-7, 1 - 1e-7), labels=[0, 1]))
    baseline_improvement = (
        1 - brier / max(baseline_brier, 1e-9) if baseline_brier is not None else None
    )
    return {
        "name": name,
        "brier_score": brier,
        "log_loss": ll,
        "pr_auc": pr_auc(y_true, probs),
        # "Full" is the rare, costly class, so it gets its own precision-recall area.
        "pr_auc_full": pr_auc(1 - y_true, 1 - probs),
        "calibration_error": calibration_error(y_true, probs),
        "false_availability_rate": false_availability_rate(y_true, probs),
        "false_unavailability_rate": false_unavailability_rate(y_true, probs),
        "baseline_improvement": baseline_improvement,
        "n_test": int(len(y_true)),
    }


# ---------------------------------------------------------------------------
# DS-038: Feature ablation
# ---------------------------------------------------------------------------


@dataclass
class AblationResult:
    """Scores (Brier score and log loss) of the model trained with one feature set, used to see how
    much each group of features helps.
    """

    feature_set: str
    brier_score: float
    log_loss: float


def ablation_study(
    train_df: pd.DataFrame,
    test_df: pd.DataFrame,
    feature_sets: dict[str, list[str]] | None = None,
) -> list[AblationResult]:
    """Check which groups of features matter.

    It trains the same model (histogram gradient boosting) on each feature set (for example time-
    only and full) and compares their Brier scores.
    """
    sets = feature_sets or {
        "temporal_only": TEMPORAL_FEATURE_COLS,
        "full": FEATURE_COLS,
    }
    results = []
    for set_name, cols in sets.items():
        clf_tuple = build_hgb(train_df, feature_cols=cols)
        probs = _predict_proba_sklearn(clf_tuple, test_df)
        y_true = test_df["target"].to_numpy(dtype=int)
        results.append(
            AblationResult(
                feature_set=set_name,
                brier_score=float(brier_score_loss(y_true, probs)),
                log_loss=float(log_loss(y_true, np.clip(probs, 1e-7, 1 - 1e-7))),
            )
        )
    return results


# ---------------------------------------------------------------------------
# DS-039: Model artifact and release gate
# ---------------------------------------------------------------------------


@dataclass
class TrainedModel:
    """A trained model together with its evaluation report."""

    name: str
    horizon_minutes: int
    feature_cols: list[str]
    clf: Any = None  # fitted sklearn estimator or Markov/seasonal
    evaluation: dict = field(default_factory=dict)
    synthetic_only: bool = True


def run_tournament(
    df: pd.DataFrame,
    horizon_minutes: int = 30,
    issue_stride_minutes: int | None = None,
) -> dict:
    """Train and compare all the candidate models for one forecast horizon, and return the report.

    Whether the data is synthetic is worked out from the rows themselves; the caller cannot claim it
    is real. See `tournament.py` for the exact method.
    """
    from services.prediction_service.tournament import run_experiment

    return run_experiment(df, horizon_minutes, issue_stride_minutes)
