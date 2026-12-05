import pytest

from columns import sum_column


def test_sums_a_numeric_column():
    text = "name,score\na,1.5\nb,2\n"
    assert sum_column(text, "score") == pytest.approx(3.5)


def test_quoted_commas_do_not_shift_columns():
    text = 'name,note,score\n"a","hello, world",4\nb,"x",1.25\n'
    assert sum_column(text, "score") == pytest.approx(5.25)


def test_missing_column():
    with pytest.raises(KeyError):
        sum_column("name\na\n", "score")
