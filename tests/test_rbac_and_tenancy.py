import pytest
from fastapi import Depends
from httpx import AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.dependencies import get_current_tenant, require_roles
from app.core.constants import RoleEnum
from app.core.security import create_access_token, hash_password
from app.main import app
from app.models.role_model import Role
from app.models.tenant_model import Tenant
from app.models.user_model import User
from app.models.user_role_model import UserRole
from app.repositories.user_repo import UserRepository


@app.get("/api/v1/_test/admin-only")
async def _admin_only_route(
    tenant: Tenant = Depends(get_current_tenant),
    _: User = Depends(require_roles(RoleEnum.ADMIN)),
):
    return {"tenant_slug": tenant.slug}


async def test_rbac_allows_admin_and_rejects_employee(
    client: AsyncClient,
    db_session: AsyncSession,
) -> None:
    tenant = Tenant(name="Beta LLC", slug="beta-llc")
    db_session.add(tenant)
    await db_session.flush()

    employee_role = (
        await db_session.execute(select(Role).where(Role.name == RoleEnum.EMPLOYEE))
    ).scalar_one()
    admin_role = (
        await db_session.execute(select(Role).where(Role.name == RoleEnum.ADMIN))
    ).scalar_one()

    employee = User(
        tenant_id=tenant.id,
        email="emp@beta.com",
        hashed_password=hash_password("StrongPass123!"),
        first_name="Emp",
        last_name="One",
    )
    admin = User(
        tenant_id=tenant.id,
        email="adm@beta.com",
        hashed_password=hash_password("StrongPass123!"),
        first_name="Adm",
        last_name="One",
    )
    db_session.add_all([employee, admin])
    await db_session.flush()

    db_session.add_all(
        [
            UserRole(user_id=employee.id, role_id=employee_role.id),
            UserRole(user_id=admin.id, role_id=admin_role.id),
        ]
    )
    await db_session.commit()

    emp_token = create_access_token(
        {"sub": str(employee.id), "tenant_id": str(tenant.id), "email": employee.email}
    )
    adm_token = create_access_token(
        {"sub": str(admin.id), "tenant_id": str(tenant.id), "email": admin.email}
    )

    forbidden_resp = await client.get(
        "/api/v1/_test/admin-only",
        headers={"Authorization": f"Bearer {emp_token}"},
    )
    assert forbidden_resp.status_code == 403

    ok_resp = await client.get(
        "/api/v1/_test/admin-only",
        headers={"Authorization": f"Bearer {adm_token}"},
    )
    assert ok_resp.status_code == 200
    assert ok_resp.json()["tenant_slug"] == "beta-llc"


async def test_tenant_scoped_user_lookup_prevents_cross_tenant_access(
    db_session: AsyncSession,
) -> None:
    tenant_a = Tenant(name="Tenant A", slug="tenant-a")
    tenant_b = Tenant(name="Tenant B", slug="tenant-b")
    db_session.add_all([tenant_a, tenant_b])
    await db_session.flush()

    user_a = User(
        tenant_id=tenant_a.id,
        email="same@example.com",
        hashed_password=hash_password("StrongPass123!"),
        first_name="User",
        last_name="A",
    )
    db_session.add(user_a)
    await db_session.commit()

    repo = UserRepository(db_session)
    assert await repo.get_by_id_and_tenant(user_a.id, tenant_a.id) is not None
    assert await repo.get_by_id_and_tenant(user_a.id, tenant_b.id) is None


async def test_single_tenant_mode_registration_and_login(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.settings import get_settings

    monkeypatch.setenv("TENANCY_ENABLED", "false")
    get_settings.cache_clear()

    reg = await client.post(
        "/api/v1/auth/register",
        json={
            "company_name": "Ignored In Single Tenant",
            "email": "solo@example.com",
            "password": "StrongPass123!",
            "first_name": "Solo",
            "last_name": "User",
        },
    )
    assert reg.status_code == 201

    login = await client.post(
        "/api/v1/auth/login",
        json={
            "email": "solo@example.com",
            "password": "StrongPass123!",
        },
    )
    assert login.status_code == 200
    assert login.json()["data"]["access_token"]


async def test_auth_disabled_toggle_blocks_auth_routes(
    client: AsyncClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from app.core.settings import get_settings

    monkeypatch.setenv("AUTH_ENABLED", "false")
    get_settings.cache_clear()

    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "a@b.com", "password": "StrongPass123!"},
    )
    assert resp.status_code == 404


async def test_phone_number_uniqueness_is_tenant_scoped(
    db_session: AsyncSession,
) -> None:
    tenant_a = Tenant(name="Phone Tenant A", slug="phone-tenant-a")
    tenant_b = Tenant(name="Phone Tenant B", slug="phone-tenant-b")
    db_session.add_all([tenant_a, tenant_b])
    await db_session.flush()

    user_a1 = User(
        tenant_id=tenant_a.id,
        email="u1@a.com",
        hashed_password=hash_password("StrongPass123!"),
        first_name="U1",
        last_name="A",
        phone_number="+15550001111",
    )
    user_b1 = User(
        tenant_id=tenant_b.id,
        email="u1@b.com",
        hashed_password=hash_password("StrongPass123!"),
        first_name="U1",
        last_name="B",
        phone_number="+15550001111",
    )
    db_session.add_all([user_a1, user_b1])
    await db_session.commit()

    duplicate_in_same_tenant = User(
        tenant_id=tenant_a.id,
        email="u2@a.com",
        hashed_password=hash_password("StrongPass123!"),
        first_name="U2",
        last_name="A",
        phone_number="+15550001111",
    )
    db_session.add(duplicate_in_same_tenant)
    with pytest.raises(IntegrityError):
        await db_session.commit()
    await db_session.rollback()
