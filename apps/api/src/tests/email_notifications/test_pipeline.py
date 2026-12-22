"""Verify the fork's notification jobs against the v2 mail pipeline."""

from unittest.mock import patch

from src.services.email_notifications import assignments, digest, emails

from .conftest import BASE, add_discussion
from .test_assignments import T0, add_assignment, add_course, enroll, seed
from .test_digest import MONDAY_NOON
from .test_instant import run, start


def test_notification_branding_and_plain_text(outbox):
    emails.send_instant_email(
        email="sam@example.com",
        username="Sam",
        org_name="Academy",
        sender_name="Academy updates",
        base_url=BASE,
        entries=[
            emails.Entry(
                "post",
                "community_1",
                "General",
                "discussion_2",
                "Welcome",
                "Grace",
                "Welcome <script>alert(1)</script>",
            )
        ],
    )
    mail = outbox.sent[0]
    assert mail["sender_name"] == "Academy updates"
    assert "<script>" not in mail["body"]
    assert "Welcome" in mail["text"]
    assert f"{BASE}/community/1/discussion/2" in mail["text"]
    assert f"{BASE}/email-notifications" in mail["text"]
    assert not mail["headers"]


async def test_render_errors_are_counted_before_delivery(db, school, outbox):
    await start(db)
    await add_discussion(db, school.general, school.teacher.id, minutes_ago=60)
    with patch(
        "src.services.email.pipeline.render_email",
        side_effect=ValueError("bad template"),
    ):
        assert (await run(db)).failed == 4
        assert (await digest.run_digests(db, MONDAY_NOON)).failed == 5
    assert not outbox.sent


async def test_assignment_render_errors_are_counted(db, school, outbox):
    course = await add_course(db)
    await enroll(db, course, school.sam.id, school.kim.id)
    await seed(db)
    await add_assignment(db, course, 1)
    with patch(
        "src.services.email.pipeline.render_email",
        side_effect=ValueError("bad template"),
    ):
        assert (await assignments.run_assignments(db, T0)).failed == 2
    assert not outbox.sent
