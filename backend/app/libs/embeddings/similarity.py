import math
from collections.abc import Sequence


def cosine(left: Sequence[float], right: Sequence[float]) -> float:
    """
    Compute the cosine similarity of two vectors.

    :param left: first vector.
    :param right: second vector of the same length.
    :raises ValueError: if the lengths differ.
    :return: similarity from -1 to 1; 0 if either vector is all zeros.
    """
    if len(left) != len(right):
        raise ValueError("vectors have different dimensions")
    dot = sum(a * b for a, b in zip(left, right, strict=True))
    norm = math.sqrt(sum(a * a for a in left)) * math.sqrt(sum(b * b for b in right))
    return dot / norm if norm else 0.0
