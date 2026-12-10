"""Hard quality policy for every Mars 5 Ultra job.

This module is intentionally data-only: it can be recorded in the ledger, shown in the review
handoff, and read by the runner, without pretending that a slicer can guarantee a physical print.
"""

from __future__ import annotations

QUALITY_POLICY = {
    "name": "first-pass-minimum-artifact",
    "primary_objective": (
        "Maximise first-pass print success and surface quality by using the least support contact "
        "and smallest support footprint that still guarantees support adequacy, plate fit, safety, "
        "and a validated slice."
    ),
    "hard_constraints": [
        "no unsupported islands",
        "no avoidable suction cups or trapped resin",
        "no avoidable support contact on cosmetic surfaces",
        "no avoidable thin-wall or plate-fit failure",
        "exact-artifact UVtools result accepted",
        "support adequacy is never traded for fewer supports",
    ],
    "default_support_strategy": "auto",
    "support_strategies": {
        "auto": "Engine-sized supports; recommended default",
        "light": "Fewer/smaller supports; validation may reject this preference",
        "medium": "Balanced support profile",
        "heavy": "More support where load or geometry requires it",
    },
    "not_guaranteed": [
        "resin exposure calibration",
        "physical first-pass success",
        "operator scale/orientation decisions",
        "machine condition, resin batch, temperature or post-processing",
    ],
}


def policy_text() -> str:
    return str(QUALITY_POLICY["primary_objective"])
