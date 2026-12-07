from collections.abc import Sequence


def largest_remainder(total: int, weights: Sequence[float]) -> list[int]:
    """
    Split ``total`` into integer parts proportional to ``weights``.

    Uses the largest remainder method, so the parts always add up to
    ``total`` (unless every weight is zero). A zero weight never gets a part.

    :param total: number to split, not negative.
    :param weights: non-negative proportions.
    :return: one integer per weight.
    """
    if total <= 0:
        return [0] * len(weights)
    weight_sum = sum(weights)
    if weight_sum <= 0:
        return [0] * len(weights)
    quotas = [total * weight / weight_sum for weight in weights]
    parts = [int(quota) for quota in quotas]
    missing = total - sum(parts)
    order = sorted(
        (index for index, weight in enumerate(weights) if weight > 0),
        key=lambda index: (-(quotas[index] - parts[index]), index),
    )
    for index in order[:missing]:
        parts[index] += 1
    return parts
