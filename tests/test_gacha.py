import random

import pytest

from app import gacha
from app.config import RATES_PATH

COST, BANNERS = gacha.load_rates(RATES_PATH, standard_ssr_count=24)
CHAR = BANNERS["limited_char"]
SPECIFIC = BANNERS["standard_specific"]
GUARANTEED = [b for b in BANNERS.values() if b.guaranteed]


def simulate(banner, trials=100_000, seed=1):
    rng = random.Random(seed)
    total = 0
    for _ in range(trials):
        c = l = n = 0
        while True:
            n += 1
            if c + 1 >= banner.hard_pity or rng.random() < banner.ssr_rate:
                c = 0
                if l >= banner.max_losses or rng.random() < banner.pickup_rate:
                    break
                l += 1
            else:
                c += 1
        total += n
    return total / trials


def test_dist_sums_to_one():
    for b in BANNERS.values():
        assert sum(gacha.single_dist(b)) == pytest.approx(1.0)


def test_worst_case_is_90_for_limited_char():
    assert gacha.worst_case(gacha.single_dist(CHAR)) == 90


def test_hard_pity_boundary():
    # 천장 29에서는 다음 뽑기 SSR 확정, 픽뚫 2회면 픽업 확정 → 1뽑에 100%
    dist = gacha.single_dist(CHAR, pity=29, losses=2)
    assert dist[1] == pytest.approx(1.0)


def test_expected_matches_monte_carlo():
    for b in GUARANTEED:
        assert gacha.expected(gacha.single_dist(b)) == pytest.approx(simulate(b), abs=0.5)


def test_multi_dist_expectation_is_additive():
    single = gacha.expected(gacha.single_dist(CHAR))
    assert gacha.expected(gacha.multi_dist(CHAR, 3)) == pytest.approx(3 * single)


def test_pulls_available():
    assert gacha.pulls_available(8400, 3, COST) == 45
    assert gacha.pulls_available(199, 0, COST) == 0


def test_invalid_state():
    with pytest.raises(ValueError):
        gacha.single_dist(CHAR, pity=30)


def test_two_digit_copies():
    dist = gacha.multi_dist(CHAR, 99)
    assert sum(dist) == pytest.approx(1.0)
    assert gacha.worst_case(dist) == 99 * 90
    assert gacha.expected(dist) == pytest.approx(99 * gacha.expected(gacha.single_dist(CHAR)))


def test_no_guarantee_banner():
    assert not SPECIFIC.guaranteed
    assert SPECIFIC.pickup_rate == pytest.approx(1 / 24)
    dist = gacha.single_dist(SPECIFIC)
    assert sum(dist) == pytest.approx(1.0, abs=1e-8)
    # SSR 하나당 평균 뽑기 ÷ 특정 캐릭터일 확률
    per_ssr = gacha.expected(gacha.single_dist(BANNERS["standard"]))
    assert gacha.expected(dist) == pytest.approx(per_ssr * 24, rel=1e-6)


def test_no_guarantee_multi_uses_fft_and_stays_normalized():
    dist = gacha.multi_dist(SPECIFIC, 16)
    assert float(dist.sum()) == pytest.approx(1.0, abs=1e-6)
    assert gacha.expected(dist) == pytest.approx(16 * gacha.expected(gacha.single_dist(SPECIFIC)), rel=1e-6)


def test_apply_pull():
    assert gacha.apply_pull(CHAR, 5, 1, "miss") == (6, 1)
    assert gacha.apply_pull(CHAR, 29, 1, "miss") == (29, 1)  # 천장 직전에서 멈춤
    assert gacha.apply_pull(CHAR, 12, 1, "lose") == (0, 2)
    assert gacha.apply_pull(CHAR, 12, 2, "lose") == (0, 2)
    assert gacha.apply_pull(CHAR, 12, 2, "pickup") == (0, 0)
    assert gacha.apply_pull(SPECIFIC, 12, 0, "lose") == (0, 0)  # 보장 없는 배너는 픽뚫 누적 없음
