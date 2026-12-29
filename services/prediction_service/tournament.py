"""Offline, leakage-safe model tournament for categorical parking availability.

Protocol
--------
* Issue time ``as_of`` is shortly after an observation reached us; features use only
  observations with ``fetched_at <= as_of``.
* The label is the observation closest to ``as_of + horizon`` within a tolerance.
  AVAILABLE/LIMITED = 1, FULL = 0; UNKNOWN, CLOSED and gaps give no label. Nothing is
  forward-filled.
* Four chronological partitions with an embargo of the longest horizon:
  train fits models, validation selects, calibration fits sigmoid calibrators, and the
  holdout is read once for the final report. Nothing is chosen on the holdout.
* Provenance is derived from the rows themselves. Anything not positively marked as a
  real GIS export is treated as synthetic.

No result here activates a production model.
"""

from __future__ import annotations

import hashlib
import json
import pickle
import time
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from services.prediction_service.forecast import evaluate_model

HORIZONS_MINUTES = (15, 30, 60, 120)
BASELINES = (
    "always_available",
    "global_empirical",
    "per_lot_empirical",
    "weekday_hour_empirical",
    "recency_weighted",
    "hierarchical_smoothed",
    "persistence",
    "seasonal_mean",
    "markov",
)
CANDIDATES = (*BASELINES, "logistic_regression", "random_forest", "hgb")
PARTITIONS = ("train", "validation", "calibration", "holdout")
PARTITION_FRACTIONS = (0.5, 1 / 6, 1 / 6, 1 / 6)  # 45/15/15/15 days of a 90-day set
EMBARGO_MINUTES = max(HORIZONS_MINUTES)
TARGET_TOLERANCE_SECONDS = 150
ISSUE_OFFSET_SECONDS = 60
MAX_STATE_AGE_SECONDS = 600
RECENT_WINDOW = "60min"
LABELS = {"AVAILABLE": 1, "LIMITED": 1, "FULL": 0}
REAL_SOURCE_TYPE = "real_gis"
SYNTHETIC_LOT_PATTERN = r"(?i)^(synthetic|syn[-_])"
TIMEZONE = "Asia/Jerusalem"

TEMPORAL_FEATURES = [
    "target_hour_sin",
    "target_hour_cos",
    "target_weekday",
    "target_is_friday",
    "target_is_saturday",
    "cur_available",
]
FEATURES = [
    *TEMPORAL_FEATURES,
    "cur_limited",
    "age_seconds",
    "status_duration_seconds",
    "recent_available_share",
]


def normalize(df: pd.DataFrame) -> pd.DataFrame:
    """Clean raw observations into the standard columns: lot_id, observed_at, fetched_at, status and
    source_type.

    Rows with an invalid lot id or time are dropped. Exact duplicates are removed. Corrections with
    different fetch times are kept, so each forecast can use what was known at that moment. Rows
    that give conflicting statuses at the same fetch time are set aside (quarantined). A status that
    is not clearly available or full counts as "unknown", never as "not available".
    """
    if "status" in df.columns:
        status = df["status"].fillna("").astype(str)
    else:
        status = df["available"].map({0: "FULL", 1: "AVAILABLE"}).fillna("UNKNOWN")
    observed = pd.to_datetime(df["observed_at"], utc=True, format="ISO8601", errors="coerce")
    fetched = (
        pd.to_datetime(df["fetched_at"], utc=True, format="ISO8601", errors="coerce")
        if "fetched_at" in df.columns
        else pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns, UTC]")
    )
    out = pd.DataFrame(
        {
            "lot_id": df["lot_id"].astype("string").str.strip(),
            "observed_at": observed,
            "fetched_at": fetched,
            "status": status,
            "source_type": df["source_type"].astype(str) if "source_type" in df.columns else "",
        }
    )
    out = out[
        out["lot_id"].notna()
        & (out["lot_id"] != "")
        & out["observed_at"].notna()
        & out["fetched_at"].notna()
        & (out["observed_at"] <= out["fetched_at"])
        & (out["status"] != "")
    ].copy()
    out["lot_id"] = out["lot_id"].astype(str)
    key = ["lot_id", "observed_at"]
    # Distinct fetch times can represent a correction. Keep those versions so
    # each issue can select only the version known at its own cutoff. If two
    # conflicting values arrive simultaneously, their order is unknowable.
    conflicting_fetches = out.groupby([*key, "fetched_at"])["status"].transform("nunique") > 1
    out = out[~conflicting_fetches]
    out = out.sort_values([*key, "fetched_at"]).drop_duplicates()
    return out.reset_index(drop=True)


