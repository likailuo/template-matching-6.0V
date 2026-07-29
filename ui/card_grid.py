"""牌面网格 - 白色面板 13牌顶行 + 玩家出牌行 + 右侧按钮 (69%缩放)"""

from collections import deque
from functools import partial

from PyQt5.QtWidgets import (
    QWidget, QHBoxLayout, QVBoxLayout, QLabel,
    QPushButton, QFrame,
)
from PyQt5.QtCore import Qt, QRect, QPropertyAnimation, pyqtSignal
from PyQt5.QtGui import QFont

from card_data import RANK_DISPLAY_ORDER, INITIAL_COUNT_TRACKED


class _ClickLabel(QLabel):
    """可点击的 QLabel"""
    clicked = pyqtSignal()
    right_clicked = pyqtSignal()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()
        elif e.button() == Qt.RightButton:
            self.right_clicked.emit()


class PlayerRow(QWidget):
    """玩家出牌行: 上家/对家/下家"""

    def __init__(self, label: str):
        super().__init__()
        self.setFixedHeight(36)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(5)

        self.tag = QLabel(label)
        self.tag.setFixedSize(49, 30)
        self.tag.setAlignment(Qt.AlignCenter)
        self.tag.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        self.tag.setStyleSheet("""
            background: #c7e9d0; color: #333; border-radius: 6px;
        """)
        layout.addWidget(self.tag)

        self.num_box = QLabel("0")
        self.num_box.setFixedSize(39, 30)
        self.num_box.setAlignment(Qt.AlignCenter)
        self.num_box.setFont(QFont("Microsoft YaHei", 14, QFont.Bold))
        self.num_box.setStyleSheet("""
            background: #368ff0; color: #fff; border-radius: 6px;
        """)
        layout.addWidget(self.num_box)

        self.cards_text = QLabel("")
        self.cards_text.setTextFormat(Qt.RichText)
        self.cards_text.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        self.cards_text.setStyleSheet("color: #368ff0;")
        layout.addWidget(self.cards_text, 1)

        remain_tag = QLabel("剩")
        remain_tag.setFixedSize(25, 30)
        remain_tag.setAlignment(Qt.AlignCenter)
        remain_tag.setFont(QFont("Microsoft YaHei", 12, QFont.Bold))
        remain_tag.setStyleSheet("""
            background: #c7e9d0; color: #333; border-radius: 6px;
        """)
        layout.addWidget(remain_tag)

        self.remain_box = QLabel("27")
        self.remain_box.setFixedSize(39, 30)
        self.remain_box.setAlignment(Qt.AlignCenter)
        self.remain_box.setFont(QFont("Microsoft YaHei", 14, QFont.Bold))
        self.remain_box.setStyleSheet("""
            background: #368ff0; color: #fff; border-radius: 6px;
        """)
        layout.addWidget(self.remain_box)

    def set_data(self, count: int, cards: str, remain: int):
        self.num_box.setText(str(count))
        # 截断过长的出牌记录（保留最近轮次）
        if len(cards) > 500:
            parts = cards.split(' <span')
            if len(parts) > 1:
                keep = max(4, len(parts) // 2)
                cards = ' …<span' + '<span'.join(parts[-keep:])
            else:
                cards = cards[-200:] + '…'
        self.cards_text.setText(cards)
        self.remain_box.setText(str(remain))




class CardGrid(QWidget):
    """主面板"""

    calibrate_clicked = pyqtSignal()

    def __init__(self, tracker):
        super().__init__()
        self.tracker = tracker
        self._count_labels = {}
        self.players = {}
        self._build()

    def _build(self):
        outer = QHBoxLayout(self)
        outer.setContentsMargins(10, 7, 10, 7)
        outer.setSpacing(0)

        # ===== 最左: 对局信息 (200px) =====
        info_panel = QFrame()
        info_panel.setFixedWidth(200)
        info_panel.setStyleSheet("""
            QFrame {
                background: #f8f9fa;
                border: 1px solid #e8e8e8;
                border-radius: 6px;
            }
        """)
        info_layout = QVBoxLayout(info_panel)
        info_layout.setContentsMargins(8, 6, 8, 6)
        info_layout.setSpacing(4)

        info_title = QLabel("对局信息")
        info_title.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        info_title.setStyleSheet("color: #333; border: none; background: transparent;")
        info_layout.addWidget(info_title)

        self._status_normal_style = "color: #666; border: none; background: transparent; padding: 2px 6px;"
        self._status_history = deque(maxlen=12)
        self._flash_active = False
        self.status_label = QLabel("点击「新牌局」\n开始新游戏识别手牌")
        self.status_label.setFont(QFont("Microsoft YaHei", 8))
        self.status_label.setStyleSheet(self._status_normal_style)
        self.status_label.setWordWrap(True)
        info_layout.addWidget(self.status_label)
        info_layout.addStretch()

        outer.addWidget(info_panel)
        outer.addSpacing(6)

        # ===== 中间: 牌数面板 + 出牌记录 =====
        center = QWidget()
        center_layout = QVBoxLayout(center)
        center_layout.setContentsMargins(0, 0, 0, 0)
        center_layout.setSpacing(4)

        panel = QFrame()
        panel.setStyleSheet("""
            QFrame {
                background: #fdfdfd;
                border: 1px solid #e8e8e8;
                border-radius: 6px;
            }
        """)
        panel_layout = QVBoxLayout(panel)
        panel_layout.setContentsMargins(0, 1, 0, 1)
        panel_layout.setSpacing(0)

        # 牌名行
        rank_row = QHBoxLayout()
        rank_row.setSpacing(0)
        for rank in RANK_DISPLAY_ORDER:
            lbl = QLabel(rank.display)
            lbl.setAlignment(Qt.AlignCenter)
            lbl.setFont(QFont("Microsoft YaHei", 13, QFont.Bold))
            lbl.setStyleSheet("color: #111; background: transparent; border: none;")
            lbl.setFixedHeight(30)
            rank_row.addWidget(lbl)
        panel_layout.addLayout(rank_row)

        sep_line = QFrame()
        sep_line.setFrameShape(QFrame.HLine)
        sep_line.setStyleSheet("background: #e0e0e0; border: none;")
        sep_line.setFixedHeight(1)
        panel_layout.addWidget(sep_line)

        count_row = QHBoxLayout()
        count_row.setSpacing(0)
        for rank in RANK_DISPLAY_ORDER:
            cnt = _ClickLabel(str(INITIAL_COUNT_TRACKED.get(rank, 0)))
            cnt.setAlignment(Qt.AlignCenter)
            cnt.setFont(QFont("Microsoft YaHei", 14, QFont.Bold))
            cnt.setCursor(Qt.PointingHandCursor)
            cnt.setFixedHeight(28)
            cnt.clicked.connect(partial(self._click, rank))
            cnt.right_clicked.connect(partial(self._rclick, rank))
            count_row.addWidget(cnt)
            self._count_labels[rank] = cnt
        panel_layout.addLayout(count_row)

        center_layout.addWidget(panel)

        # 出牌记录
        self.player_rows = []
        names = ["上家", "对家", "下家"]
        for i, name in enumerate(names):
            if i > 0:
                sep_rec = QFrame()
                sep_rec.setStyleSheet("background: #e0e0e0; border: none;")
                sep_rec.setFixedHeight(1)
                center_layout.addWidget(sep_rec)
            row = PlayerRow(name)
            center_layout.addWidget(row)
            self.players[name] = row
            self.player_rows.append(row)

        outer.addWidget(center, 1)
        outer.addSpacing(6)

        # ===== 右侧按钮区 =====
        right = QFrame()
        right.setFixedWidth(130)
        right.setStyleSheet("""
            QFrame {
                background: #fdfdfd;
                border: 1px solid #e2e2e2;
                border-radius: 6px;
            }
        """)
        right_layout = QVBoxLayout(right)
        right_layout.setContentsMargins(7, 4, 7, 4)
        right_layout.setSpacing(5)

        btn_style = """
            QPushButton {
                background: #fafafa; border: 1px solid #e6e6e6;
                border-radius: 4px; font-family: "Microsoft YaHei"; font-weight: bold;
                font-size: 14px; padding: 2px; color: #333;
            }
            QPushButton:hover { background: #e8e8e8; }
            QPushButton:checked { background: #2db963; color: #fff; border: none; }
        """
        self._btn_style = btn_style

        self.reset_btn = QPushButton("新牌局")
        self.reset_btn.setFixedSize(56, 28)
        self.reset_btn.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        self.reset_btn.setStyleSheet(btn_style)

        self.min_btn = QPushButton("\u2501")
        self.min_btn.setFixedSize(28, 28)
        self.min_btn.setToolTip("最小化到任务栏")
        self.min_btn.clicked.connect(self._minimize)
        self.min_btn.setStyleSheet(btn_style + """
            QPushButton { font-size: 12px; color: #777; background: transparent; border: none; }
            QPushButton:hover { background: #e8e8e8; color: #333; }
        """)

        self.close_btn = QPushButton("\u00d7")
        self.close_btn.setFixedSize(28, 28)
        self.close_btn.setStyleSheet(btn_style + """
            QPushButton { font-size: 16px; color: #777; background: transparent; border: none; }
            QPushButton:hover { background: #e74c3c; color: #fff; border-radius: 4px; }
        """)

        top_row_btns = QHBoxLayout()
        top_row_btns.setSpacing(3)
        top_row_btns.addWidget(self.reset_btn)
        top_row_btns.addWidget(self.min_btn)
        top_row_btns.addWidget(self.close_btn)
        right_layout.addLayout(top_row_btns)

        self.calib_btn = QPushButton("校准区域")
        self.calib_btn.setFixedHeight(28)
        self.calib_btn.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        self.calib_btn.clicked.connect(self.calibrate_clicked.emit)
        self.calib_btn.setStyleSheet(btn_style + """
            QPushButton { background: #2db963; color: #fff; border: none; }
        """)
        right_layout.addWidget(self.calib_btn)

        right_layout.addStretch()

        self.sort_btn = QPushButton("隐藏出牌记录")
        self.sort_btn.setFixedHeight(28)
        self.sort_btn.setFont(QFont("Microsoft YaHei", 10, QFont.Bold))
        self.sort_btn.setCheckable(True)
        self.sort_btn.setChecked(True)
        self.sort_btn.clicked.connect(self._toggle_players)
        self.sort_btn.setStyleSheet(btn_style + """
            QPushButton:checked { background: #2db963; color: #fff; border: none; }
        """)
        right_layout.addWidget(self.sort_btn)

        outer.addWidget(right)

    def refresh(self):
        for rank, lbl in self._count_labels.items():
            remaining = self.tracker.remaining[rank]
            lbl.setText(str(remaining))
            if remaining == 0:
                color = "#b89a7a"
            elif remaining <= 3:
                color = "#22aa44"
            else:
                color = "#dd2222"
            lbl.setStyleSheet(f"color: {color}; background: transparent; border: none;")
        for name, row in self.players.items():
            pt = self.tracker.players.get(name)
            if pt:
                row.set_data(pt.played_total, pt.last_cards_str(), pt.remain)

        if self._flash_active:
            self._update_status_display()

    def set_status(self, text: str):
        self._status_history.append(text)
        self._update_status_display()

    def flash_success(self, msg: str):
        """常驻显示成功提示（绿色醒目），实时更新"""
        self._status_history.append(msg)
        self._flash_active = True
        self._update_status_display()

    def _update_status_display(self):
        lines = list(self._status_history)[-6:]
        self.status_label.setText('\n'.join(lines))
        if self._flash_active:
            self.status_label.setStyleSheet(
                "color: #fff; background: #2db963; border-radius: 4px; padding: 2px 6px;"
            )
        else:
            self.status_label.setStyleSheet(self._status_normal_style)

    def _click(self, rank):
        self.tracker.manual_adjust(rank, -1)
        self.refresh()

    def _rclick(self, rank):
        self.tracker.manual_adjust(rank, +1)
        self.refresh()

    def set_game_active(self, active: bool):
        """对局进行中 → 新牌局按钮变绿"""
        if active:
            self.reset_btn.setStyleSheet(self._btn_style + """
                QPushButton { background: #2db963; color: #fff; border: none; }
            """)
        else:
            self.reset_btn.setStyleSheet(self._btn_style)

    def _toggle_players(self):
        show = self.sort_btn.isChecked()
        for row in self.player_rows:
            row.setVisible(show)
        self.sort_btn.setText("隐藏出牌记录" if show else "展开出牌记录")
        win = self.window()
        if win:
            if show:
                self.layout().activate()
                target_h = self.sizeHint().height()
            else:
                calib_bottom = self.calib_btn.mapTo(self, self.calib_btn.rect().bottomLeft()).y()
                target_h = calib_bottom + 12
            self._anim = QPropertyAnimation(win, b"geometry")
            self._anim.setDuration(200)
            self._anim.setStartValue(win.geometry())
            self._anim.setEndValue(QRect(win.x(), win.y(), win.width(), target_h))
            self._anim.start()

    def _minimize(self):
        w = self.window()
        if w:
            w.showMinimized()
