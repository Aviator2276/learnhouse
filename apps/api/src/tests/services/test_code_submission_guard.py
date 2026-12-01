"""Fork: grading must never lose a learner's code (code_submission_guard.py)."""

from datetime import datetime
from unittest.mock import AsyncMock, patch

import pytest
from sqlmodel import select

from src.db.courses.assignments import (
    AssignmentTaskSubmission,
    AssignmentTaskSubmissionUpdate,
    AssignmentTaskTypeEnum,
)
from src.services.courses.activities import code_submission_guard as guard
from src.services.courses.activities.assignments import (
    _server_verified_task_grade,
    handle_assignment_task_submission,
)

_PATCH_RBAC = "src.services.courses.activities.assignments.check_resource_access"
_PATCH_AUTH_ROLES = "src.services.courses.activities.assignments.authorization_verify_based_on_roles"

LEARNER_CODE = 'public class Main { public static void main(String[] a) { System.out.println("Hi"); } }'
STARTER_CODE = "public class Main { public static void main(String[] a) { /* your code */ } }"


def record(answer, uuid="assignmenttasksubmission_x"):
    """What the old grading screen sent as the answer: the whole record."""
    return {
        "assignment_task_submission_uuid": uuid,
        "task_submission": answer,
        "grade": 0,
        "task_submission_grade_feedback": "",
        "user_id": 2,
    }


# ---- unwrap_task_submission ---------------------------------------------

def test_unwrap_leaves_real_answers_alone():
    answer = {"source_code": LEARNER_CODE, "language_id": 62}
    assert guard.unwrap_task_submission(answer) is answer
    for value in (None, "text", 3, [], {"task_submission": {"x": 1}}):
        assert guard.unwrap_task_submission(value) == value


def test_unwrap_keeps_answers_that_carry_their_own_uuid():
    # Quiz, form and file tasks store their submission uuid next to the answer.
    quiz = {"assignment_task_submission_uuid": "u", "submissions": [{"questionUUID": "q"}]}
    assert guard.unwrap_task_submission(quiz) is quiz
    odd = {"assignment_task_submission_uuid": "u", "task_submission": "not a dict"}
    assert guard.unwrap_task_submission(odd) is odd


def test_unwrap_peels_one_or_more_copies():
    answer = {"source_code": LEARNER_CODE}
    assert guard.unwrap_task_submission(record(answer)) == answer
    assert guard.unwrap_task_submission(record(record(record(answer)))) == answer


def test_unwrap_stops_on_absurd_depth():
    data = {"source_code": "deep"}
    for _ in range(guard._MAX_DEPTH + 5):
        data = record(data)
    out = guard.unwrap_task_submission(data)
    assert "task_submission" in out  # bounded: does not loop forever


# ---- guard_task_submission ----------------------------------------------

def test_guard_only_unwraps_for_the_author_or_other_task_types():
    stored = {"source_code": LEARNER_CODE}
    incoming = record({"source_code": "changed"})
    assert guard.guard_task_submission(
        AssignmentTaskTypeEnum.CODE, stored, incoming, grading_someone_else=False
    ) == {"source_code": "changed"}
    assert guard.guard_task_submission(
        AssignmentTaskTypeEnum.SHORT_ANSWER, stored, {"answer": "4"}, grading_someone_else=True
    ) == {"answer": "4"}


def test_guard_keeps_learner_code_when_someone_else_grades():
    stored = {"source_code": LEARNER_CODE, "language_id": 62, "results": []}
    incoming = {"source_code": STARTER_CODE, "language_id": 71, "results": [{"id": "t1", "passed": True}]}
    out = guard.guard_task_submission(
        AssignmentTaskTypeEnum.CODE, stored, incoming, grading_someone_else=True
    )
    assert out == {"source_code": LEARNER_CODE, "language_id": 62, "results": [{"id": "t1", "passed": True}]}
    assert incoming["source_code"] == STARTER_CODE  # the request is not mutated


def test_guard_with_nothing_stored_or_no_answer():
    assert guard.guard_task_submission(
        AssignmentTaskTypeEnum.CODE, None, {"source_code": "x"}, grading_someone_else=True
    ) == {"source_code": "x"}
    assert guard.guard_task_submission(
        AssignmentTaskTypeEnum.CODE, {"source_code": "x"}, None, grading_someone_else=True
    ) is None
    # A stored answer that predates language_id keeps only what it has.
    assert guard.guard_task_submission(
        AssignmentTaskTypeEnum.CODE, {"source_code": "mine"}, {"source_code": "theirs", "language_id": 62},
        grading_someone_else=True,
    ) == {"source_code": "mine", "language_id": 62}


# ---- through the real save path -----------------------------------------

@pytest.fixture
async def code_task(db, assignment_task):
    assignment_task.assignment_type = AssignmentTaskTypeEnum.CODE
    assignment_task.contents = {"language_id": 62, "starter_code": STARTER_CODE, "test_cases": []}
    db.add(assignment_task)
    await db.commit()
    return assignment_task