def provenance(obs: pd.DataFrame) -> str:
    """Say where the data comes from: "real" only if every row says so and no lot id looks synthetic.
    Otherwise "synthetic". When unsure, it chooses "synthetic".
    """
    if obs.empty or "lot_id" not in obs.columns:
        return "unknown"
    types = set(obs["source_type"].astype(str)) if "source_type" in obs.columns else set()
    synthetic_ids = obs["lot_id"].astype("string").str.match(SYNTHETIC_LOT_PATTERN, na=False).any()
    if synthetic_ids or "synthetic" in types:
        return "synthetic"
    has_source_metadata = {"observed_at", "fetched_at", "status"} <= set(obs.columns)
    return "real" if types == {REAL_SOURCE_TYPE} and has_source_metadata else "unknown"


def _lot_examples(
    lot: pd.DataFrame, horizon: pd.Timedelta, stride_minutes: int | None
) -> tuple[pd.DataFrame, int, int]:
    """Examples of one lot, the number of issue slots and the number with a known state."""
    by_fetch = lot.sort_values(["fetched_at", "observed_at"]).reset_index(drop=True)
    labels = by_fetch["status"].map(LABELS)
    recent = (
        pd.Series(labels.to_numpy(dtype=float), index=pd.DatetimeIndex(by_fetch["fetched_at"]))
        .rolling(RECENT_WINDOW, min_periods=1)
        .mean()
    )
    state = pd.DataFrame(
        {
            "fetched_at": by_fetch["fetched_at"],
            "state_fetched_at": by_fetch["fetched_at"],
            "state_observed_at": by_fetch["observed_at"],
            "state_status": by_fetch["status"],
            "recent_available_share": recent.to_numpy(),
        }
    )

    issue = lot
    if stride_minutes:
        # An issue can occur on each confirmed poll even when the provider's
        # status-change timestamp is unchanged across multiple fetches.
        slot = lot["fetched_at"].dt.floor(f"{stride_minutes}min")
        issue = lot[~slot.duplicated()]
    issue = pd.DataFrame(
        {"as_of": issue["fetched_at"] + pd.to_timedelta(ISSUE_OFFSET_SECONDS, unit="s")}
    ).sort_values("as_of")
    issue = pd.merge_asof(issue, state, left_on="as_of", right_on="fetched_at")
    slots = len(issue)
    freshness_age = (issue["as_of"] - issue["state_fetched_at"]).dt.total_seconds()
    status_duration = (issue["as_of"] - issue["state_observed_at"]).dt.total_seconds()
    issue = issue.assign(
        age_seconds=freshness_age,
        status_duration_seconds=status_duration,
    )
    issue = issue[
        issue["state_status"].isin(LABELS)
        & issue["age_seconds"].between(0, MAX_STATE_AGE_SECONDS)
        & (issue["status_duration_seconds"] >= 0)
    ]
    eligible = len(issue)

    issue = issue.assign(arrival_at=issue["as_of"] + horizon).sort_values("arrival_at")
    targets = lot[["observed_at", "fetched_at", "status"]].rename(
        columns={
            "observed_at": "target_observed_at",
            "fetched_at": "target_fetched_at",
            "status": "target_status",
        }
    )
    targets["target_sampled_at"] = targets["target_fetched_at"]
    tolerance = pd.to_timedelta(TARGET_TOLERANCE_SECONDS, unit="s")
    # GIS snapshots sample the displayed state at fetched_at; observed_at is
    # the provider's last status-change time and may remain unchanged for hours.
    # Resolve each issue independently: choose the nearest eligible sample
    # time, then its latest version received by the end of the tolerance
    # instant. Never filter to binary statuses before resolving corrections.
    matched: list[pd.Series] = []
    for _, candidate in issue.iterrows():
        delta = (targets["target_sampled_at"] - candidate["arrival_at"]).abs()
        eligible_targets = targets[
            (delta <= tolerance)
            & (targets["target_sampled_at"] > candidate["as_of"])
            & (targets["target_fetched_at"] <= candidate["arrival_at"])
        ].copy()
        if eligible_targets.empty:
            unmatched = candidate.copy()
            unmatched["target_observed_at"] = pd.NaT
            unmatched["target_fetched_at"] = pd.NaT
            unmatched["target_sampled_at"] = pd.NaT
            unmatched["target_status"] = None
            matched.append(unmatched)
            continue
        eligible_targets["_delta"] = delta.loc[eligible_targets.index]
        nearest = eligible_targets["_delta"].min()
        selected = (
            eligible_targets[eligible_targets["_delta"] == nearest]
            .sort_values("target_fetched_at")
            .iloc[-1]
        )
        matched.append(pd.concat([candidate, selected.drop(labels="_delta")]))
    if matched:
        joined = pd.DataFrame(matched).reset_index(drop=True)
    else:
        # A lot with no fresh binary state produces zero issue rows. Preserve a
        # typed, column-complete empty frame so the caller can return no examples.
        joined = issue.copy()
        joined["target_observed_at"] = pd.Series(dtype="datetime64[ns, UTC]")
        joined["target_fetched_at"] = pd.Series(dtype="datetime64[ns, UTC]")
        joined["target_sampled_at"] = pd.Series(dtype="datetime64[ns, UTC]")
        joined["target_status"] = pd.Series(dtype="object")
    for column in ("target_observed_at", "target_fetched_at", "target_sampled_at"):
        joined[column] = pd.to_datetime(joined[column], utc=True)
    joined = joined[
        joined["target_status"].isin(LABELS) & (joined["target_sampled_at"] > joined["as_of"])
    ]
    return joined.assign(lot_id=lot["lot_id"].iat[0]), slots, eligible


