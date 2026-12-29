"""The last four promises are broken on purpose once too, each in a throwaway copy of the code. The command has to say which one it was."""

from concurrent.futures import ThreadPoolExecutor

from aisre.proof.promises import ON_THIS_MAC, on_this_mac
from tests.step12.test_sixteen_promises import broken_copy

BROKEN = {
    17: ("timeline/store.py", "where state = 'working' and server = %(server)s and", "where state = 'working' and"),
    18: ("proof/fingerprint.py", 'return None if counts and counts[-1]["passed"] else NOT_PASSED', "return None"),
    19: ("timeline/store.py", "if one.confirmed_at < before]", "]"),
    20: ("intake/storm.py", "if needs(part, other) and apart(one) <= NEAR:", "if apart(one) <= NEAR:"),
}


def test_the_last_four_are_kept_and_each_broken_one_is_named(tmp_path):
    assert list(ON_THIS_MAC) == list(range(11, 21)) and "neither part needs the other" in ON_THIS_MAC[20]
    assert [(row["number"], row["problems"]) for row in on_this_mac(BROKEN)] == [(number, []) for number in BROKEN]
    beside = {17: 20, 18: 20, 19: 20, 20: 18}
    with ThreadPoolExecutor(2) as together:
        ran = list(together.map(lambda number: on_this_mac([number, beside[number]], broken_copy(tmp_path, number, BROKEN)), BROKEN))
    for number, rows in zip(BROKEN, ran):
        assert {row["number"]: not row["problems"] for row in rows} == {number: False, beside[number]: True}, (number, rows)
