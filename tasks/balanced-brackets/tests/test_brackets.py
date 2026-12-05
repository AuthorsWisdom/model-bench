from brackets import is_balanced


def test_nested_and_empty():
    assert is_balanced("") is True
    assert is_balanced("()") is True
    assert is_balanced("([]){}") is True
    assert is_balanced("a(b[c]{d})") is True


def test_unbalanced():
    assert is_balanced("(") is False
    assert is_balanced("([)]") is False
    assert is_balanced("{[}]") is False
    assert is_balanced(")") is False
