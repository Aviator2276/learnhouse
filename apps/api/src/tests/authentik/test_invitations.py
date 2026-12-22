"""Authentik joins through v2 database invitations and legacy Redis invites."""

from datetime import datetime, timedelta, timezone

import pytest
from fastapi import HTTPException
from sqlmodel import select

from src.db.org_invitations import OrgInvitation, OrgInviteCode
from src.db.user_organizations import UserOrganization
from src.services.auth.authentik import identity

from .conftest import make_request
from .test_router import _login, _set_signup_mode

from .test_router import current, env  # noqa: F401


async def test_personal_invitation(db, env, org, user_role):  # noqa: F811
    await _set_signup_mode(db, org.id, "inviteOnly")
    now = datetime.now(timezone.utc)
    invitation = OrgInvitation(
        org_id=org.id,
        email="alice@example.com",
        invitation_uuid="invitation_alice",
        role_id=user_role.id,
        created_at=now,
        updated_at=now,
        expires_at=now + timedelta(days=1),
    )
    db.add(invitation)
    await db.commit()
    result, _ = await _login(db, env, org_id=org.id)
    await db.refresh(invitation)
    assert invitation.status == "accepted"
    assert invitation.accepted_user_id == result["user"].id
    member = (await db.execute(select(UserOrganization))).scalars().one()
    assert member.org_id == org.id and member.role_id == user_role.id


async def test_capped_code_counts_new_members_only(db, env, org, user_role):  # noqa: F811
    await _set_signup_mode(db, org.id, "inviteOnly")
    now = datetime.now(timezone.utc)
    code = OrgInviteCode(
        org_id=org.id,
        code="CLASS42",
        code_uuid="org_invite_code_class",
        created_at=now,
        updated_at=now,
        max_uses=1,
        role_id=user_role.id,
    )
    db.add(code)
    await db.commit()
    await _login(db, env, org_id=org.id, invite_code=code.code)
    await _login(db, env, org_id=org.id, invite_code=code.code)
    await db.refresh(code)
    assert code.uses == 1
    env.idp.claims.update(sub="someone-else", email="other@example.com")
    with pytest.raises(HTTPException) as exc:
        await _login(db, env, org_id=org.id, invite_code=code.code)
    assert exc.value.status_code == 403


@pytest.mark.parametrize("email", [None, "alice@example.com"])
async def test_no_unproven_or_consumed_invite(db, env, org, email):  # noqa: F811
    await _set_signup_mode(db, org.id, "inviteOnly")
    env.redis.set(
        f"invited_user:alice@example.com:org:{org.org_uuid}", '{"pending":false}'
    )
    with pytest.raises(HTTPException) as exc:
        await identity.admit_to_org(
            make_request(), db, env.current.settings, org, email, None, None
        )
    assert exc.value.status_code == 403
