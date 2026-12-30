"""Serializable source-v2 preprocessing and bounded estimators for Phase 4."""
import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

from shared.feature_extraction import STATIC_FEATURES
from shared.process_metrics import PROCESS_FEATURES

FEATURE_COLUMNS = [*STATIC_FEATURES, *PROCESS_FEATURES, "recent_change_frequency"]
MODEL_NAMES = {"logistic_regression": "Logistic Regression", "random_forest": "Random Forest", "xgboost": "XGBoost"}


class SourceFeatureTransform(TransformerMixin, BaseEstimator):
    """Select only named measurements, retain missing values and log1p counts."""

    def fit(self, X, y=None):
        self._values(X)
        self.feature_names_in_ = np.asarray(FEATURE_COLUMNS, dtype=object)
        self.n_features_in_ = len(FEATURE_COLUMNS)
        return self

    def _values(self, X):
        if not isinstance(X, pd.DataFrame) or list(X.columns) != FEATURE_COLUMNS:
            raise ValueError("Expected the ordered source-v2 feature allowlist only")
        values = X.to_numpy(dtype=float)
        if np.isinf(values).any() or (values < 0).any():
            raise ValueError("Metrics must be nonnegative finite values or missing")
        return values

    def transform(self, X):
        # Unlike the inherited transform, log1p retains NaN for fitted imputation.
        return np.log1p(self._values(X))

    def get_feature_names_out(self, input_features=None):
        return np.asarray(FEATURE_COLUMNS, dtype=object)


def make_model(model_id, parameters, y_train, seed=42, threads=2):
    """Calculate weights from this fit's labels, including each inner fold."""
    if threads not in (1, 2):
        raise ValueError("Use one or two threads on the local laptop")
    labels = np.asarray(y_train)
    negatives, positives = int((labels == 0).sum()), int((labels == 1).sum())
    if not negatives or not positives or not np.isin(labels, [0, 1]).all():
        raise ValueError("Each fitting partition needs both binary classes")
    steps = [("features", SourceFeatureTransform()),
             ("imputer", SimpleImputer(strategy="median", keep_empty_features=True))]
    if model_id == "logistic_regression":
        steps.append(("scaler", StandardScaler()))
        classifier = LogisticRegression(C=parameters["C"], solver="liblinear", max_iter=2000,
                                        class_weight="balanced", random_state=seed)
    elif model_id == "random_forest":
        classifier = RandomForestClassifier(n_estimators=100, max_depth=parameters["max_depth"],
                                            min_samples_leaf=2, max_features="sqrt", class_weight="balanced",
                                            random_state=seed, n_jobs=threads)
    elif model_id == "xgboost":
        classifier = XGBClassifier(n_estimators=80, max_depth=parameters["max_depth"], learning_rate=0.05,
                                   min_child_weight=2, subsample=1.0, colsample_bytree=1.0,
                                   tree_method="hist", eval_metric="logloss", objective="binary:logistic",
                                   scale_pos_weight=negatives / positives, random_state=seed, n_jobs=threads)
    else:
        raise ValueError(f"Unknown model: {model_id}")
    return Pipeline([*steps, ("classifier", classifier)])
