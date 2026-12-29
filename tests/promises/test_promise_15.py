"""Promise 15: nothing changes without your two yeses for this exact fix, and then only our practice shop, once.

One changed letter, a yes that's 31 minutes old, a missing second yes, another shop and a second try: each one is refused, and the shop's version stays the same."""

from tests.step11.conftest import clock, settings  # noqa: F401
from tests.step11.test_dispatcher import (  # noqa: F401
    broken,
    test_a_fix_that_changed_after_the_yeses_is_refused,
    test_a_missing_yes_is_refused,
    test_a_yes_that_is_31_minutes_old_is_refused,
    test_after_two_yeses_the_good_version_runs_again,
    test_its_key_opens_our_shop_and_no_other,
)
