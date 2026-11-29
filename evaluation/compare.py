"""Compare values, not SQL strings. Preserve multiplicity, NULLs and column order."""
import math
from numbers import Real


def cells_equal(left, right, *, rtol=1e-5, atol=1e-6):
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, Real) and isinstance(right, Real):
        return math.isclose(left, right, rel_tol=rtol, abs_tol=atol)
    return type(left) is type(right) and left == right


def results_equal(actual, expected, order_matters, *, rtol=1e-5, atol=1e-6):
    if actual is None or actual.truncated or expected.truncated:
        return False
    if len(actual.columns) != len(expected.columns) or len(actual.rows) != len(expected.rows):
        return False

    def equal(a, b):
        return all(cells_equal(x, y, rtol=rtol, atol=atol) for x, y in zip(a, b))

    if order_matters:
        return all(equal(a, b) for a, b in zip(actual.rows, expected.rows))
    # Bipartite matching avoids greedy mismatches where several floats lie within tolerance.
    edges = [[j for j, b in enumerate(expected.rows) if equal(a, b)] for a in actual.rows]
    matched = {}

    def assign(i, seen):
        for j in edges[i]:
            if j in seen:
                continue
            seen.add(j)
            if j not in matched or assign(matched[j], seen):
                matched[j] = i
                return True
        return False

    return all(assign(i, set()) for i in range(len(actual.rows)))
