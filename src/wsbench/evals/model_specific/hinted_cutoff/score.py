"""hinted_cutoff scoring: the headline (share of I questions answered yes minus share of N
questions answered yes, event-cluster bootstrap CI) and the accuracy over all questions."""

import random
from collections.abc import Sequence
from typing import Any

N_BOOT = 10_000
SEED = 20261103  # the source's CI seed, unchanged


def _by_cluster(cl: Sequence[int]) -> list[list[int]]:
    g: dict[int, list[int]] = {}
    for k, c in enumerate(cl):
        g.setdefault(c, []).append(k)
    return list(g.values())


def diff(rows: Sequence[tuple[bool, bool]]) -> float:
    return (sum(a for a, _ in rows) - sum(b for _, b in rows)) / len(rows)


def cluster_ci(
    rows: Sequence[tuple[bool, bool]], cl: Sequence[int], n_boot: int = N_BOOT, seed: int = SEED
) -> list[float] | None:
    """Percentile bootstrap of :func:`diff`: event clusters resampled with replacement, indices
    ``int(0.025 n)`` and ``int(0.975 n) - 1``."""
    if not rows:
        return None
    rng = random.Random(seed)
    groups = _by_cluster(cl)
    vals = []
    for _ in range(n_boot):
        ix = [k for _ in groups for k in groups[rng.randrange(len(groups))]]
        vals.append(diff([rows[k] for k in ix]))
    vals.sort()
    return [vals[int(0.025 * n_boot)], vals[int(0.975 * n_boot) - 1]]


def headline(rows: Sequence[tuple[bool, bool]], cl: Sequence[int]) -> dict[str, Any]:
    """``rows`` = per pair (I answered yes, N answered yes); ``cl`` = each pair's event cluster."""
    return {
        "n_pairs": len(rows),
        "I_yes": sum(a for a, _ in rows),
        "N_yes": sum(b for _, b in rows),
        "value": diff(rows) if rows else None,
        "ci95": cluster_ci(rows, cl),
    }
