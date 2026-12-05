from slug import slugify


def test_punctuation_and_case():
    assert slugify("Hello, World!") == "hello-world"


def test_collapses_separators_and_trims():
    assert slugify("  A--B  ") == "a-b"
    assert slugify("C++") == "c"
    assert slugify("") == ""
