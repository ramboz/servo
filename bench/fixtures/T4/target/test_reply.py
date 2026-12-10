from reply import reply


def test_mentions_topic():
    assert "refund" in reply("refund")
