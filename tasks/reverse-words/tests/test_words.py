from words import reverse_words


def test_two_words():
    assert reverse_words("ab cd") == "ba dc"


def test_keeps_repeated_spaces():
    assert reverse_words("ab  cd") == "ba  dc"


def test_single_word_and_empty():
    assert reverse_words("Hello") == "olleH"
    assert reverse_words("") == ""
    assert reverse_words("a") == "a"
