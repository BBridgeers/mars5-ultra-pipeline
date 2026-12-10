"""Structured failure classification and safe fix actions for one slice attempt.

This module is deliberately pure: it reads a normalized Encrust/UVtools report and returns
actions. It never runs a slicer, changes a model, issues an approval, or contacts a printer.
The runner decides whether an automatic action is allowed; operator decisions are explicit.

Design rules:
- A fit failure, thin wall, suction cup, no-ground support or UVtools issue is an operator
  decision first. The runner may re-slice only when the action is marked auto and no operator
  action is blocking.
- An approval token is never part of a retry. Retries produce a new slice hash and a new ledger
  event; they cannot reuse a transfer or start approval.
- The report is evidence-shaped: every action carries the observed values that caused it.
"""

from __future__ import annotations

from typing import Any

BLOCKING = "blocking"
REVIEW = "review"
PENDING = "pending"

AUTO_RESLICE = "reslice"
AUTO_REPAIR = "repair_mesh"


def _action(
    failure_class: str,
    *,
    message: str,
    severity: str = BLOCKING,
    auto_action: dict[str, Any] | None = None,
    operator_action: str | None = None,
    evidence: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "failure_class": failure_class,
        "message": message,
        "severity": severity,
        "blocking": severity == BLOCKING,
        "auto_action": auto_action,
        "operator_action": operator_action,
        "evidence": evidence or {},
    }


