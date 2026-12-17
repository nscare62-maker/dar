"""Pure-NumPy Isolation Forest, StandardScaler, and Random Forest fallback.

Implements the Liu, Ting & Zhou (2008) Isolation Forest algorithm using only NumPy
so environments where scikit-learn Cython extensions are blocked by OS policy
still run genuine Isolation Forest training, persistence, and scoring.
"""

import math
from dataclasses import dataclass
from typing import List, Optional, Tuple

import numpy as np


EULER_GAMMA = 0.5772156649015329


def _c_factor(n: int) -> float:
    """Average path length of unsuccessful search in a Binary Search Tree of size n."""
    if n <= 1:
        return 0.0
    if n == 2:
        return 1.0
    return 2.0 * (math.log(n - 1) + EULER_GAMMA) - (2.0 * (n - 1) / n)


class NumpyStandardScaler:
    def __init__(self):
        self.mean_: Optional[np.ndarray] = None
        self.scale_: Optional[np.ndarray] = None

    def fit(self, X: np.ndarray) -> "NumpyStandardScaler":
        arr = np.asarray(X, dtype=np.float64)
        self.mean_ = np.mean(arr, axis=0)
        std = np.std(arr, axis=0)
        self.scale_ = np.where(std < 1e-8, 1.0, std)
        return self

    def transform(self, X: np.ndarray) -> np.ndarray:
        arr = np.asarray(X, dtype=np.float64)
        return (arr - self.mean_) / self.scale_

    def fit_transform(self, X: np.ndarray) -> np.ndarray:
        return self.fit(X).transform(X)


@dataclass
class _ITreeNode:
    size: int
    split_feature: Optional[int] = None
    split_value: Optional[float] = None
    left: Optional["_ITreeNode"] = None
    right: Optional["_ITreeNode"] = None


class NumpyIsolationForest:
    """Pure-NumPy Isolation Forest matching scikit-learn's decision_function contract."""

    def __init__(
        self,
        n_estimators: int = 150,
        max_samples: int = 256,
        contamination: float = 0.08,
        random_state: int = 42,
    ):
        self.n_estimators = n_estimators
        self.max_samples = max_samples
        self.contamination = contamination
        self.random_state = random_state
        self.trees_: List[_ITreeNode] = []
        self.sample_size_: int = 256
        self.offset_: float = -0.55

    def _build_tree(
        self,
        X: np.ndarray,
        depth: int,
        height_limit: int,
        rng: np.random.Generator,
    ) -> _ITreeNode:
        n_rows, n_cols = X.shape
        if depth >= height_limit or n_rows <= 1:
            return _ITreeNode(size=n_rows)

        # Pick random feature with variance
        perm = rng.permutation(n_cols)
        for feat in perm:
            col = X[:, feat]
            c_min = float(np.min(col))
            c_max = float(np.max(col))
            if c_max - c_min > 1e-9:
                split_val = float(rng.uniform(c_min, c_max))
                left_mask = col < split_val
                if np.any(left_mask) and not np.all(left_mask):
                    return _ITreeNode(
                        size=n_rows,
                        split_feature=int(feat),
                        split_value=split_val,
                        left=self._build_tree(X[left_mask], depth + 1, height_limit, rng),
                        right=self._build_tree(X[~left_mask], depth + 1, height_limit, rng),
                    )
        return _ITreeNode(size=n_rows)

    def _path_length(self, row: np.ndarray, node: _ITreeNode, depth: int) -> float:
        if node.left is None or node.right is None or node.split_feature is None:
            return depth + _c_factor(node.size)
        if row[node.split_feature] < node.split_value:
            return self._path_length(row, node.left, depth + 1)
        return self._path_length(row, node.right, depth + 1)

    def fit(self, X: np.ndarray) -> "NumpyIsolationForest":
        arr = np.asarray(X, dtype=np.float64)
        n_rows = arr.shape[0]
        self.sample_size_ = min(self.max_samples, n_rows)
        height_limit = max(1, int(math.ceil(math.log2(max(2, self.sample_size_)))))
        rng = np.random.default_rng(self.random_state)

        self.trees_ = []
        for _ in range(self.n_estimators):
            idx = rng.choice(n_rows, size=self.sample_size_, replace=False)
            self.trees_.append(self._build_tree(arr[idx], 0, height_limit, rng))

        raw_anom = self._raw_anomaly_scores(arr)
        self.offset_ = -float(np.quantile(raw_anom, 1.0 - self.contamination))
        return self

    def _raw_anomaly_scores(self, X: np.ndarray) -> np.ndarray:
        arr = np.asarray(X, dtype=np.float64)
        c_n = max(_c_factor(self.sample_size_), 1e-6)
        scores = np.empty(arr.shape[0], dtype=np.float64)
        for i in range(arr.shape[0]):
            row = arr[i]
            avg_depth = sum(self._path_length(row, tree, 0) for tree in self.trees_) / len(self.trees_)
            scores[i] = 2.0 ** (-avg_depth / c_n)
        return scores

    def decision_function(self, X: np.ndarray) -> np.ndarray:
        """Higher = more normal, negative = outlier (matching sklearn IsolationForest)."""
        raw_anom = self._raw_anomaly_scores(X)
        return -raw_anom - self.offset_


