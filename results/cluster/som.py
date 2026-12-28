"""The self-organizing map."""

from __future__ import annotations

import numpy as np

from results.cluster.params import (
    SOM_INIT_RANDOM,
    SOM_MAX_SIDE,
    SOM_TRAIN_SEQUENTIAL,
    som_batch_sigma,
)


def _principal_axes(X):
    """Return the mean and the first two principal axes of ``X``.

    Args:
        X (np.ndarray): Data matrix (n_samples, n_features).

    Returns:
        tuple: ``(mean, variances, axes)`` where ``variances`` holds the two
            largest eigenvalues of the covariance matrix (zero when the data
            has fewer directions) and ``axes`` is a (2, n_features) array of
            the matching unit eigenvectors, each signed so its largest
            component is positive and the result is the same on every machine.
    """
    X = np.asarray(X, dtype=np.float64)
    n, d = X.shape
    mean = X.mean(axis=0) if n else np.zeros(d)
    variances = np.zeros(2)
    axes = np.zeros((2, d))
    if n < 2 or d < 1:
        return mean, variances, axes
    cov = np.atleast_2d(np.cov(X, rowvar=False))
    vals, vecs = np.linalg.eigh(cov)
    order = np.argsort(vals)[::-1][:2]
    for i, j in enumerate(order):
        v = vecs[:, j]
        if v[np.argmax(np.abs(v))] < 0:
            v = -v
        variances[i] = max(float(vals[j]), 0.0)
        axes[i] = v
    return mean, variances, axes


def som_auto_shape(X):
    """Choose a map's rows and columns from the data (SOM Toolbox rule).

    The map gets about 5·√n neurons for n particles, and its sides are in the
    ratio of the spread along the first two principal components, so the long
    side follows the direction the particles vary most. Each side is kept
    between 3 and :data:`SOM_MAX_SIDE`.

    Args:
        X (np.ndarray): Data matrix (n_samples, n_features).

    Returns:
        tuple[int, int]: ``(rows, cols)`` with ``rows >= cols``.
    """
    n = len(X)
    units = 5.0 * np.sqrt(max(n, 1))
    _, variances, _ = _principal_axes(X)
    ratio = 1.0
    if variances[1] > 0:
        ratio = float(np.sqrt(variances[0] / variances[1]))
    cols = int(round(np.sqrt(units / ratio)))
    cols = min(max(cols, 3), SOM_MAX_SIDE)
    rows = int(round(units / cols))
    rows = min(max(rows, 3), SOM_MAX_SIDE)
    return max(rows, cols), min(rows, cols)


