"""Grading commands: summary and score-band lookup."""

from __future__ import annotations

from creamline.commands import Arg, Context, read_command
from creamline.commands_rows import area_commands
from creamline.declarations import Value
from creamline.domain_grading import expected_grade, grading_summary
from creamline.domain_grading_analytics import grading_outcomes_report

grading = area_commands("grading")


grading.summary("verified grades, overall yield, tastings", grading_summary)

grading.period(
    "outcomes",
    "grade mix, score margins, migration, cuts, tastings and yield",
    grading_outcomes_report,
)


@read_command(
    "grading",
    "expected-grade",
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
