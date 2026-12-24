import ipinfo
from ipinfo.handler import Handler
from ipinfo.handler_async import AsyncHandler
from ipinfo.handler_max import HandlerMax
from ipinfo.handler_max_async import AsyncHandlerMax


def test_get_handler():
    handler = ipinfo.getHandler()
    assert isinstance(handler, Handler)


def test_get_handler_async():
    handler = ipinfo.getHandlerAsync()
    assert isinstance(handler, AsyncHandler)


def test_get_handler_max():
    handler = ipinfo.getHandlerMax("mytesttoken")
    assert isinstance(handler, HandlerMax)
    assert handler.access_token == "mytesttoken"


def test_get_handler_async_max():
    handler = ipinfo.getHandlerAsyncMax("mytesttoken")
    assert isinstance(handler, AsyncHandlerMax)
    assert handler.access_token == "mytesttoken"
