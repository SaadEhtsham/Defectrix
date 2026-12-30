"""Compatibility import; training and serving use the same transformations."""
from shared.feature_transforms import (PROCESS_FEATURES_TO_COMPRESS, PROCESS_FEATURE_CAPS,
                                      transform_model_features, scale_process_features)
