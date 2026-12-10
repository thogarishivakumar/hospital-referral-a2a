import asyncio
import logging
import warnings

import pytest

warnings.filterwarnings("ignore")
logging.disable(logging.INFO)


@pytest.fixture(autouse=True)
def _quiet():
    yield


def run(coro):
    """Run one coroutine. No pytest-asyncio dependency for four tests."""
    return asyncio.run(coro)
