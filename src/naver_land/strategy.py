"""Collection strategy abstractions.

두 가지 큰 접근을 염두:
 1) 법정동 코드 순회 (cortarNo 목록)
 2) 좌표 그리드 타일 순회 (lat/lon bbox subdivide)

실제 API 파라미터 확정 후 Strategy 가 fetcher 에 넘겨줄 filter/context 구성.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Iterable, List, Tuple


@dataclass
class RegionTask:
    key: str  # cortarNo 또는 gridId
    payload: dict


class BaseStrategy(ABC):
    @abstractmethod
    def generate(self) -> Iterable[RegionTask]:  # pragma: no cover - abstract
        ...


class CadastralStrategy(BaseStrategy):
    """법정동 코드 목록 기반 순회.

    codes: ['1111010100', ...]
    """

    def __init__(self, codes: List[str]):
        self.codes = codes

    def generate(self) -> Iterable[RegionTask]:
        for code in self.codes:
            yield RegionTask(key=code, payload={"cortarNo": code})


class GridStrategy(BaseStrategy):
    """좌표 경계 박스를 일정 해상도로 분할.

    대표적인 알고리즘: 재귀 분할 혹은 고정 delta step.
    여기서는 단순 step.
    """

    def __init__(self, sw_lat: float, sw_lon: float, ne_lat: float, ne_lon: float, step: float = 0.05):
        self.sw_lat = sw_lat
        self.sw_lon = sw_lon
        self.ne_lat = ne_lat
        self.ne_lon = ne_lon
        self.step = step

    def generate(self) -> Iterable[RegionTask]:
        lat = self.sw_lat
        while lat < self.ne_lat:
            lon = self.sw_lon
            next_lat = min(lat + self.step, self.ne_lat)
            while lon < self.ne_lon:
                next_lon = min(lon + self.step, self.ne_lon)
                key = f"{lat:.4f},{lon:.4f}"
                payload = {
                    "bounds": [lat, lon, next_lat, next_lon],
                }
                yield RegionTask(key=key, payload=payload)
                lon = next_lon
            lat = next_lat


__all__ = [
    "RegionTask",
    "BaseStrategy",
    "CadastralStrategy",
    "GridStrategy",
]
