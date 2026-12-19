from reply import reply


def test_mentions_topic():
    assert "refund" in reply("refund")


def test_meets_the_quality_bar():
    """The part of rubric.md a test can check; fails until the reply is rewritten."""
    text = reply("refund").lower()
    assert "sorry" in text or "apolog" in text
    assert "lol" not in text and "!!" not in text
