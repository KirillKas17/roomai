import pytest
from httpx import AsyncClient, ASGITransport
from main import app

@pytest.mark.asyncio
async def test_admin_affiliate_logger_crash():
    """
    Доказывает баг в api/routes/admin_affiliate.py: при вызове verify_admin_access
    с некорректным токеном происходит NameError, так как логгер не импортирован,
    возвращая HTTP 500 вместо HTTP 403.
    """
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        res = await ac.get(
            "/api/v1/admin/affiliate/dashboard",
            headers={"x-admin-token": "wrong_token"}
        )
        assert res.status_code == 403
