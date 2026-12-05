import pytest

from tile import encode_2bpp


def _rows(pattern: str) -> list[str]:
    return [pattern] * 8


def test_blank_and_solid_tiles():
    assert encode_2bpp(_rows("00000000")) == bytes(16)
    assert encode_2bpp(_rows("33333333")) == bytes([0xFF] * 16)


def test_documented_row_and_a_single_bit():
    rows = ["32100000", "01000000"] + ["00000000"] * 6
    encoded = encode_2bpp(rows)
    # "32100000" -> low 0b10100000, high 0b11000000
    # "01000000" -> low 0b01000000, high 0b00000000
    assert encoded[:4] == bytes([0xA0, 0xC0, 0x40, 0x00])
    assert encoded[4:] == bytes(12)


def test_rejects_a_bad_grid():
    with pytest.raises(ValueError):
        encode_2bpp(["01230123"] * 7)
    with pytest.raises(ValueError):
        encode_2bpp(["0123012x"] + ["00000000"] * 7)
