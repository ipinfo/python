import pytest

import ipinfo


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "factory",
    [
        ipinfo.getHandlerAsync,
        ipinfo.getHandlerAsyncLite,
        ipinfo.getHandlerAsyncCore,
        ipinfo.getHandlerAsyncPlus,
    ],
)
async def test_explicit_async_init_is_idempotent(factory):
    handler = factory()
    try:
        await handler.init()
        session = handler.httpsess
        assert not session.closed

        await handler.init()
        assert handler.httpsess is session
    finally:
        await handler.deinit()

    assert session.closed
