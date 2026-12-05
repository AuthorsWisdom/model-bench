from double import double


def test_positive():
    assert double(2) == 4


def test_zero():
    assert double(0) == 0


def test_negative():
    assert double(-3) == -6