class SelfOrganizingMap:
    def __init__(self, rows, cols, n_features, sigma=1.0, lr=0.5, n_iter=2000,
                 random_state=42, init=SOM_INIT_RANDOM,
                 training=SOM_TRAIN_SEQUENTIAL, rounds=20):
        rng = np.random.RandomState(random_state)
        self.weights = rng.randn(rows * cols, n_features).astype(np.float32)
        self.rows = rows
        self.cols = cols
        self.sigma = sigma
        self.lr = lr
        self.n_iter = n_iter
        self.init = init
        self.training = training
        self.rounds = max(int(rounds), 1)
        ri, ci = np.meshgrid(np.arange(rows), np.arange(cols), indexing='ij')
        self._coords = np.column_stack([ri.ravel(), ci.ravel()]).astype(np.float32)

    def fit(self, X, progress_cb=None, snapshot_every=0):
        """Train the SOM, optionally reporting live convergence snapshots.

        Args:
            X (np.ndarray): Training data (n_samples, n_features).
            progress_cb (callable or None): Optional callback invoked as
                ``progress_cb(t, n_iter, weights_copy)`` every
                ``snapshot_every`` iterations (and once at the end), where
                ``t`` is the current iteration index and ``weights_copy`` is a
                detached copy of the neuron weights for safe cross-thread use.
            snapshot_every (int): Emit a snapshot every this many iterations.
                ``0`` disables snapshots (callback still fires once at the end).

        Returns:
            SelfOrganizingMap: self.
        """
        X = np.asarray(X, dtype=np.float32)
        if str(self.init).startswith('Linear'):
            self.weights = self.linear_weights(X)
        if str(self.training).startswith('Batch'):
            return self._fit_batch(X, progress_cb)
        n = len(X)
        rng = np.random.RandomState(42)
        idx_seq = rng.randint(0, n, self.n_iter)
        for t, idx in enumerate(idx_seq):
            frac = t / max(self.n_iter - 1, 1)
            lr_t = self.lr * np.exp(-frac * 4)
            sig_t = max(self.sigma * np.exp(-frac * 3), 0.3)
            x = X[idx]
            diff = self.weights - x
            bmu = int(np.argmin(np.sum(diff ** 2, axis=1)))
            gd2 = np.sum((self._coords - self._coords[bmu]) ** 2, axis=1)
            h = np.exp(-gd2 / (2 * sig_t ** 2))
            self.weights += lr_t * h[:, None] * (-diff)
            if (progress_cb is not None and snapshot_every > 0
                    and t > 0 and t % snapshot_every == 0):
                progress_cb(t, self.n_iter, self.weights.copy())
        if progress_cb is not None:
            progress_cb(self.n_iter, self.n_iter, self.weights.copy())
        return self

    def _fit_batch(self, X, progress_cb=None):
        """Train in rounds that use every particle (batch SOM).

        Each round, every particle finds its closest neuron. Each neuron then
        moves to the average of all particles, each weighted by a Gaussian of
        the grid distance between the neuron and that particle's closest
        neuron. The width starts at :func:`som_batch_sigma` and shrinks
        linearly to 1 over the rounds, so early rounds order the whole map and
        late rounds fine-tune it. The Gaussian is split into a row part and a
        column part, so the neighbourhood is never built as a full
        neuron-by-neuron matrix. A neuron with no weight near it keeps its
        place. No random numbers are used, so the same data always gives the
        same map.

        Args:
            X (np.ndarray): Training data (n_samples, n_features), float32.
            progress_cb (callable or None): Called as
                ``progress_cb(round, rounds, weights_copy)`` after every round.

        Returns:
            SelfOrganizingMap: self.
        """
        Xd = np.asarray(X, dtype=np.float64)
        m, d = self.rows * self.cols, Xd.shape[1]
        start = som_batch_sigma(self.rows, self.cols)
        self.sigma = start
        r_idx = np.arange(self.rows, dtype=np.float64)
        c_idx = np.arange(self.cols, dtype=np.float64)
        w = self.weights.astype(np.float64)
        for t in range(self.rounds):
            frac = t / max(self.rounds - 1, 1)
            sig = start + (1.0 - start) * frac
            bmu = self._nearest(Xd, w)
            counts = np.bincount(bmu, minlength=m).astype(np.float64)
            sums = np.empty((m, d))
            for j in range(d):
                sums[:, j] = np.bincount(bmu, weights=Xd[:, j], minlength=m)
            hr = np.exp(-(r_idx[:, None] - r_idx[None, :]) ** 2 / (2 * sig ** 2))
            hc = np.exp(-(c_idx[:, None] - c_idx[None, :]) ** 2 / (2 * sig ** 2))
            num = np.tensordot(hr, sums.reshape(self.rows, self.cols, d), axes=(1, 0))
            num = np.tensordot(num, hc, axes=(1, 1)).transpose(0, 2, 1).reshape(m, d)
            den = (hr @ counts.reshape(self.rows, self.cols) @ hc.T).reshape(m)
            ok = den > 1e-12
            w[ok] = num[ok] / den[ok, None]
            if progress_cb is not None:
                progress_cb(t + 1, self.rounds, w.astype(np.float32))
        self.weights = w.astype(np.float32)
        return self

    def map_quality(self, X, chunk=2048):
        """Measure how well the trained map fits ``X`` and whether it is twisted.

        * Quantization error (QE): the mean Euclidean distance from each
          particle to its closest neuron. Lower means the neurons sit closer
          to the particles. It is in the units of the clustered matrix, so it
          compares maps trained on the same data and scaling only.
        * Topographic error (TE): the share of particles whose closest and
          second-closest neurons are not next to each other on the grid (the
          four neighbours above, below, left and right). 0 means the map keeps
          the data's neighbourhoods everywhere; a high value means it is
          folded or twisted.

        Args:
            X (np.ndarray): The data the map was trained on.
            chunk (int): Rows handled at once, to bound memory.

        Returns:
            dict: ``{'qe': float, 'te': float}``; NaN when the map has fewer
                than two neurons or ``X`` is empty.
        """
        X = np.asarray(X, dtype=np.float64)
        w = self.weights.astype(np.float64)
        if len(X) == 0 or len(w) < 2:
            return {'qe': float('nan'), 'te': float('nan')}
        w_sq = np.einsum('ij,ij->i', w, w)
        wt = np.ascontiguousarray(w.T)
        dist_sum = 0.0
        twisted = 0
        for a in range(0, len(X), chunk):
            xb = X[a:a + chunk]
            d = xb @ wt
            d *= -2.0
            d += w_sq
            two = np.argpartition(d, 1, axis=1)[:, :2]
            pick = np.take_along_axis(d, two, axis=1)
            order = np.argsort(pick, axis=1)
            two = np.take_along_axis(two, order, axis=1)
            best = np.take_along_axis(d, two[:, :1], axis=1)[:, 0]
            x_sq = np.einsum('ij,ij->i', xb, xb)
            dist_sum += float(np.sqrt(np.maximum(best + x_sq, 0.0)).sum())
            r, c = two // self.cols, two % self.cols
            grid_steps = np.abs(r[:, 0] - r[:, 1]) + np.abs(c[:, 0] - c[:, 1])
            twisted += int(np.count_nonzero(grid_steps != 1))
        return {'qe': dist_sum / len(X), 'te': twisted / len(X)}

    @staticmethod
    def _nearest(X, w, chunk=2048):
        """Return the closest neuron for every row of ``X``.

        Args:
            X (np.ndarray): Data (n_samples, n_features), float64.
            w (np.ndarray): Neuron weights (n_neurons, n_features), float64.
            chunk (int): Rows handled at once, to bound memory.

        Returns:
            np.ndarray: Neuron index per row.
        """
        w_sq = np.einsum('ij,ij->i', w, w)
        wt = np.ascontiguousarray(w.T)
        out = np.empty(len(X), dtype=np.int64)
        for a in range(0, len(X), chunk):
            dist = X[a:a + chunk] @ wt
            dist *= -2.0
            dist += w_sq
            out[a:a + chunk] = dist.argmin(axis=1)
        return out

    def linear_weights(self, X):
        """Lay the grid flat on the plane of the first two principal components.

        Each neuron starts at the data mean plus its grid position times the
        spread along each component: grid positions run from -1 to 1 along
        each side, and each component is scaled by its standard deviation.
        The longer side of the map follows the first component. With only one
        direction in the data, the map is laid along it alone.

        Args:
            X (np.ndarray): Training data (n_samples, n_features).

        Returns:
            np.ndarray: Starting weights, shape (rows * cols, n_features).
        """
        mean, variances, axes = _principal_axes(X)
        spans = axes * np.sqrt(variances)[:, None]
        r = np.linspace(-1.0, 1.0, self.rows) if self.rows > 1 else np.zeros(1)
        c = np.linspace(-1.0, 1.0, self.cols) if self.cols > 1 else np.zeros(1)
        rr, cc = np.meshgrid(r, c, indexing='ij')
        rr, cc = rr.ravel(), cc.ravel()
        long_pos, short_pos = (rr, cc) if self.rows >= self.cols else (cc, rr)
        w = mean[None, :] + long_pos[:, None] * spans[0] + short_pos[:, None] * spans[1]
        return w.astype(np.float32)

    def predict(self, X):
        X = np.asarray(X, dtype=np.float32)
        out = []
        for x in X:
            diff = self.weights - x
            out.append(int(np.argmin(np.sum(diff ** 2, axis=1))))
        return np.array(out)

    def get_weights(self):
        return self.weights.copy()


    def get_u_matrix(self):
        """Compute the U-matrix: mean Euclidean distance from each neuron to
        its 8-connected grid neighbours. High values mark cluster boundaries
        (neighbouring neurons have very different weight vectors), low values
        mark cluster interiors.

        Returns:
            np.ndarray: 2-D array of shape (rows, cols), one mean-distance
            value per neuron. Values are NOT normalised — use the sequential
            colormap to render them.
        """
        w_grid = self.weights.reshape(self.rows, self.cols, -1)
        u = np.zeros((self.rows, self.cols), dtype=np.float32)
        for r in range(self.rows):
            for c in range(self.cols):
                dists = []
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        if dr == 0 and dc == 0:
                            continue
                        nr, nc = r + dr, c + dc
                        if 0 <= nr < self.rows and 0 <= nc < self.cols:
                            dists.append(np.linalg.norm(
                                w_grid[r, c] - w_grid[nr, nc]))
                u[r, c] = float(np.mean(dists)) if dists else 0.0
        return u


SelfOrganizingMap.__module__, SelfOrganizingMap.__qualname__ = 'results.cluster.dialog', '_SOM'
"""The name that saved projects hold (see :mod:`results.cluster.dialog`)."""
