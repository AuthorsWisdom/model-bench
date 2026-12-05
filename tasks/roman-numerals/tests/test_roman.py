import pytest

from roman import to_roman


@pytest.mark.parametrize(
    ("number", "numeral"),
    [
        (1, "I"),
        (4, "IV"),
        (9, "IX"),
        (58, "LVIII"),
        (1994, "MCMXCIV"),
        (3999, "MMMCMXCIX"),
    ],
)
def test_known_values(number, numeral):
    assert to_roman(number) == numeral


@pytest.mark.parametrize("number", [0, 4000, -1, True])
def test_out_of_range(number):
    with pytest.raises(ValueError):
        to_roman(number)
