"""가챠 확률 계산 (GUI 의존 없음).

모델: 매 뽑기 SSR 확률 ssr_rate, SSR 없이 hard_pity-1회가 지나면 다음 뽑기는 SSR 확정.
SSR이 나오면 pickup_rate 확률로 픽업, 픽뚫이 max_losses회 연속이면 다음 SSR은 픽업 확정.
SSR이 나오면 천장 카운트는 0으로, 픽업이 나오면 픽뚫 카운트도 0으로 돌아간다.
max_losses가 None이면 픽업 보장이 없다(상시 배너에서 특정 SSR을 노리는 경우).
"""
import json
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

import numpy as np

# 보장이 없는 배너에서 분포를 자르는 남은 확률 기준
TAIL_EPS = 1e-10
# 직접 합성 연산량(길이 곱)이 이 이상이면 FFT로 합성
FFT_WORK = 5_000_000


@dataclass(frozen=True)
class Banner:
    key: str
    label: str
    ssr_rate: float
    hard_pity: int
    pickup_rate: float
    max_losses: int | None

    @property
    def guaranteed(self) -> bool:
        """천장(최대 뽑기 수)이 있는지."""
        return self.max_losses is not None

    @property
    def loss_limit(self) -> int:
        """픽뚫 스핀박스 최대값 (보장 없는 배너는 0)."""
        return self.max_losses or 0


def load_rates(path: Path, standard_ssr_count: int = 0) -> tuple[int, dict[str, Banner]]:
    """standard_ssr_count가 주어지면 상시 특정 SSR 배너의 픽업 확률을 1/그 수로 맞춘다."""
    data = json.loads(Path(path).read_text(encoding="utf-8"))
    banners = {
        key: Banner(key=key, **{k: v for k, v in b.items() if not k.startswith("_")})
        for key, b in data["banners"].items()
    }
    if standard_ssr_count and "standard_specific" in banners:
        banners["standard_specific"] = replace(banners["standard_specific"], pickup_rate=1 / standard_ssr_count)
    return data["cost_per_pull"], banners


def pulls_available(stones: int, tickets: int, cost_per_pull: int) -> int:
    return stones // cost_per_pull + tickets


def apply_pull(banner: Banner, pity: int, losses: int, result: str) -> tuple[int, int]:
    """뽑기 결과 하나를 천장/픽뚫 상태에 반영한다. result: 'miss' | 'pickup' | 'lose'."""
    if result == "miss":
        return min(pity + 1, banner.hard_pity - 1), losses
    if result == "pickup":
        return 0, 0
    if result == "lose":
        return 0, min(losses + 1, banner.loss_limit)
    raise ValueError(f"알 수 없는 결과: {result}")


def single_dist(banner: Banner, pity: int = 0, losses: int = 0) -> list[float]:
    """픽업 1장을 얻는 뽑기 수의 분포. dist[n] = 정확히 n번째 뽑기에서 획득할 확률."""
    return list(_single_dist(banner, pity, losses))


@lru_cache(maxsize=256)
def _single_dist(banner: Banner, pity: int, losses: int) -> tuple[float, ...]:
    if not 0 <= pity < banner.hard_pity:
        raise ValueError(f"천장 카운트는 0~{banner.hard_pity - 1} 사이여야 합니다.")
    if not 0 <= losses <= banner.loss_limit:
        raise ValueError(f"픽뚫 횟수는 0~{banner.loss_limit} 사이여야 합니다.")

    # state[(pity, losses)] = 아직 픽업을 못 얻은 채 그 상태에 있을 확률
    state = {(pity, losses): 1.0}
    dist = [0.0]
    while state:
        nxt: dict[tuple[int, int], float] = {}
        hit = 0.0
        for (c, l), p in state.items():
            p_ssr = 1.0 if c + 1 >= banner.hard_pity else banner.ssr_rate
            guaranteed_pick = banner.guaranteed and l >= banner.max_losses
            p_pick = 1.0 if guaranteed_pick else banner.pickup_rate
            hit += p * p_ssr * p_pick
            lose = p * p_ssr * (1 - p_pick)
            if lose > 0:
                key = (0, l + 1) if banner.guaranteed else (0, 0)
                nxt[key] = nxt.get(key, 0.0) + lose
            miss = p * (1 - p_ssr)
            if miss > 0:
                nxt[(c + 1, l)] = nxt.get((c + 1, l), 0.0) + miss
        dist.append(hit)
        state = nxt
        if not banner.guaranteed and sum(state.values()) < TAIL_EPS:
            break
    return tuple(dist)


def convolve(a, b) -> np.ndarray:
    a, b = np.asarray(a, float), np.asarray(b, float)
    n = len(a) + len(b) - 1
    if len(a) * len(b) < FFT_WORK:
        return np.convolve(a, b)
    size = 1 << (n - 1).bit_length()
    out = np.fft.irfft(np.fft.rfft(a, size) * np.fft.rfft(b, size), size)[:n]
    return np.clip(out, 0.0, None)


def multi_dist(banner: Banner, copies: int, pity: int = 0, losses: int = 0) -> np.ndarray:
    """픽업 copies장을 모으는 뽑기 수의 분포. 2장째부터는 천장/픽뚫이 초기화된 상태에서 시작."""
    if copies < 1:
        raise ValueError("목표 장수는 1 이상이어야 합니다.")
    first = np.asarray(single_dist(banner, pity, losses))
    if copies == 1:
        return first
    fresh = np.asarray(single_dist(banner))
    n = len(first) + (copies - 1) * (len(fresh) - 1)
    if n * len(fresh) < FFT_WORK:
        dist = first
        for _ in range(copies - 1):
            dist = np.convolve(dist, fresh)
        return dist
    # 긴 분포(보장 없는 배너 × 여러 장)는 FFT 한 번으로 거듭제곱
    size = 1 << (n - 1).bit_length()
    spec = np.fft.rfft(first, size) * np.fft.rfft(fresh, size) ** (copies - 1)
    return np.clip(np.fft.irfft(spec, size)[:n], 0.0, None)


def expected(dist) -> float:
    d = np.asarray(dist, float)
    return float(np.dot(np.arange(len(d)), d))


def cdf(dist) -> np.ndarray:
    return np.minimum(np.cumsum(dist), 1.0)


def prob_within(dist, pulls: int) -> float:
    if pulls <= 0:
        return 0.0
    return float(min(np.sum(np.asarray(dist)[: pulls + 1]), 1.0))


def worst_case(dist) -> int:
    """분포에서 확률이 있는 마지막 뽑기 수 (천장 있는 배너에서만 의미 있음)."""
    return int(np.nonzero(np.asarray(dist) > 0)[0][-1])


def pulls_for_prob(dist, target: float) -> int:
    """target 확률 이상으로 획득하려면 필요한 최소 뽑기 수."""
    c = cdf(dist)
    idx = int(np.searchsorted(c, target - 1e-12))
    return min(idx, len(c) - 1)