def build_examples(
    obs: pd.DataFrame, horizon_minutes: int, issue_stride_minutes: int | None = None
) -> pd.DataFrame:
    """Build the training rows for one horizon.

    For each lot it picks issue times, uses only the observations known at that time to build the
    inputs, and uses the later observation (about `horizon` minutes after) as the answer. The answer
    is 1 for AVAILABLE or LIMITED and 0 for FULL; gaps, UNKNOWN and CLOSED give no label.
    """
    horizon = pd.to_timedelta(horizon_minutes, unit="min")
    parts = [_lot_examples(lot, horizon, issue_stride_minutes) for _, lot in obs.groupby("lot_id")]
    rows = pd.concat([p[0] for p in parts], ignore_index=True)
    local = rows["arrival_at"].dt.tz_convert(TIMEZONE)
    hour = local.dt.hour + local.dt.minute / 60
    examples = pd.DataFrame(
        {
            "lot_id": rows["lot_id"],
            "as_of": rows["as_of"],
            "target_observed_at": rows["target_observed_at"],
            "target_fetched_at": rows["target_fetched_at"],
            "target_sampled_at": rows["target_sampled_at"],
            "target_hour": local.dt.hour,
            "target_weekday": local.dt.weekday,
            "target_hour_sin": np.sin(2 * np.pi * hour / 24),
            "target_hour_cos": np.cos(2 * np.pi * hour / 24),
            "target_is_friday": (local.dt.weekday == 4).astype(float),
            "target_is_saturday": (local.dt.weekday == 5).astype(float),
            "cur_available": rows["state_status"].map(LABELS).astype(int),
            "cur_limited": (rows["state_status"] == "LIMITED").astype(int),
            "age_seconds": rows["age_seconds"],
            "status_duration_seconds": rows["status_duration_seconds"],
            "recent_available_share": rows["recent_available_share"],
            "target": rows["target_status"].map(LABELS).astype(int),
        }
    ).sort_values(["as_of", "lot_id"], ignore_index=True)
    # A lot whose recent window holds no known label falls back to its current state.
    examples["recent_available_share"] = examples["recent_available_share"].fillna(
        examples["cur_available"]
    )
    examples.attrs["issue_slots"] = sum(p[1] for p in parts)
    examples.attrs["eligible_issues"] = sum(p[2] for p in parts)
    return examples


