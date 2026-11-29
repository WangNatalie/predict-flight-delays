"""Isotonic calibration fit on validation scores."""

import numpy as np
from sklearn.isotonic import IsotonicRegression


def fit(p_val: np.ndarray, y_val: np.ndarray) -> IsotonicRegression:
    return IsotonicRegression(out_of_bounds="clip", y_min=0, y_max=1).fit(p_val, y_val)
