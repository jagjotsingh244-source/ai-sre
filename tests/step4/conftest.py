import pytest

from aisre.timeline.store import Store


@pytest.fixture
def store(database):
    with Store(database) as store:
        yield store