def split_by_time(
    examples: pd.DataFrame, embargo_minutes: int = EMBARGO_MINUTES
) -> dict[str, pd.DataFrame]:
    """Split the examples into four groups in time order: train, validation, calibration and holdout.

    Rows whose answer reaches into the next group are removed (purged), so no group sees the future
    of another.
    """
    start, end = examples["as_of"].min(), examples["as_of"].max()
    cumulative = np.cumsum((0.0, *PARTITION_FRACTIONS[:-1]))
    bounds = [start + (end - start) * float(f) for f in cumulative]
    target_time = (
        examples["target_sampled_at"]
        if "target_sampled_at" in examples.columns
        else examples["target_observed_at"]
    )
    parts: dict[str, pd.DataFrame] = {}
    for i, name in enumerate(PARTITIONS):
        inside = examples["as_of"] >= bounds[i]
        if i + 1 < len(PARTITIONS):
            limit = bounds[i + 1]
            inside &= examples["as_of"] < limit - pd.to_timedelta(embargo_minutes, unit="min")
            inside &= target_time < limit
            # A label not received by the next partition boundary is unavailable for fitting.
            inside &= examples["target_fetched_at"] < limit
        parts[name] = examples[inside].reset_index(drop=True)
    return parts


class _Frequency:
    """A model that predicts the past share of "available" for a group of similar rows.

    It uses groups of increasing detail (for example lot, then lot and weekday, then lot, weekday
    and hour). If the detailed group was never seen, it falls back to a coarser one.
    """

    def __init__(self, levels: list[list[str]], prior_weight: float = 5.0) -> None:
        """Set up the smoothed frequency model. `levels` lists the key groups to use, from the
        coarsest to the most specific, and `prior_weight` is how strongly the overall rate pulls
        small groups toward it.
        """
        self.levels = levels  # coarsest first
        self.prior_weight = prior_weight

    def fit(self, train: pd.DataFrame) -> _Frequency:
        """Learn the overall availability rate and, for each key group, a smoothed rate (the
        group's positives plus the prior, divided by its count plus the prior weight).
        """
        self.overall = float(train["target"].mean())
        self.tables = []
        for keys in self.levels:
            grouped = train.groupby(keys)["target"].agg(["sum", "count"])
            self.tables.append(
                (grouped["sum"] + self.prior_weight * self.overall)
                / (grouped["count"] + self.prior_weight)
            )
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Return a probability for each row: start from the overall rate, then replace it with the
        rate of each group that was seen, from coarse to detailed. The most detailed known group
        wins.
        """
        probs = np.full(len(df), self.overall)
        if not self.levels:
            return probs
        for keys, table in zip(self.levels, self.tables, strict=True):
            index = pd.MultiIndex.from_frame(df[keys]) if len(keys) > 1 else df[keys[0]]
            found = table.reindex(index).to_numpy(dtype=float)
            probs = np.where(np.isnan(found), probs, found)
        return probs


class _Persistence:
    """A baseline that predicts the future will be the same as now: available now means available
    later.
    """

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Return the current availability (0 or 1) as the prediction."""
        return df["cur_available"].to_numpy(dtype=float)


