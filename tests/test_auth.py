from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.refresh_token_model import RefreshToken
from app.models.tenant_model import Tenant
from app.models.user_model import User


async def _register_company(
    client: AsyncClient,
    *,
    company_name: str = "Acme Corp",
    email: str = "Admin@Acme.com",
    password: str = "StrongPass123!",
) -> dict:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "company_name": company_name,
            "email": email,
            "password": password,
            "first_name": "Ada",
            "last_name": "Lovelace",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_register_creates_tenant_user_and_normalizes_email(
    client: AsyncClient,
) -> None:
    body = await _register_company(client)
    assert body["success"] is True
    assert body["data"]["email"] == "admin@acme.com"
    assert body["data"]["roles"] == ["Admin"]

    dup = await client.post(
        "/api/v1/auth/register",
        json={
            "company_name": "Acme Corp",
            "email": "other@acme.com",
            "password": "StrongPass123!",
            "first_name": "Grace",
            "last_name": "Hopper",
        },
    )
    assert dup.status_code == 409


async def test_register_rejects_empty_slug(client: AsyncClient) -> None:
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "company_name": "---!!!---",
            "email": "admin@example.com",
            "password": "StrongPass123!",
            "first_name": "Ada",
            "last_name": "Lovelace",
        },
    )
    assert resp.status_code == 400


async def test_login_and_me_endpoint(client: AsyncClient) -> None:
    await _register_company(client)

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={
            "company_slug": "acme-corp",
            "email": "ADMIN@ACME.COM",
            "password": "StrongPass123!",
        },
    )
    assert login_resp.status_code == 200
    tokens = login_resp.json()["data"]
    assert tokens["token_type"] == "bearer"

    me_resp = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert me_resp.status_code == 200
    assert me_resp.json()["data"]["email"] == "admin@acme.com"
    assert me_resp.json()["data"]["roles"] == ["Admin"]

    # Refresh token must NOT be accepted as an access token
    bad_me = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {tokens['refresh_token']}"},
    )
    assert bad_me.status_code == 401


async def test_refresh_rotation_and_reuse_detection_persists_revocation(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await _register_company(client)

    login_resp = await client.post(
        "/api/v1/auth/login",
        json={
            "company_slug": "acme-corp",
            "email": "admin@acme.com",
            "password": "StrongPass123!",
        },
    )
    first_refresh = login_resp.json()["data"]["refresh_token"]

    rotate_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": first_refresh},
    )
    assert rotate_resp.status_code == 200
    second_refresh = rotate_resp.json()["data"]["refresh_token"]
    assert second_refresh != first_refresh

    # Replay the already-rotated (revoked) first refresh token
    replay_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": first_refresh},
    )
    assert replay_resp.status_code == 401

    # All refresh tokens for this user must now be revoked in DB
    result = await db_session.execute(select(RefreshToken))
    stored_tokens = list(result.scalars().all())
    assert len(stored_tokens) == 2
    assert all(token.is_revoked for token in stored_tokens)

    # Even the previously valid second refresh token is now rejected
    subsequent_resp = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": second_refresh},
    )
    assert subsequent_resp.status_code == 401


async def test_logout_revokes_refresh_token(client: AsyncClient) -> None:
    await _register_company(client)
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={
            "company_slug": "acme-corp",
            "email": "admin@acme.com",
            "password": "StrongPass123!",
        },
    )
    refresh_token = login_resp.json()["data"]["refresh_token"]

    logout_resp = await client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": refresh_token},
    )
    assert logout_resp.status_code == 200

    refresh_after_logout = await client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_after_logout.status_code == 401


async def test_inactive_tenant_and_inactive_user_blocked(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    await _register_company(client)
    login_resp = await client.post(
        "/api/v1/auth/login",
        json={
            "company_slug": "acme-corp",
            "email": "admin@acme.com",
            "password": "StrongPass123!",
        },
    )
    tokens = login_resp.json()["data"]

    tenant = (
        await db_session.execute(select(Tenant).where(Tenant.slug == "acme-corp"))
    ).scalar_one()
    tenant.is_active = False
    await db_session.commit()

    blocked_login = await client.post(
        "/api/v1/auth/login",
        json={
            "company_slug": "acme-corp",
            "email": "admin@acme.com",
            "password": "StrongPass123!",
        },
    )
    assert blocked_login.status_code == 403

    blocked_me = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert blocked_me.status_code == 403

    tenant.is_active = True
    user = (
        await db_session.execute(select(User).where(User.email == "admin@acme.com"))
    ).scalar_one()
    user.is_active = False
    await db_session.commit()

    blocked_user_me = await client.get(
        "/api/v1/me",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
    )
    assert blocked_user_me.status_code == 403
