"""记牌核心 - 手牌反推 + 三家出牌分别追踪"""

from collections import Counter
from typing import List, Dict
from card_data import Rank, INITIAL_COUNT_TRACKED


_SORT_ORDER = {
    Rank.A: 1,
    Rank.TWO: 2,
    Rank.THREE: 3,
    Rank.FOUR: 4,
    Rank.FIVE: 5,
    Rank.SIX: 6,
    Rank.SEVEN: 7,
    Rank.EIGHT: 8,
    Rank.NINE: 9,
    Rank.TEN: 10,
    Rank.J: 11,
    Rank.Q: 12,
    Rank.K: 13,
    Rank.JOKER: 14,
}


class PlayerTrack:
    """单个玩家的出牌记录"""
    def __init__(self):
        self.played: List[Rank] = []      # 出牌序列(平铺)
        self.play_groups: List[List[Rank]] = []  # 每次出牌的分组
        self.played_counts = Counter()    # 每种出了几张
        self.remain = 27                  # 剩余手牌数

    def add(self, ranks: List[Rank]):
        if not ranks:
            return
        ranks = sorted(ranks, key=lambda r: _SORT_ORDER[r])  # A→2→3...→K→王
        self.played.extend(ranks)
        self.play_groups.append(list(ranks))
        self.played_counts.update(ranks)
        self.remain = max(0, 27 - len(self.played))

    def last_cards_str(self) -> str:
        """最近出牌的HTML显示文字（红色圆点分隔每次出牌）"""
        groups = self.play_groups[-20:] if len(self.play_groups) > 20 else self.play_groups
        parts = []
        for g in groups:
            parts.append(" ".join(r.display for r in g))
        return ' <span style="color:red;font-weight:bold;">●</span> '.join(parts)

    @property
    def played_total(self) -> int:
        return len(self.played)


class GameTracker:
    def __init__(self):
        self.remaining: Dict[Rank, int] = dict(INITIAL_COUNT_TRACKED)
        self.players = {
            "上家": PlayerTrack(),
            "对家": PlayerTrack(),
            "下家": PlayerTrack(),
        }
    # ===== 新游戏 =====
    def start_game(self, my_hand_ranks: List[Rank]):
        """传入我的手牌，反推三家共有牌"""
        self.remaining = dict(INITIAL_COUNT_TRACKED)
        self.players = {k: PlayerTrack() for k in self.players}
        for r in my_hand_ranks:
            if self.remaining.get(r, 0) > 0:
                self.remaining[r] -= 1
    # ===== 某家出牌 =====
    def player_play(self, player: str, ranks: List[Rank]):
        self.players[player].add(ranks)
        for r in ranks:
            if self.remaining.get(r, 0) > 0:
                self.remaining[r] -= 1

    def total_remaining(self) -> int:
        return sum(self.remaining.values())

    def manual_adjust(self, rank: Rank, delta: int):
        """手动调整剩余牌数（delta: +1 或 -1），由UI手动点击调用"""
        new_val = self.remaining.get(rank, 0) + delta
        total = INITIAL_COUNT_TRACKED.get(rank, 0)
        self.remaining[rank] = max(0, min(total, new_val))

    def reset(self):
        self.remaining = dict(INITIAL_COUNT_TRACKED)
        self.players = {k: PlayerTrack() for k in self.players}
