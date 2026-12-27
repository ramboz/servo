"""Spec 056, slice 05: the reviewer may add remarks. They are shown, and count for nothing."""

import json

import pytest
from test_review import WRONG, Hub, review

NOTE = "README.md:3, still says that the limit is 5"


@pytest.fixture
def hub(project):
    return Hub(project)


def answer(remarks, *blockers):
    return {"text": json.dumps({"verdict": "fail" if blockers else "pass", "read": "WORD", "blockers": list(blockers),
                                "remarks": remarks})}


def shown(hub):
    return hub.data["comments"][-1]["body"].split(" -->\n", 1)[1]


def test_ac1_the_reviewer_is_told_about_remarks_and_weak_tests():
    text = review.Path(review.__file__).with_suffix(".md").read_text(encoding="utf-8")
    assert "follow the test through that code by hand: does it fail?" in text
    assert "that can't fail for what it says it checks, if no other test would fail for it either" in text
    assert "A remark is anything else" in text and '"remarks": ["file:line, what a person should know"]}' in text


@pytest.mark.parametrize("blockers", [[], [WRONG]])
def test_ac2_and_ac3_they_stand_below_the_blockers_and_count_for_nothing(hub, built, blockers):
    hub.push(built)
    r = hub.review(answer([NOTE], *blockers))
    assert (r["code"], r["blockers"], r["remarks"], r["round"]) == (bool(blockers), blockers, [NOTE], 1), r["text"]
    above = f"\n\n```\n- {WRONG}\n```" if blockers else ""
    assert shown(hub).endswith(f"of 2{above}\n\nRemarks, which don't count for the verdict:\n\n```\n- {NOTE}\n```")
    done = hub.servo("review", "7")
    assert f"\n  remark, doesn't count: {NOTE}\ncost: $0.00" in done.out, done.text


@pytest.mark.parametrize("remarks, left", [
    ("a.py:1, no list", []), ([7, None, "no line", NOTE], [NOTE]), ([f"a.py:{i}, x" for i in range(9)], [f"a.py:{i}, x" for i in range(5)]),
    (["project/a.py:1, " + "x" * 600], ["a.py:1, " + "x" * 492]),
])
def test_ac4_and_ac5_bad_ones_are_dropped_cleaned_or_cut(hub, built, remarks, left):
    hub.push(built)
    r = hub.review(answer(remarks))
    assert (r["code"], r["remarks"]) == (0, left), r["text"]


def test_ac5_remarks_are_left_out_before_a_blocker_is_cut_for_them():
    blockers, remarks = [f"a.py:{i}, ".ljust(1000, "x") for i in range(30)], [f"b.py:{i}, ".ljust(500, "x") for i in range(5)]
    record = {"commit": "a" * 40, "round": 1, "verdict": "fail", "blockers": blockers, "remarks": remarks}
    text = review._comment(record, 2)
    assert record["blockers"] == blockers and record["remarks"] == remarks[:len(record["remarks"])]
    assert len(record["remarks"]) < 5 and len(text) < 65536


@pytest.mark.parametrize("more", [{}, {"remarks": "text"}, {"remarks": [3]}])
def test_ac6_an_older_or_odd_comment_still_counts(more):
    record = {"commit": "a" * 40, "round": 1, "verdict": "pass", "blockers": [], **more}
    assert review._record(f"<!-- servo-review {json.dumps(record)} -->")["remarks"] == []
