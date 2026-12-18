"""
Savitzky-Golay filter for semantic boundary detection.

Implements the SG filter using Vandermonde matrices and least-squares.
Used to smooth similarity signals and compute derivatives for
finding topic boundaries in text.
"""

from __future__ import annotations

import math
from typing import List

import numpy as np


def savitzky_golay_derivative(
    signal: np.ndarray,
    window: int = 5,
    poly_order: int = 3,
    deriv_order: int = 1,
) -> np.ndarray:
    """Apply Savitzky-Golay filter and return the nth derivative of the signal.

    Args:
        signal: 1D input signal array.
        window: Filter window size (must be odd, >= poly_order + 1).
        poly_order: Polynomial order for local fitting.
        deriv_order: Derivative order (0 = smoothing, 1 = first derivative).

    Returns:
        Filtered/differentiated signal of same shape as input.

    Raises:
        ValueError: If signal is shorter than window or parameters are invalid.
    """
    if len(signal) < window:
        raise ValueError(
            f"Signal length ({len(signal)}) must be >= window ({window})"
        )
    if window % 2 == 0:
        raise ValueError("Window must be odd")
    if poly_order >= window:
        raise ValueError("poly_order must be < window")

    half = window // 2
    # Build Vandermonde matrix for indices [-half, ..., 0, ..., half]
    indices = np.arange(-half, half + 1, dtype=np.float64)
    vander = np.vander(indices, N=poly_order + 1, increasing=True)

    # Least-squares solution: coeffs = (V^T V)^{-1} V^T
    coeffs = np.linalg.lstsq(vander, np.eye(window), rcond=None)[0]
    kernel = coeffs[deriv_order] * math.factorial(deriv_order)

    # Pad signal with reflected edges to avoid boundary artifacts, then trim
    padded = np.pad(signal, half, mode="reflect")
    convolved = np.convolve(padded, kernel[::-1], mode="same")
    result = convolved[half:-half] if half > 0 else convolved
    return result


def find_boundaries(
    similarities: np.ndarray,
    percentile_threshold: float = 20.0,
    min_distance: int = 2,
) -> List[int]:
    """Find topic boundaries in a similarity signal.

    Uses Savitzky-Golay filtering to find zero-crossings of the first
    derivative (local minima in similarity = topic shifts), filtered by
    a percentile threshold on raw similarity values.

    A minimum needs the smoothed signal to fall and then rise again. A fall
    that ends in a level stretch, or at the end of the signal, is not one.

    For short signals (< 5 values), falls back to simple percentile-based
    boundary detection.

    Args:
        similarities: Array of pairwise cosine similarities between adjacent items.
        percentile_threshold: Only keep boundaries where raw similarity
            is below this percentile (default 20th = genuinely low).
        min_distance: Minimum gap between boundaries.

    Returns:
        Sorted list of boundary indices.
    """
    if len(similarities) == 0:
        return []

    threshold = float(np.percentile(similarities, percentile_threshold))

    if len(similarities) < 5:
        bounds = [i for i in range(len(similarities)) if similarities[i] <= threshold]
        return _enforce_min_distance(bounds, min_distance)

    try:
        derivative = savitzky_golay_derivative(
            similarities, window=5, poly_order=3, deriv_order=1
        )
    except (ValueError, np.linalg.LinAlgError):
        bounds = [i for i in range(len(similarities)) if similarities[i] <= threshold]
        return _enforce_min_distance(bounds, min_distance)

    minima = _local_minima(derivative, zero_tol=_ZERO_TOL * float(np.max(np.abs(similarities))))

    bounds = [m for m in minima if m < len(similarities) and similarities[m] <= threshold]
    return _enforce_min_distance(bounds, min_distance)


# A derivative this small, relative to the largest value of the signal, is zero.
# Round-off in the filter is about 1e-16 of the signal, and similarities computed
# from float32 embeddings do not resolve differences below about 1e-7.
_ZERO_TOL = 1e-9


def _local_minima(derivative: np.ndarray, zero_tol: float) -> list[int]:
    """Indices where the derivative goes from negative to positive.

    The exact derivative is zero wherever the filter window is symmetric about
    its centre or constant. It is symmetric at both ends of every signal, which
    are padded by reflection. The computed value there is round-off, and its
    sign depends on the BLAS that built the filter kernel: negative with
    Accelerate on macOS, not negative with OpenBLAS on Linux x86-64. Comparing
    it with zero as it came gave different boundaries on different machines, so
    a value within ``zero_tol`` of zero counts as zero here.

    A run of zeros after a negative value is a minimum only if the derivative
    is positive after the run; the index reported is the first of the run. A
    run that reaches the end of the signal, or is followed by a negative value,
    is the signal levelling off, not turning back up.
    """
    values = np.where(np.abs(derivative) <= zero_tol, 0.0, derivative)
    n = len(values)
    minima: list[int] = []
    for i in range(1, n):
        if values[i - 1] < 0 and values[i] >= 0:
            after = i
            while after < n and values[after] == 0:
                after += 1
            if after < n and values[after] > 0:
                minima.append(i)
    return minima


def _enforce_min_distance(bounds: List[int], min_distance: int) -> List[int]:
    """Filter boundaries to enforce minimum distance between them."""
    if not bounds or min_distance <= 0:
        return bounds
    filtered = [bounds[0]]
    for b in bounds[1:]:
        if b - filtered[-1] >= min_distance:
            filtered.append(b)
    return filtered
