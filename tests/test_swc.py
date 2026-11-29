from pathlib import Path

import numpy as np
import pytest

from dendrometer.swc import load_swc, parse_swc
from dendrometer.schema import IssueCode

Y_TREE = """\
# comment lines are skipped
1 1  0   0 0 5 -1
2 1  0   5 0 5  1
3 1  0  -5 0 5  1
4 3 10   0 0 1  1
5 3 20   0 0 1  4
6 3 30  10 0 1  5
7 3 30 -10 0 1  5
"""

FIXTURES = sorted((Path(__file__).parents[1] / "data" / "fixtures").rglob("*.swc"))


def test_parses_y_tree():
    m, issues = parse_swc(Y_TREE, "y")
    assert issues == []
    assert m.xyz.shape == (7, 3)
    np.testing.assert_array_equal(m.types, [1, 1, 1, 3, 3, 3, 3])
    np.testing.assert_array_equal(m.parent_index, [-1, 0, 0, 0, 3, 4, 4])


@pytest.mark.parametrize("path", FIXTURES, ids=lambda p: p.name)
def test_fixture_loads(path):
    m = load_swc(path).morphology
    assert m is not None
    assert m.parent_index[0] == -1
    assert (m.parent_index[1:] >= 0).all()
    assert (m.parent_index[1:] < np.arange(1, len(m.parent_index))).all()


FATAL_FILES = {
    IssueCode.NO_ROOT: """\
1 1 0 0 0 5 2
2 3 10 0 0 1 1
""",
    IssueCode.MULTIPLE_ROOTS: """\
1 1 0 0 0 5 -1
2 3 10 0 0 1 -1
""",
    IssueCode.UNPARSEABLE_ROW: """\
1 1 0 0 0 5 -1
2 3 ten 0 0 1 1
""",
    IssueCode.DUPLICATE_ID: """\
1 1 0 0 0 5 -1
2 3 10 0 0 1 1
2 3 20 0 0 1 1
""",
    IssueCode.MISSING_PARENT: """\
1 1 0 0 0 5 -1
2 3 10 0 0 1 9
""",
    IssueCode.DISCONNECTED: """\
1 1 0 0 0 5 -1
2 3 10 0 0 1 1
3 3 20 0 0 1 4
4 3 30 0 0 1 3
""",
    IssueCode.NO_DENDRITE: """\
1 1 0 0 0 5 -1
2 1 0 5 0 5 1
""",
}


@pytest.mark.parametrize("code", FATAL_FILES, ids=str)
def test_fatal_issue(code):
    m, issues = parse_swc(FATAL_FILES[code], "bad")
    assert m is None
    assert [issue.code for issue in issues] == [code]


@pytest.mark.parametrize(
    "text",
    ["", "# only a comment\n", "1 1 0 0 0 5\n", "nan nan\n", "1 3 nan 0 0 1 -1\n", "1 3 0 0 0 1 1\n"],
)
def test_garbage_never_raises(text):
    m, issues = parse_swc(text, "bad")
    assert m is None and issues