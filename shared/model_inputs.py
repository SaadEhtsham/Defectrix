"""Explicit schema matching: corrected measurements must not change a v1 model's inputs."""
import pandas as pd

LEGACY_SCHEMA = "legacy-v1"
FEATURE_SCHEMA = "source-v2"


def model_input_frame(frame, features, model_schema=LEGACY_SCHEMA):
    if model_schema == LEGACY_SCHEMA and "legacy_model_features" in frame:
        raw = pd.DataFrame(frame["legacy_model_features"].tolist(), index=frame.index)
    else:
        if "feature_schema_version" in frame and not frame["feature_schema_version"].eq(model_schema).all():
            raise ValueError("Feature schema does not match model; rebuild data and retrain before using corrected inputs")
        raw = frame
    missing = [name for name in features if name not in raw]
    if missing or raw.reindex(columns=features).isna().any().any():
        raise ValueError(f"Missing model inputs for {model_schema}: {missing or 'unavailable values'}")
    return raw[features].copy()
