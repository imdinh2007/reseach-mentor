import pytest

from mentor.stages import STAGE_IDS, STAGES, stage_by_id


def test_stages_are_ordered_and_addressable() -> None:
    assert len(STAGES) == 8
    assert STAGE_IDS[0] == "topic_gap"
    assert stage_by_id("methodology").number == 4
    with pytest.raises(KeyError, match="unknown"):
        stage_by_id("unknown")
