"""Many alarms can be several problems. Each gets its own cause, its own receipts and its own person."""

from tests.step5.practice import run
from tests.step6.practice import desk
from tests.step7.practice import DISK, EMAILS, LOOKED_AT_THE_STORM, one_big_outage, problem, storm


def test_inc_008_ends_with_three_problems(store, settings):
    run(store, settings, storm(), name="INC-008", rounds=LOOKED_AT_THE_STORM)
    causes, [report] = store.causes(1), store.reports(1)
    assert store.case(1).state == "cause found", (report.missing, report.crossed_out)
    assert [one.certainty for one in causes] == ["proven"] * 3 and [one.separate for one in causes] == [False, True, True]
    assert sorted(n for one in causes for n in one.alarms) == list(range(1, 21))


def test_the_broken_machine_is_named_in_cloud_events():
    receipt = desk("INC-008").measure("?", "search_logs", service="cloud-events")
    assert any("host db-1 failed health checks" in note for note in receipt.notes)


def test_each_problem_has_its_own_person(store, settings):
    """Report: Who to call, with Split a storm."""
    run(store, settings, storm(), name="INC-008", rounds=LOOKED_AT_THE_STORM)
    call = store.reports(1)[0].call
    [wei], [hannah] = [one for one in call if one.startswith("Wei Chen")], [one for one in call if one.startswith("Hannah Brooks")]
    assert "problem 1" in wei and "problem 3" in wei and "problem 2" in hannah and "problem 2" not in wei


def test_twenty_alarms_are_one_case(store, settings):
    """Same alarm, same case, with Split a storm."""
    from tests.step2.practice import alarm
    run(store, settings, storm(), name="INC-008", rounds=LOOKED_AT_THE_STORM)
    assert store.add_case(alarm("INC-008")) == (store.case(1), False) and len(store.causes(1)) == 3


def test_one_big_outage_is_caught(store, settings):
    """The emails were slow 21 minutes before the database had its first sign of trouble."""
    ai = run(store, settings, one_big_outage(), one_big_outage(), name="INC-008", rounds=LOOKED_AT_THE_STORM)
    [report] = store.reports(1)
    assert store.case(1).state == "checks failed" and store.causes(1)[0].certainty != "proven"
    why = "began at 08:52, 21 minutes before the first sign of trouble at db-1"
    assert why in str(report.crossed_out) and why in ai.questions[-1].text


def test_the_judge_that_hears_it_can_split_them(store, settings):
    run(store, settings, one_big_outage(), storm(), name="INC-008", rounds=LOOKED_AT_THE_STORM)
    assert store.case(1).state == "cause found" and len(store.causes(1)) == 3


def test_an_alarm_that_nobody_explains_is_missing(store, settings):
    two = storm()
    two["causes"] = two["causes"][:2]
    run(store, settings, two, two, name="INC-008", rounds=LOOKED_AT_THE_STORM)
    assert store.case(1).state == "can't tell" and "No problem explains alarm 4 and 20 (web-2)" in str(store.reports(1)[0].missing)


def test_an_alarm_that_does_not_exist_is_caught(store, settings):
    bad = storm()
    bad["causes"][2]["alarms"] = [*DISK, 21]
    run(store, settings, bad, bad, name="INC-008", rounds=LOOKED_AT_THE_STORM)
    assert store.case(1).state == "checks failed" and "There's no alarm 21" in str(store.reports(1)[0].crossed_out)


def test_a_separate_problem_needs_its_own_proof(store, settings):
    bad = storm()
    bad["causes"][1] = problem("The email company got slow", EMAILS, receipts_for=[7], fault_in="notifications")
    run(store, settings, bad, bad, name="INC-008", rounds=LOOKED_AT_THE_STORM)
    missing = str(store.reports(1)[0].missing)
    assert store.case(1).state == "can't tell" and "Problem 2" in missing and "Only 1 receipt" in missing


def test_a_storm_that_does_not_say_where_the_fault_is(store, settings):
    vague = one_big_outage() | {"fault_in": None}
    run(store, settings, vague, vague, name="INC-008", rounds=LOOKED_AT_THE_STORM)
    assert store.case(1).state == "can't tell" and "where the fault is" in str(store.reports(1)[0].missing)


