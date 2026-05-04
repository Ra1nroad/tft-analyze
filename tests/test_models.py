import pytest

from tft_analyze.models import CompStat


def test_from_places_math_correct():
    # places: [1st, 2nd, 3rd, 4th, 5th, 6th, 7th, 8th, total]
    places = [10, 20, 30, 40, 30, 20, 10, 0, 160]
    sample_size = 1000
    stat = CompStat.from_places("test_id", "Test Comp", places, sample_size)

    assert stat.cluster_id == "test_id"
    assert stat.games_count == 160
    # avg = (1*10 + 2*20 + 3*30 + 4*40 + 5*30 + 6*20 + 7*10 + 8*0) / 160
    #     = (10 + 40 + 90 + 160 + 150 + 120 + 70 + 0) / 160 = 640/160 = 4.0
    assert stat.avg_placement == pytest.approx(4.0)
    # top4 = (10+20+30+40)/160 = 100/160 = 0.625
    assert stat.top4_rate == pytest.approx(0.625)
    # win = 10/160 = 0.0625
    assert stat.win_rate == pytest.approx(0.0625)
    # play_rate = 160/1000 = 0.16
    assert stat.play_rate == pytest.approx(0.16)


def test_from_places_rejects_wrong_length():
    with pytest.raises(ValueError, match="9 elements"):
        CompStat.from_places("x", "x", [1, 2, 3, 4, 5, 6, 7, 8], 100)


def test_from_places_rejects_zero_count():
    with pytest.raises(ValueError, match="count"):
        CompStat.from_places("x", "x", [0, 0, 0, 0, 0, 0, 0, 0, 0], 100)


def test_from_places_zero_sample_size_does_not_crash():
    # sample_size=0 (no games at all) should yield play_rate=0, not divide by zero
    stat = CompStat.from_places("x", "x", [1, 1, 1, 1, 1, 1, 1, 1, 8], 0)
    assert stat.play_rate == 0.0
    assert stat.avg_placement == pytest.approx(4.5)
