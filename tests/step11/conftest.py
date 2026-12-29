import pytest

from tests.step11.practice import CODE, Clock
from tests.step4.conftest import store  # noqa: F401


@pytest.fixture
def clock():
    return Clock()


@pytest.fixture
def settings(settings, tmp_path):
    """A practice shop that nobody reaches. The tests that need a running one put it in."""
    return settings.model_copy(update={"approval_code": CODE, "practice_shop": tmp_path / "pinecart-live"})