def test_the_judge_gets_the_alarms_on_a_receipt_only_if_there_are_several_services(store, settings):
    ai = run(store, settings, storm(), name="INC-008", rounds=LOOKED_AT_THE_STORM)
    [listed] = [one for one in store.receipts(1) if one.tool == "list_alarms"]
    assert "Alarm 4 rang at 09:13, and the trouble behind it began at 08:57. web-2, P4: disk /var/log above 85% for 15 minutes. It measured 0.86" in listed.notes
    assert "WHAT ALARMS ARE THERE" not in ai.questions[-1].text and "Alarm 20 rang at 09:20" in ai.questions[-1].text


def test_what_only_the_alarm_measured_counts_only_without_numbers_of_its_own():
    """web-2's disk is measured by another system. The notifications have their own numbers, so their alarm proves nothing new."""
    from aisre.check.enough_proof import counts, kind
    here = desk("INC-008")
    disk, emails = (here.measure("?", "read_alarms", service=one) for one in ("web-2", "notifications"))
    assert counts(disk) and kind(disk) == "alarms" and not counts(emails)
    assert not counts(here.measure("?", "list_alarms"))


def test_what_is_normal_ends_before_the_services_own_first_alarm():
    """The emails got slow at 08:52, the database failed at 09:14. The minutes between aren't normal for the emails."""
    here = desk("INC-008")
    emails = here.measure("?", "read_number", service="notifications", number="p50_ms", start="2026-10-28T08:52:00+00:00", end="2026-10-28T09:40:00+00:00")
    assert emails.normal == "149 to 215, 08:35 to 08:50"
    shop = here.measure("?", "read_number", service="checkout", number="errors", start="2026-10-28T09:14:00+00:00", end="2026-10-28T09:20:00+00:00")
    assert shop.normal.endswith("08:35 to 09:12")


def test_without_minutes_a_test_starts_where_the_trouble_of_that_service_did():
    from aisre.investigate.desk import Pick, exactly
    from tests.step4.practice import pick
    here = desk("INC-008")
    begins = {one: exactly(Pick.model_validate(pick(service=one)), here)["start"][11:16] for one in ("notifications", "web-2", "checkout")}
    assert begins == {"notifications": "08:52", "web-2": "08:57", "checkout": "09:14"}


def test_code_measures_how_slow_the_earlier_trouble_was(store, settings):
    """In a real run nobody measured the slow emails. Then only log lines spoke for that problem, and that's not enough."""
    run(store, settings, storm(), name="INC-008", rounds=LOOKED_AT_THE_STORM)
    [slow] = [one for one in store.receipts(1) if one.question == "How slow was notifications, from its own first alarm on?"]
    assert (slow.value, slow.normal) == (10744, "149 to 215, 08:35 to 08:50")


def test_the_judge_thinks_less_in_a_storm_and_nowhere_else(store, settings):
    """With 20 alarms in several problems it used up its whole answer for thinking, and wrote nothing."""
    from tests.step7.practice import COMPARED_THE_ORDERS, double_discount
    ai = run(store, settings, storm(), name="INC-008", rounds=LOOKED_AT_THE_STORM)
    assert [one.thinking for one in ai.questions] == ["medium"] * 3 + ["low"]
    ai = run(store, settings, double_discount(), name="INC-013", rounds=COMPARED_THE_ORDERS)
    assert {one.thinking for one in ai.questions} == {"medium"}


def test_a_problem_whose_cause_nobody_knows_says_so(store, settings):
    """It stands next to the first cause, so no other cause fits it better. The receipts just don't show its own."""
    unknown = storm()
    unknown["causes"][1]["family"] = "insufficient evidence"
    run(store, settings, unknown, name="INC-008", rounds=LOOKED_AT_THE_STORM)
    emails = store.causes(1)[1]
    assert store.case(1).state == "cause found" and emails.certainty == "not enough proof"
    assert "This is a separate problem, and no receipt shows its cause" in str(emails.model_dump())
