"""Keep a learner's code intact when a teacher grades it. Fork-only.

Upstream's code-task grading screen had two bugs that lost learners' code:

* Auto-grade saved whatever the grading editor showed as the learner's
  answer. The editor could show the task's starter code instead (two loads
  raced), so grading overwrote the learner's code with the starter code.
* Manual grade sent the whole submission record as the answer, so the stored
  answer became a copy of the record with the code one level down, where
  neither the app nor the server-side grader looks for it.

The web app is fixed too; this module is the server-side guarantee, which
also covers a browser tab still running the old code:

* ``unwrap_task_submission`` peels such nested copies off an answer.
* ``guard_task_submission`` unwraps every incoming answer and, when someone
  grades another person's CODE submission, keeps the stored code and language
  so a grade can never replace what the learner wrote.
"""

from __future__ import annotations

from typing import Any

from src.db.courses.assignments import AssignmentTaskTypeEnum

# Keys that hold the learner's own work in a CODE answer. A grader may add
# run results and a grade, never change these.
CODE_ANSWER_KEYS = ("source_code", "language_id")

# A nested copy of a submission record always has both of these.
_RECORD_MARKERS = ("assignment_task_submission_uuid", "task_submission")

# Real answers are never this deep; the bound only stops a crafted payload
# from looping.
_MAX_DEPTH = 10


def unwrap_task_submission(data: Any) -> Any:
    """The answer itself when ``data`` is a submission record wrapped around
    it (possibly several times), else ``data`` unchanged."""
    depth = 0
    while (
        isinstance(data, dict)
        and all(key in data for key in _RECORD_MARKERS)
        and isinstance(data["task_submission"], dict)
        and depth != _MAX_DEPTH
    ):
        data = data["task_submission"]
        depth += 1
    return data


def guard_task_submission(
    task_type: Any,
    stored: Any,
    incoming: Any,
    *,
    grading_someone_else: bool,
) -> Any:
    """The answer to store for this write.

    ``stored`` is the answer already saved (``None`` for a new row),
    ``incoming`` the answer in the request (``None`` when the request does not
    change it). Only CODE submissions graded by someone other than their
    author have their code protected; every other write is just unwrapped.
    """
    incoming = unwrap_task_submission(incoming)
    if not grading_someone_else or task_type != AssignmentTaskTypeEnum.CODE:
        return incoming
    stored = unwrap_task_submission(stored)
    if not isinstance(stored, dict) or not isinstance(incoming, dict):
        return incoming
    protected = dict(incoming)
    for key in CODE_ANSWER_KEYS:
        if key in stored:
            protected[key] = stored[key]
    return protected
