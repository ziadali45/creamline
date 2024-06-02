"""Grading commands: summary and score-band lookup."""

from __future__ import annotations

from creamline.commands import Arg, Context, command
from creamline.declarations import Value
from creamline.domain_grading import expected_grade, grading_summary


@command("grading", "summary", "read", "verified grades, overall yield, tastings")
def summary(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    return grading_summary(ctx.store)


@command(
    "grading",
    "expected-grade",
    "read",
    "grade band for three scores, before recording an assessment",
    args=(
        Arg("appearance", "int", required=True, help="0-100"),
        Arg("texture", "int", required=True, help="0-100"),
        Arg("flavour", "int", required=True, help="0-100"),
    ),
)
def expected(ctx: Context, args: dict[str, Value]) -> dict[str, object]:
    scores = [int(args[name] or 0) for name in ("appearance", "texture", "flavour")]
    grade, total = expected_grade(*scores)
    return {
        "scores": scores,
        "score_sum": total,
        "grade": grade,
        "bands": "premium>=85, first>=70, second>=50, else reject (average)",
    }