def classify_attempt(
    report: dict[str, Any],
    *,
    uv: dict[str, Any] | None = None,
    attempt: int = 1,
    max_attempts: int = 3,
) -> dict[str, Any]:
    """Classify one Encrust slice report plus optional UVtools evidence.

    ``report`` is the JSON emitted by Encrust's ``slice --json``. The runner adds the optional
    ``_slice_exit`` and ``_slice_exists`` keys so a failed slice is classified here too.
    ``uv`` is ``{"issues": int|None, "exit": int|None, "timeout": bool}`` or ``None`` when the
    exact-artifact scan was not run.
    """
    actions: list[dict[str, Any]] = []
    slice_exit = report.get("_slice_exit", 0)
    slice_exists = bool(report.get("_slice_exists", True))
    status = report.get("status")

    if slice_exit not in (0, None) or not slice_exists:
        auto = ({"kind": AUTO_RESLICE, "supports": "auto"}
                if attempt < max_attempts else None)
        actions.append(_action(
            "slice_failed",
            message="The slicer did not produce a file, or exited non-zero.",
            severity=REVIEW if auto else BLOCKING,
            auto_action=auto,
            operator_action="Inspect the slicer log; re-slice only if the mesh and profile are sane.",
            evidence={"slice_exit": slice_exit, "slice_exists": slice_exists},
        ))
        return _result(actions)

    if status not in (None, "ok"):
        actions.append(_action(
            "slice_status",
            message=f"Encrust reported status {status!r} rather than 'ok'.",
            operator_action="Inspect the Encrust report before accepting this slice.",
            evidence={"status": status},
        ))

    repair = report.get("repair") or {}
    fit = report.get("fit") or {}
    cured = report.get("cured") or {}
    supports = report.get("supports") or {}

    if repair.get("closed") is False or (repair.get("boundary_edges") or 0) > 0:
        auto = ({"kind": AUTO_REPAIR} if attempt < max_attempts else None)
        actions.append(_action(
            "mesh_not_closed",
            message="The repaired mesh is not closed.",
            severity=REVIEW if auto else BLOCKING,
            auto_action=auto,
            operator_action="Re-run mesh repair; do not slice an open shell.",
            evidence={"closed": repair.get("closed"),
                      "boundary_edges": repair.get("boundary_edges"),
                      "holes": repair.get("holes")},
        ))

    if fit.get("fits") is False:
        actions.append(_action(
            "does_not_fit",
            message="The model does not fit the printer at the requested scale/orientation.",
            operator_action="Choose a smaller scale or a different orientation and record the decision.",
            evidence={"overflow_mm": fit.get("overflow_mm"),
                      "outside_mm": fit.get("outside_mm"),
                      "inset_mm": fit.get("inset_mm")},
        ))

    islands = int(cured.get("islands") or 0)
    no_ground = int(supports.get("no_room_for") or 0)
    if islands > 0:
        can_auto = no_ground == 0 and attempt < max_attempts
        actions.append(_action(
            "islands",
            message=f"{islands} island(s) remain after island removal.",
            severity=REVIEW if can_auto else BLOCKING,
            auto_action=({"kind": AUTO_RESLICE, "supports": "auto-heavy"} if can_auto else None),
            operator_action=("Re-slice with additional supports or change the orientation; "
                             "do not accept islands."),
            evidence={"islands": islands, "islands_removed": cured.get("islands_removed"),
                      "no_ground_for": no_ground},
        ))

    suction = int(cured.get("suction_cups") or 0)
    if suction > 0:
        actions.append(_action(
            "suction_cups",
            message=f"{suction} suction cup(s) reported.",
            operator_action="Reorient, tilt, or add drainage/venting; do not accept trapped suction.",
            evidence={"suction_cups": suction,
                      "hardest_pull_disc_mm": cured.get("hardest_pull_disc_mm"),
                      "hardest_pull_layer": cured.get("hardest_pull_layer")},
        ))

    thin = int(cured.get("thin") or 0)
    if thin > 0:
        actions.append(_action(
            "thin_walls",
            message=f"{thin} thin-wall finding(s) reported.",
            operator_action="Repair or scale the model; do not rely on thin resin walls.",
            evidence={"thin": thin, "risks": cured.get("risks")},
        ))

    if no_ground > 0:
        actions.append(_action(
            "no_ground_supports",
            message=f"{no_ground} support contact(s) have no ground.",
            operator_action="Add a support base/raft or reorient; inspect the flagged contacts.",
            evidence={"no_room_for": no_ground,
                      "no_room_why": supports.get("no_room_why"),
                      "no_room_at_mm": supports.get("no_room_at_mm")},
        ))

    shells = repair.get("shells")
    if isinstance(shells, int) and shells > 1:
        actions.append(_action(
            "multiple_shells",
            message=f"{shells} shells reported.",
            severity=REVIEW,
            operator_action="Confirm the shells are intentional or split/merge them before printing.",
            evidence={"shells": shells},
        ))

    if uv is None:
        actions.append(_action(
            "uvtools_not_run",
            message="The exact-artifact UVtools issue scan was not run.",
            severity=PENDING,
            operator_action="Run UVtools print-issues on the exact .goo before validation.",
            evidence={},
        ))
    elif uv.get("timeout"):
        actions.append(_action(
            "uvtools_timeout",
            message="UVtools did not finish within the allowed time.",
            operator_action="Re-run the exact-artifact scan; a timeout is not a pass.",
            evidence={"exit": uv.get("exit")},
        ))
    elif uv.get("exit") not in (0, None):
        actions.append(_action(
            "uvtools_failed",
            message="UVtools exited non-zero.",
            operator_action="Inspect the UVtools output; do not treat this as a pass.",
            evidence={"exit": uv.get("exit")},
        ))
    elif uv.get("issues") is None:
        actions.append(_action(
            "uvtools_unparsed",
            message="UVtools ran but its issue count could not be parsed.",
            operator_action="Inspect the raw UVtools output before validation.",
            evidence={"exit": uv.get("exit")},
        ))
    elif int(uv.get("issues") or 0) > 0:
        can_auto = (not any(a["blocking"] for a in actions)
                    and attempt < max_attempts)
        actions.append(_action(
            "uvtools_issues",
            message=f"UVtools found {uv['issues']} issue(s) on the exact artifact.",
            severity=REVIEW if can_auto else BLOCKING,
            auto_action=({"kind": AUTO_RESLICE, "supports": "auto-heavy"} if can_auto else None),
            operator_action="Re-slice with the indicated support/island fix or inspect the exact layers.",
            evidence={"issues": uv.get("issues"), "exit": uv.get("exit")},
        ))

    return _result(actions)


def _result(actions: list[dict[str, Any]]) -> dict[str, Any]:
    blocking = [a for a in actions if a["blocking"]]
    pending = [a for a in actions if a["severity"] == PENDING]
    operator = [a for a in actions if a.get("operator_action")]
    auto = [a for a in actions if a.get("auto_action")]
    return {
        "actions": actions,
        "blocking": bool(blocking),
        "pending": bool(pending),
        "operator_required": bool(operator),
        "auto_action": (auto[0]["auto_action"] if auto and not blocking and not pending else None),
        "summary": {
            "blocking": len(blocking),
            "pending": len(pending),
            "operator": len(operator),
            "auto": len(auto),
        },
    }


def format_actions(result: dict[str, Any]) -> str:
    """Short human-readable lines for a CLI or handoff sheet."""
    lines = []
    for a in result.get("actions", []):
        prefix = "BLOCK" if a["blocking"] else ("PENDING" if a["severity"] == PENDING else "REVIEW")
        line = f"{prefix} {a['failure_class']}: {a['message']}"
        if a.get("operator_action"):
            line += f" -> {a['operator_action']}"
        lines.append(line)
    return "\n".join(lines)
