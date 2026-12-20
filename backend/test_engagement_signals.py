import pytest

from app.engagement import EngagementTracker


@pytest.mark.parametrize(
    "text, buying, rejection",
    [
        ("I'm interested.", 1, 0),
        ("I'm not interested.", 0, 1),
        ("I'M NOT INTERESTED.", 0, 1),
        ("I'm not interested in purchasing, but I'd like a demo.", 1, 1),
        ("I'm not interested, but my colleague is interested.", 1, 1),
    ],
)
def test_buying_and_rejection_signals(text, buying, rejection):
    tracker = EngagementTracker()
    state = tracker.update({"text": text}, is_client=True)

    assert state["buying_signals"] == buying
    assert state["rejection_signals"] == rejection
