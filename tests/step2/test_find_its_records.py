import pytest

from aisre.foundation.records import read_rows
from aisre.foundation.refused import Refused
from aisre.intake.records import find_records
from tests.step2.practice import SETTINGS, alarm


def test_a_case_gets_the_folder_its_alarm_names():
    assert find_records(alarm("INC-010"), SETTINGS.incidents_folder).name == "INC-010"


@pytest.mark.parametrize("asked", ["INC-007", "../INC-007", "INC-010/../INC-007", "", ".", "/", "inc-010"])
def test_another_incidents_records_are_refused(asked):
    with pytest.raises(Refused, match="only read the records of INC-010"):
        find_records(alarm("INC-010"), SETTINGS.incidents_folder, asked)


def test_an_incident_without_records_gets_a_clear_no(tmp_path):
    with pytest.raises(Refused, match="no records for INC-010"):
        find_records(alarm("INC-010"), tmp_path)


def test_a_link_to_another_folder_does_not_count(tmp_path):
    (tmp_path / "INC-010").symlink_to(SETTINGS.incidents_folder / "INC-007")
    with pytest.raises(Refused):
        find_records(alarm("INC-010"), tmp_path)


@pytest.mark.parametrize("name", ["../INC-007/logs.jsonl", "/etc/passwd", "answers.json", "", ".."])
def test_only_the_files_of_an_incident_can_be_opened(name):
    with pytest.raises(Refused):
        read_rows(SETTINGS.incidents_folder / "INC-010", name)


def test_a_file_that_is_not_there_is_not_an_empty_one(tmp_path):
    with pytest.raises(Refused, match="no logs.jsonl"):
        read_rows(tmp_path, "logs.jsonl")


def test_personal_data_is_hidden_before_anyone_gets_a_line():
    rows = str(read_rows(SETTINGS.incidents_folder / "INC-013", "logs.jsonl"))
    raw = (SETTINGS.incidents_folder / "INC-013" / "logs.jsonl").read_text()
    assert raw.count("@") > 100 and "[email]" in rows and "[card]" in rows
    assert "@" not in rows
