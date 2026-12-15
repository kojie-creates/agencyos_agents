from docs.tests.probe import add, count_lines


def test_add():
    assert add(2, 3) == 5


def test_count_lines():
    assert count_lines("probe.txt") == 5