class _AlwaysAvailable:
    """A baseline that always says the lot will be available."""

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Return probability 1.0 for every row."""
        return np.ones(len(df), dtype=float)


class _RecencyFrequency:
    """Like the frequency model, but newer observations count more (exponentially). If a key was not
    seen, it uses the overall rate.
    """

    def __init__(self, keys: list[str], half_life_days: float = 14.0) -> None:
        """Set up a frequency model that gives newer observations more weight. `half_life_days` is
        the age at which an observation's weight halves.
        """
        self.keys = keys
        self.half_life_days = half_life_days

    def fit(self, train: pd.DataFrame) -> _RecencyFrequency:
        """Learn the recency-weighted availability rate for each key and overall; weights fall by
        half every `half_life_days`.
        """
        latest = train["as_of"].max()
        age_days = (latest - train["as_of"]).dt.total_seconds() / 86400
        weights = np.power(0.5, age_days / self.half_life_days)
        work = train[self.keys + ["target"]].copy()
        work["weighted_positive"] = work["target"].to_numpy() * weights
        work["weight"] = weights
        self.overall = float(work["weighted_positive"].sum() / work["weight"].sum())
        self.table = work.groupby(self.keys).agg(
            weighted_positive=("weighted_positive", "sum"), weight=("weight", "sum")
        )
        self.table["rate"] = self.table["weighted_positive"] / self.table["weight"]
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Probability for each row: the recency-weighted rate of its key, or the overall rate when
        the key was not seen.
        """
        index = pd.MultiIndex.from_frame(df[self.keys]) if len(self.keys) > 1 else df[self.keys[0]]
        rates = self.table["rate"].reindex(index).to_numpy(dtype=float)
        return np.where(np.isnan(rates), self.overall, rates)


class _Classifier:
    """Wrapper that makes a scikit-learn estimator behave like the other candidates (fit, then
    predict a probability), using the given feature columns.
    """

    def __init__(self, estimator: Any, features: list[str]) -> None:
        """Keep the estimator and the names of the feature columns it uses."""
        self.estimator = estimator
        self.features = features

    def fit(self, train: pd.DataFrame) -> _Classifier:
        """Train the estimator. If the training target has only one class, the estimator is skipped
        and that constant rate is predicted instead.
        """
        self.constant = float(train["target"].mean()) if train["target"].nunique() < 2 else None
        if self.constant is None:
            self.estimator.fit(train[self.features].to_numpy(dtype=float), train["target"])
        return self

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        """Probability of availability for each row (the constant rate when the estimator was
        skipped).
        """
        if self.constant is not None:
            return np.full(len(df), self.constant)
        return self.estimator.predict_proba(df[self.features].to_numpy(dtype=float))[:, 1]


def _hgb(features: list[str]) -> _Classifier:
    """Build a gradient-boosting classifier for the features. Early stopping is off, because it
    would take a random, non-chronological validation set out of the training data.
    """
    # early_stopping would carve a random, non-chronological validation set out of train.
    estimator = HistGradientBoostingClassifier(
        max_iter=100, max_leaf_nodes=15, learning_rate=0.1, early_stopping=False, random_state=42
    )
    return _Classifier(estimator, features)


def _fit_candidates(train: pd.DataFrame) -> dict[str, Any]:
    """Fit all candidate models on the training data: simple baselines (always available,
    persistence), frequency models of increasing detail, a direct Markov model, and the
    classifiers (logistic regression, random forest, gradient boosting).
    """
    return {
        "always_available": _AlwaysAvailable(),
        "global_empirical": _Frequency([]).fit(train),
        "per_lot_empirical": _Frequency([["lot_id"]]).fit(train),
        "weekday_hour_empirical": _Frequency([["target_weekday", "target_hour"]]).fit(train),
        "recency_weighted": _RecencyFrequency(["lot_id"]).fit(train),
        "hierarchical_smoothed": _Frequency(
            [
                ["target_weekday", "target_hour"],
                ["lot_id"],
                ["lot_id", "target_weekday", "target_hour"],
            ]
        ).fit(train),
        "persistence": _Persistence(),
        "seasonal_mean": _Frequency([["lot_id"], ["lot_id", "target_weekday", "target_hour"]]).fit(
            train
        ),
        # Direct Markov: transition frequency from the current state to the state at the horizon.
        "markov": _Frequency([["cur_available"], ["lot_id", "cur_available", "cur_limited"]]).fit(
            train
        ),
        "logistic_regression": _Classifier(
            make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)), FEATURES
        ).fit(train),
        "random_forest": _Classifier(
            RandomForestClassifier(
                n_estimators=100, max_depth=8, min_samples_leaf=20, n_jobs=1, random_state=42
            ),
            FEATURES,
        ).fit(train),
        "hgb": _hgb(FEATURES).fit(train),
    }


