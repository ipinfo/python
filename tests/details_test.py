import copy
import pickle

import pytest

from ipinfo.details import Details
from ipinfo.handler import Handler


def test_init():
    data = {"foo": "bar"}
    details = Details(data)
    assert details.details == data


def test_getattr_success():
    data = {"foo": "bar"}
    details = Details(data)
    assert details.foo == data["foo"]


def test_getattr_fail():
    data = {"foo": "bar"}
    details = Details(data)
    with pytest.raises(Exception):
        details.blah


def test_all():
    data = {"foo": "bar", "ham": "eggs"}
    details = Details(data)
    assert details.all == data


@pytest.mark.parametrize(
    "duplicate",
    [copy.copy, copy.deepcopy, lambda obj: pickle.loads(pickle.dumps(obj))],
    ids=["copy", "deepcopy", "pickle"],
)
def test_copy_and_pickle(duplicate):
    # a bogon address is answered locally, without an API request
    details = Handler().getDetails("127.0.0.1")
    duplicated = duplicate(details)
    assert duplicated.all == details.all
    assert duplicated.bogon is True
    with pytest.raises(AttributeError):
        duplicated.blah
