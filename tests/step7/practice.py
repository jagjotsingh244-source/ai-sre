"""Judge's answers for the two strangest incidents: 20 alarms with three problems, and a shop where nothing fails."""

from tests.step4.practice import pick, round_of
from tests.step5.practice import idea, said
from tests.step6.practice import answer

EMAILS, DISK = [1, 2, 3, 13], [4, 20]
DATABASE = [n for n in range(1, 21) if n not in EMAILS + DISK]

# R1 to R5 are the first look. These are R6 to R9. Then code adds the alarms: R10 lists them all, R11 and R12 are what web-2 and edge measured
LOOKED_AT_THE_STORM = [
    round_of(pick("search_logs", service="cloud-events"), pick("read_number", service="notifications", number="p50_ms", start="08:35", would_sink="Emails only got slow with the database"),
             pick("search_logs", service="web-2", words="logrotate", start="08:35")),
    round_of(pick("search_logs", service="synthetics", words="order-email FAILED", start="08:35")),
    round_of(done=True, sink_test=7),
]
COMPARED_THE_ORDERS = [
    round_of(pick("compare_groups", service="checkout", groups_of="orders", by="coupon", would_sink="Orders without a coupon are wrong too")),
    round_of(done=True, sink_test=6),
]


def problem(sentence, alarms, **more):
    """One of the separate problems of a storm."""
    return idea(sentence, **{"change": None, "family": "dependency down", "alarms": alarms, "separate": True} | more)


def storm(**more):
    """All three problems, each with its own alarms and receipts. The database comes first, because it's the worst."""
    return answer(
        problem("The database machine db-1 stopped", DATABASE, separate=False, receipts_for=[2, 3, 6], fault_in="db-1"),
        problem("The email company got slow", EMAILS, receipts_for=[7, 9], fault_in="notifications", family="degradation"),
        problem("The disk for the logs on web-2 is almost full", DISK, receipts_for=[8, 11], fault_in="web-2", family="degradation"),
        **{"action": "call someone", "fault_in": "db-1"} | more)


def one_big_outage(**more):
    return answer(idea("One big database outage explains everything", change=None, family="dependency down", receipts_for=[2, 3, 6], **more), action="call someone", fault_in="db-1")


def double_discount(**more):
    right = idea("A change takes the coupon discount off twice", change="90854f3", family="wrong behaviour", receipts_for=[4, 6], receipts_against=[])
    return answer(right, **{"action": "undo one change", "wrong_charges": True, "fault_in": "checkout",
                            "noticed": [said("Customers with a coupon paid too little.", 6)], "how_bad": [said("105 of 105 orders with a coupon were wrong.", 6)]} | more)
