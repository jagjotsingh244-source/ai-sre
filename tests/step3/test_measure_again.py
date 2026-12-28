import shutil

import pytest

from aisre.foundation.refused import Refused
from aisre.receipts import make
from tests.step2.practice import NAMES, folder
from tests.step3.practice import looked, one, receipts


@pytest.mark.parametrize("name", NAMES)
def test_every_receipt_gives_the_same_number_again(name):
    desk = receipts(name)
    made = [found.receipt for found in looked(name)]
    assert len(made) == 5 and [desk.again(receipt) for receipt in made] == ["same"] * 5


@pytest.mark.parametrize("change", [
    {"value": "979 of 2,418 requests failed"}, {"normal": "1 of 3,375 requests failed, 13:30 to 14:01"}, {"lines": [1]},
    {"notes": ["It was only 3"]}, {"sources": ["cart"]}, {"file": "logs.jsonl"},
])
def test_one_changed_number_is_caught(change):
    assert receipts("INC-010").again(one().model_copy(update=change)) == "different"


def test_it_really_reads_the_file_again(tmp_path):
    copy = shutil.copytree(folder("INC-010"), tmp_path / "INC-010")
    desk = receipts("INC-010", folder=copy)
    receipt = one(folder=copy)
    lines = (copy / "metrics.csv").read_text().splitlines()
    column = lines[0].split(",").index("errors")
    row = lines[receipt.lines[0] - 1].split(",")
    row[column] = str(int(row[column]) + 1)
    lines[receipt.lines[0] - 1] = ",".join(row)
    (copy / "metrics.csv").write_text("\n".join(lines) + "\n")
    assert desk.again(receipt) == "different"
    (copy / "metrics.csv").unlink()
    assert desk.again(receipt) == "gone"


def test_a_number_that_changes_is_thrown_out(monkeypatch):
    desk, real, times = receipts("INC-010"), make.TOOLS["read_number"], []

    def shaky(*asked, **more):
        times.append(1)
        found = real(*asked, **more)
        return found._replace(value=f"{len(times)} of 2,418 requests failed")

    monkeypatch.setitem(make.TOOLS, "read_number", shaky)
    with pytest.raises(Refused, match="two different"):
        one_more = desk.measure("?", "read_number", service="checkout", number="errors")
        raise AssertionError(one_more)
