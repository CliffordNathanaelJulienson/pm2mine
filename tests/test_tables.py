import pandas as pd
import pytest

from pm2mine.tables import DataError, read_table

FRAME = pd.DataFrame({"ticket_id": ["T-1", "T-2"], "event": ["Asked", "Done"]})


@pytest.mark.parametrize("name, separator", [
    ("jobs.csv", ","), ("jobs.csv", ";"), ("jobs.txt", "|"), ("jobs.tsv", "\t"),
])
def test_the_separator_is_worked_out_from_the_header(tmp_path, name, separator):
    FRAME.to_csv(tmp_path / name, sep=separator, index=False)

    assert list(read_table(tmp_path / name).columns) == ["ticket_id", "event"]


def test_an_excel_file_can_be_read(tmp_path):
    FRAME.to_excel(tmp_path / "jobs.xlsx", index=False)

    assert read_table(tmp_path / "jobs.xlsx").values.tolist() == FRAME.values.tolist()


def test_a_file_that_is_not_really_excel_is_explained(tmp_path):
    (tmp_path / "jobs.xlsx").write_text("not a spreadsheet", encoding="utf-8")

    with pytest.raises(DataError, match="as a spreadsheet"):
        read_table(tmp_path / "jobs.xlsx")


def test_the_wrong_encoding_is_explained(tmp_path):
    (tmp_path / "jobs.csv").write_bytes("ticket_id,event\nT-1,Reçu\n".encode("cp1252"))

    with pytest.raises(DataError, match="cp1252"):
        read_table(tmp_path / "jobs.csv")
    assert read_table(tmp_path / "jobs.csv", encoding="cp1252")["event"][0] == "Reçu"


def test_an_empty_file_is_explained(tmp_path):
    (tmp_path / "jobs.csv").write_text("", encoding="utf-8")

    with pytest.raises(DataError, match="is empty"):
        read_table(tmp_path / "jobs.csv")