def _logit(p: np.ndarray) -> np.ndarray:
    """Turn probabilities into log-odds (log(p / (1 - p))), after keeping them slightly away from 0 and
    1. Returned as a column.
    """
    p = np.clip(p, 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p)).reshape(-1, 1)


def _fit_sigmoid(probs: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Learn a small correction (a slope and an intercept, called Platt scaling) that makes a model's
    probabilities more honest.

    If the data has only one class, no correction is made.
    """
    if len(np.unique(y)) < 2:
        return 1.0, 0.0
    model = LogisticRegression(C=1e6, max_iter=1000).fit(_logit(probs), y)
    return float(model.coef_[0, 0]), float(model.intercept_[0])


def _apply_sigmoid(probs: np.ndarray, calibrator: tuple[float, float]) -> np.ndarray:
    """Apply a fitted calibrator (slope and intercept) to probabilities, returning the calibrated
    probabilities.
    """
    slope, intercept = calibrator
    return 1 / (1 + np.exp(-(slope * _logit(probs)[:, 0] + intercept)))


def _brier(y: np.ndarray, probs: np.ndarray) -> float:
    """Calculate the Brier score: the average of (predicted probability - real outcome) squared. Lower
    is better.
    """
    return float(np.mean((probs - y) ** 2))


def run_partitions(parts: dict[str, pd.DataFrame], horizon_minutes: int) -> dict[str, Any]:
    """Run the whole comparison on the four time groups.

    1. Train all candidate models on the train group. 2. Pick the best model and the best baseline
    by Brier score on the validation group. 3. Learn a probability correction for each model on the
    calibration group. 4. Report the final scores on the holdout group, which is used only once and
    never used to choose anything.
    """
    train, validation, calibration, holdout = (parts[name] for name in PARTITIONS)
    models = _fit_candidates(train)

    y_val = validation["target"].to_numpy()
    validation_scores = {n: _brier(y_val, m.predict(validation)) for n, m in models.items()}
    best_model = min(CANDIDATES, key=lambda n: (validation_scores[n], CANDIDATES.index(n)))
    best_baseline = min(BASELINES, key=lambda n: (validation_scores[n], BASELINES.index(n)))

    y_cal = calibration["target"].to_numpy()
    calibrators = {n: _fit_sigmoid(m.predict(calibration), y_cal) for n, m in models.items()}

    ablation = []
    for set_name, features in (("temporal_only", TEMPORAL_FEATURES), ("full", FEATURES)):
        probs = _hgb(features).fit(train).predict(validation)
        ablation.append(
            {
                "feature_set": set_name,
                "partition": "validation",
                "brier_score": _brier(y_val, probs),
            }
        )

    y = holdout["target"].to_numpy()
    results: dict[str, dict[str, Any]] = {}
    for name, model in models.items():
        started = time.perf_counter()
        probs = _apply_sigmoid(model.predict(holdout), calibrators[name])
        elapsed = time.perf_counter() - started
        results[name] = {
            **evaluate_model(name, y, probs),
            "raw_brier_score": _brier(y, model.predict(holdout)),
            "inference_ms_per_1000": elapsed * 1000 / len(holdout) * 1000,
        }
    baseline_brier = results[best_baseline]["brier_score"]
    for metrics in results.values():
        skill = 1 - metrics["brier_score"] / max(baseline_brier, 1e-12)
        metrics["baseline_improvement"] = skill
        metrics["brier_skill_score_vs_best_baseline"] = skill
        metrics["holdout_available_rate"] = float(y.mean())
        metrics["holdout_full_rate"] = float(1 - y.mean())

    artifact = pickle.dumps((models[best_model], calibrators[best_model]), protocol=5)
    return {
        "horizon_minutes": horizon_minutes,
        "best_model": best_model,
        "best_baseline": best_baseline,
        "validation_scores": validation_scores,
        "calibration_method": "sigmoid",
        "calibrators": calibrators,
        "results": results,
        "baseline_brier": baseline_brier,
        "baseline_improvement": results[best_model]["baseline_improvement"],
        "ablation": ablation,
        "artifact_sha256": hashlib.sha256(artifact).hexdigest(),
        "periods": {
            name: {
                "start": part["as_of"].min().isoformat(),
                "end": part["as_of"].max().isoformat(),
                "rows": len(part),
            }
            for name, part in parts.items()
        },
        "n_train": len(train),
        "n_test": len(holdout),
        "chronological_holdout": True,
    }


def feature_schema_sha256() -> str:
    """Return a checksum of the model's input definition (features, labels, tolerances and time
    settings).

    A model trained with a different definition gets a different checksum and is rejected.
    """
    schema = {
        "input_integrity_version": 3,
        "features": FEATURES,
        "labels": LABELS,
        "target_tolerance_seconds": TARGET_TOLERANCE_SECONDS,
        "issue_offset_seconds": ISSUE_OFFSET_SECONDS,
        "max_state_age_seconds": MAX_STATE_AGE_SECONDS,
        "freshness_basis": "fetched_at; provider status duration remains observed_at based",
        "recent_window": RECENT_WINDOW,
        "timezone": TIMEZONE,
    }
    return hashlib.sha256(json.dumps(schema, sort_keys=True).encode()).hexdigest()


def dataset_sha256(obs: pd.DataFrame) -> str:
    """Return a checksum of the cleaned observations that the experiment really used, to show exactly
    which data was behind a report.
    """
    return hashlib.sha256(pd.util.hash_pandas_object(obs, index=False).to_numpy()).hexdigest()


def run_experiment(
    df: pd.DataFrame, horizon_minutes: int = 30, issue_stride_minutes: int | None = None
) -> dict[str, Any]:
    """Run the whole experiment for one horizon and return a report tied to its inputs.

    The report states the data origin (real or synthetic), the dataset and feature checksums, and
    the results. "calibration_verified" and "independent_review" start as False because only a human
    reviewer can set them. If there is no usable data, the report contains an "error" instead of
    results.
    """
    # Inspect raw provenance before filtering can discard synthetic or unproven rows.
    input_origin = provenance(df)
    obs = normalize(df)
    origin = provenance(obs) if input_origin == "real" else input_origin
    base: dict[str, Any] = {
        "provenance": origin,
        "synthetic_only": origin != "real",
        "horizon_minutes": horizon_minutes,
        "dataset_sha256": dataset_sha256(obs),
        "feature_schema_sha256": feature_schema_sha256(),
        "calibration_verified": False,  # requires independent review of this report
        "independent_review": False,
    }
    if obs.empty:
        return {**base, "error": "no labelled examples"}
    examples = build_examples(obs, horizon_minutes, issue_stride_minutes)
    if examples.empty:
        return {**base, "error": "no labelled examples"}
    parts = split_by_time(examples)
    if any(part.empty for part in parts.values()):
        return {**base, "error": "insufficient history for four partitions"}
    if parts["holdout"]["target"].nunique() < 2:
        return {**base, "error": "no label variation in holdout"}

    train = parts["train"]
    local = train["as_of"].dt.tz_convert(TIMEZONE)
    slots = train[["lot_id", "target_weekday", "target_hour"]].drop_duplicates()
    return {
        **base,
        **run_partitions(parts, horizon_minutes),
        "examples": len(examples),
        "coverage": len(examples) / examples.attrs["issue_slots"],
        "target_coverage": len(examples) / examples.attrs["eligible_issues"],
        "training_days_covered": int(local.dt.date.nunique()),
        "training_weekdays_covered": int(local.dt.weekday.nunique()),
        "hourly_coverage_fraction": len(slots) / (obs["lot_id"].nunique() * 7 * 24),
    }