class NumpyPipeline:
    """Drop-in minimal Pipeline supporting fit(X), decision_function(X)."""

    def __init__(self, scaler: NumpyStandardScaler, iforest: NumpyIsolationForest):
        self.scaler = scaler
        self.iforest = iforest

    def fit(self, X: np.ndarray) -> "NumpyPipeline":
        scaled = self.scaler.fit_transform(X)
        self.iforest.fit(scaled)
        return self

    def decision_function(self, X: np.ndarray) -> np.ndarray:
        scaled = self.scaler.transform(X)
        return self.iforest.decision_function(scaled)


@dataclass
class _ClassTreeNode:
    prob_pos: float
    split_feature: Optional[int] = None
    split_value: Optional[float] = None
    left: Optional["_ClassTreeNode"] = None
    right: Optional["_ClassTreeNode"] = None


class NumpyRandomForestClassifier:
    """Lightweight pure-NumPy bagged shallow decision-tree classifier for optional labeled data."""

    def __init__(self, n_estimators: int = 40, max_depth: int = 5, random_state: int = 42):
        self.n_estimators = n_estimators
        self.max_depth = max_depth
        self.random_state = random_state
        self.trees_: List[_ClassTreeNode] = []

    @staticmethod
    def _gini(y: np.ndarray) -> float:
        if len(y) == 0:
            return 0.0
        p1 = float(np.mean(y == 1))
        return 1.0 - (p1 * p1 + (1.0 - p1) * (1.0 - p1))

    def _fit_tree(self, X: np.ndarray, y: np.ndarray, depth: int, rng: np.random.Generator) -> _ClassTreeNode:
        prob_pos = float(np.mean(y == 1)) if len(y) > 0 else 0.0
        if depth >= self.max_depth or len(y) < 4 or prob_pos in (0.0, 1.0):
            return _ClassTreeNode(prob_pos=prob_pos)

        n_cols = X.shape[1]
        k = max(1, int(math.sqrt(n_cols)))
        feat_candidates = rng.choice(n_cols, size=k, replace=False)

        best_gain = 0.0
        best_feat = None
        best_thresh = None
        parent_gini = self._gini(y)

        for feat in feat_candidates:
            col = X[:, feat]
            qs = np.unique(np.quantile(col, [0.25, 0.5, 0.75]))
            for thresh in qs:
                left_mask = col < thresh
                if np.sum(left_mask) < 2 or np.sum(~left_mask) < 2:
                    continue
                n = len(y)
                g_split = (
                    (np.sum(left_mask) / n) * self._gini(y[left_mask])
                    + (np.sum(~left_mask) / n) * self._gini(y[~left_mask])
                )
                gain = parent_gini - g_split
                if gain > best_gain:
                    best_gain = gain
                    best_feat = int(feat)
                    best_thresh = float(thresh)

        if best_feat is None:
            return _ClassTreeNode(prob_pos=prob_pos)

        mask = X[:, best_feat] < best_thresh
        return _ClassTreeNode(
            prob_pos=prob_pos,
            split_feature=best_feat,
            split_value=best_thresh,
            left=self._fit_tree(X[mask], y[mask], depth + 1, rng),
            right=self._fit_tree(X[~mask], y[~mask], depth + 1, rng),
        )

    def _predict_row(self, row: np.ndarray, node: _ClassTreeNode) -> float:
        if node.left is None or node.right is None or node.split_feature is None:
            return node.prob_pos
        if row[node.split_feature] < node.split_value:
            return self._predict_row(row, node.left)
        return self._predict_row(row, node.right)

    def fit(self, X: np.ndarray, y: np.ndarray) -> "NumpyRandomForestClassifier":
        arr = np.asarray(X, dtype=np.float64)
        labels = np.asarray(y, dtype=int)
        rng = np.random.default_rng(self.random_state)
        self.trees_ = []
        n = arr.shape[0]
        for _ in range(self.n_estimators):
            idx = rng.choice(n, size=n, replace=True)
            self.trees_.append(self._fit_tree(arr[idx], labels[idx], 0, rng))
        return self

    def predict_proba(self, X: np.ndarray) -> np.ndarray:
        arr = np.asarray(X, dtype=np.float64)
        probs = np.empty((arr.shape[0], 2), dtype=np.float64)
        for i in range(arr.shape[0]):
            p1 = sum(self._predict_row(arr[i], t) for t in self.trees_) / len(self.trees_)
            probs[i, 0] = 1.0 - p1
            probs[i, 1] = p1
        return probs
