"""
掼蛋牌面数据定义
两副牌共108张 + 逢人配(花牌)
"""

from enum import Enum


class Rank(Enum):
    FLOWER = (0, "花", 2)       # 逢人配/万能牌
    JOKER = (1, "王", 4)        # 大小王合并
    TWO = (2, "2", 8)
    A = (3, "A", 8)
    K = (4, "K", 8)
    Q = (5, "Q", 8)
    J = (6, "J", 8)
    TEN = (7, "10", 8)
    NINE = (8, "9", 8)
    EIGHT = (9, "8", 8)
    SEVEN = (10, "7", 8)
    SIX = (11, "6", 8)
    FIVE = (12, "5", 8)
    FOUR = (13, "4", 8)
    THREE = (14, "3", 8)

    def __init__(self, order: int, display: str, total: int):
        self._order = order
        self.display = display
        self.total = total

    @property
    def order(self) -> int:
        return self._order


# 模板 class_id → 牌面点数
CLASS_TO_RANK = {
    0: Rank.A,         # 标注: "A"
    1: Rank.TWO,       # 标注: "2"
    2: Rank.THREE,     # 标注: "3"
    3: Rank.FOUR,      # 标注: "4"
    4: Rank.FIVE,      # 标注: "5"
    5: Rank.SIX,       # 标注: "6"
    6: Rank.SEVEN,     # 标注: "7"
    7: Rank.EIGHT,     # 标注: "8"
    8: Rank.NINE,      # 标注: "9"
    9: Rank.TEN,       # 标注: "10"
    10: Rank.J,        # 标注: "J"
    11: Rank.Q,        # 标注: "Q"
    12: Rank.K,        # 标注: "K"
    13: Rank.JOKER,    # 标注: "small_joker" → 合并为"王"
    14: Rank.JOKER,    # 标注: "big_joker" → 合并为"王"
}
# 实际追踪的牌种（排除花）
TRACKED_RANKS = {r for r in Rank if r not in {Rank.FLOWER}}
INITIAL_COUNT_TRACKED = {r: r.total for r in TRACKED_RANKS}

# 显示顺序(王 A K Q J 10 9 8 7 6 5 4 3 2)
RANK_DISPLAY_ORDER = [
    Rank.JOKER, Rank.A,
    Rank.K, Rank.Q, Rank.J, Rank.TEN,
    Rank.NINE, Rank.EIGHT, Rank.SEVEN, Rank.SIX,
    Rank.FIVE, Rank.FOUR, Rank.THREE, Rank.TWO,
]
