"""Promise 14: it only offers a fix that failed first and then worked, on a copy. The real room says so in tests/step10/test_real_room.py."""

import pytest

from tests.step10.test_lab import Room, _never, _try


def test_undoing_an_innocent_change_isnt_offered():
    """INC-013: the banner in the emails came after the guilty change. Taking it back leaves the wrong amounts where they were."""
    tried = _try("INC-013", "68541c1", Room("INC-013", lambda work, files: True, ["charged a wrong amount"]))
    assert tried.fix is None and "46" not in tried.not_offered[0].why and "still failed in the copy" in tried.not_offered[0].why


@pytest.mark.parametrize("told, why", [([], "never failed"), ([["KeyError: 'another one'"]] * 5, "another error")])
def test_a_copy_that_didnt_fail_the_same_way_proves_nothing(told, why):
    def room(work, files, settings, rush):
        return {"tests": {"ran": 52, "passed": True}, "customers": 60, "failed": told}
    tried = _try("INC-002", "9667caa", room)
    assert tried.fix is None and all(why in one.why for one in tried.not_offered) and tried.not_offered


def test_one_customer_who_still_fails_is_one_too_many():
    def room(work, files, settings, rush, seen=[]):
        seen.append(files)
        return {"tests": {"ran": 52, "passed": True}, "customers": 60, "failed": [["card processor request timed out after 300 ms (attempt 2/2)"]] * (30 if len(seen) == 1 else 1)}
    assert _try("INC-002", "9667caa", room).fix is None


def test_a_good_one_is_offered():
    assert _try("INC-002", "9667caa", Room("INC-002", _never)).fix
