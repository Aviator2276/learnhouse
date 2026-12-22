"""Community and assignment notifications using the shared email pipeline."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional
from urllib.parse import quote

from src.services.email.blocks import Button, Heading, Items, Paragraph, Row, chip
from src.services.email.branding import OrgEmailBranding
from src.services.email.layout import Brand, Email
from src.services.email.pipeline import send_email
from src.services.email.registry import email_template
from src.services.email.safe_text import email_org_name, email_user_name
from src.services.email.templates.learning import UNREAD_LIST_LIMIT
from src.services.security.profile_validation import sanitize_display_name
from src.services.nudges.tokens import make_unsubscribe_token, verify_unsubscribe_token
from src.services.email_notifications.rules import REASON_MENTION, REASON_REPLY

SETTINGS_PATH = "/email-notifications"
FOOTER_NOTE = "You get this email because of your email notification settings."
SETTINGS_LABEL = "Change email notification settings"


@dataclass
class Entry:
    """One discussion in an email: the newest thing that happened in it."""

    reason: str
    community_uuid: str
    community_name: str
    discussion_uuid: str
    title: str
    author: str
    snippet: str
    is_comment: bool = False
    emoji: str = ""
    count: int = 1


def _title(value: Optional[str]) -> str:
    """Link-free discussion title for subjects and previews."""
    return sanitize_display_name(value, fallback="a discussion")


def discussion_url(base: str, community_uuid: str, discussion_uuid: str) -> str:
    """The reader-facing page. The web app addresses both by bare uuid."""
    community = quote(community_uuid.replace("community_", "", 1), safe="")
    discussion = quote(discussion_uuid.replace("discussion_", "", 1), safe="")
    return f"{base}/community/{community}/discussion/{discussion}"


def _category(org_id: int) -> str:
    # A link from one organization cannot switch off another's notifications.
    return f"notifications:{org_id}"


def make_token(user_uuid: str, org_id: int) -> str:
    return f"{org_id}.{make_unsubscribe_token(user_uuid, _category(org_id))}"


def read_token(token: str) -> Optional[tuple]:
    """``(user_uuid, org_id)`` for a valid token, else None."""
    head, _, rest = (token or "").partition(".")
    if not head.isdigit() or len(head) > 12 or not rest:
        return None
    org_id = int(head)
    user_uuid = verify_unsubscribe_token(rest, _category(org_id))
    return (user_uuid, org_id) if user_uuid else None


def unsubscribe_url(base: str, user_uuid: str, org_id: int) -> str:
    return f"{base}/api/v1/email-notifications/unsubscribe?token={quote(make_token(user_uuid, org_id), safe='')}"


def _headers(one_click_url: str) -> Optional[dict]:
    if not one_click_url:
        return None
    return {
        "List-Unsubscribe": f"<{one_click_url}>",
        "List-Unsubscribe-Post": "List-Unsubscribe=One-Click",
    }


def instant_heading(entries: list) -> str:
    if len(entries) != 1:
        return f"{len(entries)} discussions with new activity"
    entry = entries[0]
    author = email_user_name(entry.author)
    title = _title(entry.title)
    if entry.reason == REASON_MENTION:
        return f"{author} mentioned you in {title}"
    if entry.is_comment:
        verb = "replied in" if entry.reason == REASON_REPLY else "commented on"
        return f"{author} {verb} {title}"
    return f"{author} posted in {email_org_name(entry.community_name)}"


KIND_NEW = "new"
KIND_DUE = "due"
KIND_REMINDER = "reminder"


@dataclass
class AssignmentEntry:
    kind: str
    title: str
    course_name: str
    due_text: str
    url: str


def _assignment_line(entry: AssignmentEntry) -> str:
    if entry.kind == KIND_REMINDER:
        return f"Due {entry.due_text}. You haven't submitted it yet."
    if entry.kind == KIND_DUE:
        return f"The due date is now {entry.due_text}."
    return (
        f"New assignment. Due {entry.due_text}."
        if entry.due_text
        else "New assignment."
    )


def assignment_heading(entries: list) -> str:
    if len(entries) != 1:
        return f"{len(entries)} assignment updates"
    entry = entries[0]
    title = _title(entry.title)
    if entry.kind == KIND_REMINDER:
        return f"{title} is due {entry.due_text}"
    if entry.kind == KIND_DUE:
        return f"New due date for {title}"
    return f"New assignment in {email_org_name(entry.course_name)}"


@email_template(
    "notifications.updates",
    category="community",
    samples=(
        {
            "username": "Ada",
            "base_url": "https://northwind.learnhouse.app",
            "entries": [
                Entry(
                    "post",
                    "community_1",
                    "General",
                    "discussion_1",
                    "Next class",
                    "Grace",
                    "Bring your notebooks.",
                )
            ],
        },
    ),
)
def _updates(v: dict, lang: str, brand: Brand) -> Email:
    """Community activity, weekly digest or assignment reminders for one member."""
    entries = v["entries"]
    shown = entries[:UNREAD_LIST_LIMIT]
    first = shown[0]
    base = v["base_url"]
    user = email_user_name(v["username"])
    reason = FOOTER_NOTE
    if isinstance(first, AssignmentEntry):
        noun = "assignment"
        heading = assignment_heading(entries)
        intro = f"Hi {user}, here's what changed in your courses at {brand.name}."
        rows = [
            Row(
                title=_title(e.title),
                body=f"{email_org_name(e.course_name)}: {_assignment_line(e)}",
            )
            for e in shown
        ]
        preheader = f"{_title(first.title)}: {_assignment_line(first)}"
        button = (
            Button("Open assignment", first.url)
            if len(entries) == 1
            else Button("Open calendar", f"{base}/calendar")
        )
    else:
        noun = "discussion"
        rows = [
            Row(
                title=_title(e.title),
                body=f"{email_user_name(e.author)}: {e.snippet}",
                meta=chip(str(e.count)) if e.count > 1 else "",
                avatar=e.emoji[:1],
            )
            for e in shown
        ]
        button = Button("Open communities", f"{base}/communities")
        if "new_posts" in v:
            heading = f"This week in {brand.name}"
            posts, comments = v["new_posts"], v["new_comments"]
            intro = (
                f"Hi {user}, here are the most active discussions from the past week: "
                f"{posts} new post{'' if posts == 1 else 's'} and "
                f"{comments} comment{'' if comments == 1 else 's'} in your communities."
            )
            reason = "You get this email once a week. " + FOOTER_NOTE
            preheader = ", ".join(_title(e.title) for e in shown)
        else:
            heading = instant_heading(entries)
            intro = f"Hi {user}, here's what's new in {brand.name}."
            preheader = f"{email_user_name(first.author)}: {first.snippet}"
            if len(entries) == 1:
                button = Button(
                    "Open discussion",
                    discussion_url(base, first.community_uuid, first.discussion_uuid),
                )

    more = len(entries) - len(shown)
    return Email(
        subject=heading
        if len(entries) == 1 or "new_posts" in v
        else f"{heading} in {brand.name}",
        preheader=preheader[:120],
        blocks=[
            Heading(heading),
            Paragraph(intro),
            Items(
                rows,
                more=f"And {more} more {noun}{'s' if more > 1 else ''}."
                if more
                else "",
            ),
            button,
        ],
        reason=reason,
        manage_url=f"{base}{SETTINGS_PATH}",
        manage_label=SETTINGS_LABEL,
    )


def _send(
    email, username, org_name, entries, base_url, one_click_url, branding, **counts
):
    return send_email(
        "notifications.updates",
        to=email,
        context={
            "username": username,
            "entries": entries,
            "base_url": base_url,
            **counts,
        },
        org=OrgEmailBranding(org_name=org_name, **branding),
        headers=_headers(one_click_url),
    )


def send_instant_email(
    email, username, org_name, entries, base_url, one_click_url="", **branding
):
    return _send(email, username, org_name, entries, base_url, one_click_url, branding)


def send_digest_email(
    email,
    username,
    org_name,
    entries,
    new_posts,
    new_comments,
    base_url,
    one_click_url="",
    **branding,
):
    return _send(
        email,
        username,
        org_name,
        entries,
        base_url,
        one_click_url,
        branding,
        new_posts=new_posts,
        new_comments=new_comments,
    )


def send_assignment_email(
    email, username, org_name, entries, base_url, one_click_url="", **branding
):
    return _send(email, username, org_name, entries, base_url, one_click_url, branding)