@pytest.fixture
async def learner_row(db, code_task, regular_user):
    row = AssignmentTaskSubmission(
        assignment_task_submission_uuid="assignmenttasksubmission_learner",
        task_submission={"source_code": LEARNER_CODE, "language_id": 62, "results": []},
        grade=0,
        task_submission_grade_feedback="",
        assignment_type=AssignmentTaskTypeEnum.CODE,
        assignment_task_id=code_task.id,
        user_id=regular_user.id,
        activity_id=code_task.activity_id,
        course_id=code_task.course_id,
        chapter_id=code_task.chapter_id,
        creation_date=str(datetime.now()),
        update_date=str(datetime.now()),
    )
    db.add(row)
    await db.commit()
    await db.refresh(row)
    return row


async def _stored(db, row_id):
    db.expire_all()
    return (await db.execute(select(AssignmentTaskSubmission).where(AssignmentTaskSubmission.id == row_id))).scalars().one()


async def _grade_as_teacher(mock_request, db, task, teacher, body):
    with patch(_PATCH_RBAC, new_callable=AsyncMock), \
         patch(_PATCH_AUTH_ROLES, new_callable=AsyncMock, return_value=True):
        return await handle_assignment_task_submission(
            mock_request, task.assignment_task_uuid, AssignmentTaskSubmissionUpdate(**body), teacher, db
        )


async def test_auto_grade_with_starter_code_keeps_learner_code(mock_request, db, code_task, learner_row, admin_user):
    await _grade_as_teacher(mock_request, db, code_task, admin_user, {
        "assignment_task_submission_uuid": learner_row.assignment_task_submission_uuid,
        "task_submission": {"source_code": STARTER_CODE, "language_id": 62, "results": [{"id": "t1", "passed": False}]},
        "grade": 0,
        "task_submission_grade_feedback": "Auto graded: 0/1 tests passed",
        "manually_graded": False,
    })
    row = await _stored(db, learner_row.id)
    assert row.task_submission["source_code"] == LEARNER_CODE
    assert row.task_submission["results"] == [{"id": "t1", "passed": False}]
    assert row.task_submission_grade_feedback == "Auto graded: 0/1 tests passed"


async def test_manual_grade_with_whole_record_stays_flat(mock_request, db, code_task, learner_row, admin_user):
    await _grade_as_teacher(mock_request, db, code_task, admin_user, {
        "assignment_task_submission_uuid": learner_row.assignment_task_submission_uuid,
        "task_submission": record(dict(learner_row.task_submission), learner_row.assignment_task_submission_uuid),
        "grade": 90,
        "task_submission_grade_feedback": "Nice",
        "manually_graded": True,
    })
    row = await _stored(db, learner_row.id)
    assert row.task_submission == {"source_code": LEARNER_CODE, "language_id": 62, "results": []}
    assert row.grade == 90 and row.manually_graded is True


async def test_learner_still_edits_their_own_code(mock_request, db, code_task, learner_row, regular_user):
    new_code = LEARNER_CODE.replace("Hi", "Hello")
    with patch(_PATCH_RBAC, new_callable=AsyncMock), \
         patch(_PATCH_AUTH_ROLES, new_callable=AsyncMock, side_effect=[False, True]), \
         patch("src.services.courses.activities.assignments.verify_activity_reader_access", new_callable=AsyncMock):
        await handle_assignment_task_submission(
            mock_request, code_task.assignment_task_uuid,
            AssignmentTaskSubmissionUpdate(
                assignment_task_submission_uuid=learner_row.assignment_task_submission_uuid,
                task_submission=record({"source_code": new_code, "language_id": 62}),
            ),
            regular_user, db,
        )
    row = await _stored(db, learner_row.id)
    assert row.task_submission == {"source_code": new_code, "language_id": 62}


async def test_new_submission_is_stored_unwrapped(mock_request, db, code_task, regular_user):
    with patch(_PATCH_RBAC, new_callable=AsyncMock), \
         patch(_PATCH_AUTH_ROLES, new_callable=AsyncMock, side_effect=[False, True]), \
         patch("src.services.courses.activities.assignments.verify_activity_reader_access", new_callable=AsyncMock):
        out = await handle_assignment_task_submission(
            mock_request, code_task.assignment_task_uuid,
            AssignmentTaskSubmissionUpdate(task_submission=record({"source_code": LEARNER_CODE})),
            regular_user, db,
        )
    assert out.task_submission == {"source_code": LEARNER_CODE}


async def test_server_grader_reads_code_from_a_nested_answer(db, code_task, learner_row):
    learner_row.task_submission = record({"source_code": "", "language_id": 62})
    with patch("src.services.courses.activities.assignments._grade_code_task_async", new_callable=AsyncMock, return_value=7) as grader:
        assert await _server_verified_task_grade(code_task, learner_row) == 7
    grader.assert_awaited_once()
