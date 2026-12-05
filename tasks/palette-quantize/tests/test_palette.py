import pytest

from palette import nearest_palette


def test_exact_match_and_empty_pixels():
    palette = [(9, 9, 9), (1, 2, 3), (4, 5, 6)]
    assert nearest_palette([(1, 2, 3)], palette) == [1]
    assert nearest_palette([], palette) == []


def test_tie_keeps_the_lower_index():
    # Both entries are distance-squared 4 from the pixel.
    palette = [(5, 5, 7), (7, 5, 5)]
    assert nearest_palette([(5, 5, 5)], palette) == [0]


def test_nearest_of_three():
    palette = [(0, 0, 0), (250, 0, 0), (0, 0, 250)]
    assert nearest_palette([(200, 0, 0), (0, 0, 200), (0, 0, 0)], palette) == [1, 2, 0]


def test_empty_palette():
    with pytest.raises(ValueError):
        nearest_palette([(0, 0, 0)], [])
