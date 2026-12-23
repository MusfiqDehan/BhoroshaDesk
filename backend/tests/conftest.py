import pytest

from app.core.database import engine


@pytest.fixture(autouse=True)
async def _dispose_engine():
    yield
    await engine.dispose()
