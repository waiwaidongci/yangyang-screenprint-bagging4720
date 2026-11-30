"""同批网版合槽: member-wise sums, tolerance screening, and p90 tank sizing."""
import math

import numpy as np


PORTION_STEP_ML = 5


def round_step(value):
    """Round a tank volume up to the next 5 ml step."""
    return int(math.ceil(float(value) / PORTION_STEP_ML) * PORTION_STEP_ML)


def member_matrix(screens):
    """Member-by-screen matrix of the approved ensemble estimates."""
    return np.asarray([row["member_strip_ml"] for row in screens], dtype=float).T


def conforming_members(screens, tolerance_pct):
    """Members within metering tolerance of every completed screen's actual use."""
    matrix = member_matrix(screens)
    done = [i for i, row in enumerate(screens) if row["status"] == "done"]
    if not done:
        return list(range(matrix.shape[0]))
    actuals = np.asarray([float(screens[i]["actual_ml"]) for i in done], dtype=float)
    beyond = np.abs(matrix[:, done] - actuals) > (float(tolerance_pct) / 100.0) * actuals
    return [member for member in range(matrix.shape[0]) if not beyond[member].any()]


def target_volume(screens, members, buffer_ml):
    """Sum each conforming member's screen use, swap in actuals, take the 90th percentile.

    Completed screens count their recorded actual; pending screens keep the member
    estimate; dropped screens no longer draw from the tank. The calibration buffer
    is added once per tank before rounding up to the portion step.
    """
    matrix = member_matrix(screens)
    totals = np.zeros(matrix.shape[0])
    for i, row in enumerate(screens):
        if row["status"] == "done":
            totals += float(row["actual_ml"])
        elif row["status"] == "pending":
            totals += matrix[:, i]
    kept = totals[list(members)]
    return round_step(max(0.0, float(np.quantile(kept, 0.9))) + float(buffer_ml))
