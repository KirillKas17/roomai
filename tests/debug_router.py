import pytest
from httpx import AsyncClient, ASGITransport
from main import app

@pytest.mark.asyncio
async def test_debug_routes():
    print('REGISTERED ROUTES:')
    for route in app.routes:
        print(f'{getattr(route, "methods", "None")} {getattr(route, "path", "None")}')

    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url='http://test') as ac:
        res = await ac.post('/api/v1/sessions/', json={'project_id': 'c5668b6a-a2c6-439e-a4cf-dbc2e99db645'})
        print(f'STATUS /api/v1/sessions/: {res.status_code}')
