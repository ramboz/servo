from solver import f


def test_contradiction():
    assert f(1) == 2
    assert f(1) == 3
