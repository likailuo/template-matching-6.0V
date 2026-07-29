"""主窗口 - 多区域识别 + 新游戏流程"""

import os, sys
import json
import ctypes
from ctypes import wintypes
from datetime import datetime
import cv2
import numpy as np

from PyQt5.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QPushButton,
    QApplication, QMessageBox,
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QPainterPath, QRegion

from game_tracker import GameTracker
from screen_capture import ScreenCapture
from card_recognizer import recognize, recognize_play
from ui.card_grid import CardGrid

# 调试日志
_DEBUG_LOG = os.path.join(os.path.dirname(os.path.dirname(__file__)) if not getattr(sys, 'frozen', False) else os.path.dirname(sys.executable), "tick_debug.log")
def _dlog(msg: str):
    ts = datetime.now().strftime("%H:%M:%S.%f")[:-3]
    try:
        with open(_DEBUG_LOG, "a", encoding="utf-8") as f:
            f.write(f"[{ts}] {msg}\n")
    except Exception:
        pass

# 初始化时清空调试日志
try:
    with open(_DEBUG_LOG, "w", encoding="utf-8") as f:
        pass
except Exception:
    pass

# 打包兼容：config 读写到 exe 所在目录
if getattr(sys, 'frozen', False):
    CONFIG_PATH = os.path.join(os.path.dirname(sys.executable), "config.json")
else:
    CONFIG_PATH = os.path.join(os.path.dirname(os.path.dirname(__file__)), "config.json")

# 玩家名 → 截取区域名 映射
PLAYER_REGIONS = {
    "左": "left_player",
    "上": "top_player",
    "右": "right_player",
}
# ── 五区域标注色 ────────────────────────
_REGION_COLORS = {
    "shangjia":     (255, 80, 80),
    "duijia":       (50, 165, 255),
    "xiajia":       (80, 255, 80),
    "paizhuo_mid":  (180, 180, 180),
    "shoupaiqu":    (60, 200, 255),
}
_REGION_LABELS = {
    "shangjia":     "上家",
    "duijia":       "对家",
    "xiajia":       "下家",
    "paizhuo_mid":  "牌桌中央",
    "shoupaiqu":    "手牌区",
}
PLAYER_NAMES = {"左": "上家", "上": "对家", "右": "下家"}


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.tracker = GameTracker()
        self.capture = ScreenCapture()

        self.monitoring = False
        self.timer = QTimer()
        self.timer.timeout.connect(self._tick)
        self._stable_fp = {}       # {dir_name: tuple} 当前稳定的 class_id 指纹
        self._stable_count = {}    # {dir_name: int} 连续相同帧数
        self._round_done = {}      # {dir_name: bool} 本轮已记录
        self._empty_ticks = {}     # {dir_name: int} 连续空帧数
        self._drag_pos = None

        self._init_ui()
        self._load_config()

    def _reset_play_state(self):
        """重置出牌检测状态"""
        self._stable_fp = {}
        self._stable_count = {}
        self._round_done = {}
        self._empty_ticks = {}

    def _init_ui(self):
        self.setWindowTitle("掼蛋记牌器")
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint | Qt.FramelessWindowHint)
        self.setAttribute(Qt.WA_TranslucentBackground, True)

        central = QWidget()
        central.setObjectName("centralWidget")
        central.setStyleSheet("#centralWidget{background:#fff;border-radius:20px;border:1px solid #e0e0e0;}")
        self.setCentralWidget(central)

        layout = QVBoxLayout(central)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.card_grid = CardGrid(self.tracker)
        layout.addWidget(self.card_grid)

        self.card_grid.close_btn.clicked.connect(self._close)
        self.card_grid.reset_btn.clicked.connect(self._start_new_game)
        self.card_grid.calib_btn.clicked.connect(self._calibrate)

        self._reset_play_state()
        self.resize(1045, 221)

    def resizeEvent(self, event):
        """无边框窗口圆角裁剪"""
        path = QPainterPath()
        path.addRoundedRect(0, 0, self.width(), self.height(), 20, 20)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))
        super().resizeEvent(event)

    # ===== 开始新游戏 =====
    def _start_new_game(self):
        if not self.capture.has_region("my_hand"):
            QMessageBox.information(self, "提示", "请先设置4个区域\n运行: python select_region.py")
            return

        frame = self.capture.capture("my_hand")
        if frame is None:
            QMessageBox.information(self, "提示", "无法截取手牌区域")
            return

        my_cards = recognize(frame)
        if not my_cards:
            reply = QMessageBox.question(
                self, "手牌识别为空",
                "未识别到手牌，重试？\n(也可以直接开始，手动点击记牌)",
                QMessageBox.Yes | QMessageBox.No
            )
            if reply == QMessageBox.Yes:
                return self._start_new_game()
            my_cards = []

        self.tracker.start_game(my_cards)
        self._reset_play_state()
        self.card_grid.refresh()
        n = len(my_cards)
        remain = self.tracker.total_remaining()
        if n == 27:
            self.card_grid.flash_success(f"✅ 识别成功！手牌 {n} 张，剩余 {remain} 张，开始记牌吧！")
            self.card_grid.set_game_active(True)
        else:
            self.card_grid.set_status(f"新游戏! 手牌{n}张, 剩余{remain}张")
        self._start_monitoring()

    # ===== 监控 =====
    def _start_monitoring(self):
        need = ["left_player", "top_player", "right_player"]
        miss = [n for n in need if not self.capture.has_region(n)]
        if miss:
            QMessageBox.information(self, "提示", f"缺少区域: {miss}\n运行: python select_region.py")
            return

        self.monitoring = True
        self.timer.start(500)
        self._reset_play_state()
        _dlog(f"[监控] 定时器已启动 timer.isActive={self.timer.isActive()}")

    def _stop_monitoring(self):
        self.monitoring = False
        self.timer.stop()
        self._reset_play_state()

    def _tick(self):
        _dlog(f"[tick] 进入 _tick")
        for dir_name, region_name in PLAYER_REGIONS.items():
            frame = self.capture.capture(region_name)
            if frame is None:
                continue
            cur_ranks, cur_fp = recognize_play(frame, region_name)

            if not cur_ranks:
                self._empty_ticks[dir_name] = self._empty_ticks.get(dir_name, 0) + 1
                if self._empty_ticks.get(dir_name, 0) >= 4 and self._round_done.get(dir_name):
                    self._round_done[dir_name] = False  # 牌消失够久，允许下一轮
                    _dlog(f"[{dir_name}] 4空帧 → _round_done=False")
                continue

            self._empty_ticks[dir_name] = 0

            # 稳定性计数（用 fingerprint 比较，区分 小王cid=13 和 大王cid=14）
            prev_fp = self._stable_fp.get(dir_name)
            if prev_fp == cur_fp:
                self._stable_count[dir_name] = self._stable_count.get(dir_name, 0) + 1
                cnt = self._stable_count[dir_name]
                if cnt >= 3 and not self._round_done.get(dir_name, False):
                    cards = sorted(cur_ranks, key=lambda r: r.display)
                    player = PLAYER_NAMES[dir_name]
                    self.tracker.player_play(player, cards)
                    self.card_grid.set_status(f"{player} 出牌: {' '.join(r.display for r in cards)}")
                    self._round_done[dir_name] = True
                    self._stable_count[dir_name] = 0
                    _dlog(f"[{dir_name}] ★ 记录出牌! fp={cur_fp} cards={' '.join(r.display for r in cards)}")
                elif cnt >= 3 and self._round_done.get(dir_name, False):
                    _dlog(f"[{dir_name}] 稳定但_round_done已True fp={cur_fp}")
                else:
                    _dlog(f"[{dir_name}] 稳定计数={cnt}/3 fp={cur_fp}")
            else:
                self._stable_fp[dir_name] = cur_fp
                self._stable_count[dir_name] = 1
                was_done = self._round_done.get(dir_name, False)
                self._round_done[dir_name] = False  # 指纹变了=新出牌，允许记录
                _dlog(f"[{dir_name}] 指纹变化: {prev_fp}→{cur_fp} _round_done:{was_done}→False cnt=1")

        self.card_grid.refresh()

    # ===== 校准区域 (自动) =====
    def _calibrate(self):
        was_monitoring = self.monitoring
        self._stop_monitoring()

        # 1. 找游戏窗口
        game_win = self._find_game_window()
        if not game_win:
            QMessageBox.warning(self, "未找到",
                "未找到掼蛋游戏窗口，请打开游戏后重试。")
            if was_monitoring:
                self._start_monitoring()
            return

        cl, ct, cw, ch = game_win
        print(f"[校准] 客户区: ({cl},{ct}) {cw}x{ch}")

        # 2. 截图客户区
        import mss
        with mss.mss() as sct:
            monitor = {"left": cl, "top": ct, "width": cw, "height": ch}
            img = np.array(sct.grab(monitor))
            img = cv2.cvtColor(img, cv2.COLOR_BGRA2BGR)

        # 3. 加载上次保存的框位置（比例），优先 calib_boxes → 兼容旧 calib_splits → 默认
        DEFAULT_BOXES = {
            'shangjia':  [0.0, 0.0, 0.347, 0.425],
            'duijia':    [0.347, 0.0, 0.653, 0.305],
            'xiajia':    [0.653, 0.0, 1.0, 0.425],
            'shoupaiqu': [0.0, 0.425, 1.0, 1.0],
        }
        init_boxes = {k: list(v) for k, v in DEFAULT_BOXES.items()}
        try:
            if os.path.exists(CONFIG_PATH):
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                saved_boxes = cfg.get("calib_boxes")
                if saved_boxes and all(k in saved_boxes for k in DEFAULT_BOXES):
                    init_boxes = {k: list(v) for k, v in saved_boxes.items()}
                    print(f"[校准] 已加载上次框位置")
                else:
                    saved = cfg.get("calib_splits")
                    if saved and all(k in saved for k in ('x1', 'x2', 'y1', 'y2')):
                        x1, x2, y1, y2 = saved['x1'], saved['x2'], saved['y1'], saved['y2']
                        init_boxes = {
                            'shangjia':  [0.0, 0.0, x1, y2],
                            'duijia':    [x1, 0.0, x2, y1],
                            'xiajia':    [x2, 0.0, 1.0, y2],
                            'shoupaiqu': [0.0, y2, 1.0, 1.0],
                        }
                        print(f"[校准] 从旧 calib_splits 迁移: x1={x1:.3f} y1={y1:.3f}")
                    else:
                        print("[校准] 无保存配置，使用默认")
        except Exception as e:
            print(f"[校准] 加载配置失败: {e}")

        # 4. 交互式预览
        final_boxes = self._show_calib_preview(img, init_boxes)
        if final_boxes is None:
            if was_monitoring:
                self._start_monitoring()
            return

        # 5. 框比例 → 像素 → 屏幕坐标（直接映射，无有损压缩）
        bx = {}
        for name in DEFAULT_BOXES:
            b = final_boxes[name]
            bx[name] = [int(round(cw * b[0])), int(round(ch * b[1])),
                        int(round(cw * b[2])), int(round(ch * b[3]))]
        regions_screen = {
            "left_player":  [cl + bx['shangjia'][0],  ct + bx['shangjia'][1],
                             bx['shangjia'][2] - bx['shangjia'][0],
                             bx['shangjia'][3] - bx['shangjia'][1]],
            "top_player":   [cl + bx['duijia'][0],    ct + bx['duijia'][1],
                             bx['duijia'][2] - bx['duijia'][0],
                             bx['duijia'][3] - bx['duijia'][1]],
            "right_player": [cl + bx['xiajia'][0],    ct + bx['xiajia'][1],
                             bx['xiajia'][2] - bx['xiajia'][0],
                             bx['xiajia'][3] - bx['xiajia'][1]],
            "my_hand":      [cl + bx['shoupaiqu'][0], ct + bx['shoupaiqu'][1],
                             bx['shoupaiqu'][2] - bx['shoupaiqu'][0],
                             bx['shoupaiqu'][3] - bx['shoupaiqu'][1]],
        }

        # 6. 保存 calib_boxes + 兼容旧 calib_splits
        try:
            cfg = {}
            if os.path.exists(CONFIG_PATH):
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
            cfg["capture_regions"] = regions_screen
            cfg["calib_boxes"] = {k: v for k, v in final_boxes.items()}
            cfg["calib_splits"] = {
                'x1': (final_boxes['shangjia'][2] + final_boxes['duijia'][0]) / 2,
                'x2': (final_boxes['duijia'][2] + final_boxes['xiajia'][0]) / 2,
                'y1': final_boxes['duijia'][3],
                'y2': (final_boxes['shangjia'][3] + final_boxes['xiajia'][3] + final_boxes['shoupaiqu'][1]) / 3,
            }
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            print(f"[校准] 已保存 calib_boxes 和 {len(regions_screen)} 个区域")
            QMessageBox.information(self, "完成",
                f"自动校准完成！\n已保存 {len(regions_screen)} 个区域")
        except Exception as e:
            QMessageBox.warning(self, "保存失败", str(e))

        self._load_config()
        if was_monitoring:
            self._start_monitoring()

    @staticmethod
    def _find_game_window():
        """枚举可见窗口，匹配关键词，返回 (client_left, client_top, client_w, client_h) 或 None"""
        user32 = ctypes.windll.user32
        WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
        result = []

        def callback(hwnd, _lp):
            if not user32.IsWindowVisible(hwnd):
                return True
            buf = ctypes.create_unicode_buffer(256)
            user32.GetWindowTextW(hwnd, buf, 255)
            title = buf.value
            if title and any(kw in title for kw in ("掼蛋", "边锋")) \
                    and "记牌器" not in title \
                    and "find_game_window" not in title:
                rect = wintypes.RECT()
                user32.GetWindowRect(hwnd, ctypes.byref(rect))
                w, h = rect.right - rect.left, rect.bottom - rect.top
                if w > 100 and h > 100:
                    cr = wintypes.RECT()
                    user32.GetClientRect(hwnd, ctypes.byref(cr))
                    pt = wintypes.POINT(0, 0)
                    user32.ClientToScreen(hwnd, ctypes.byref(pt))
                    result.append((pt.x, pt.y, cr.right, cr.bottom))
            return True

        user32.EnumWindows(WNDENUMPROC(callback), 0)
        return result[0] if result else None


    def _show_calib_preview(self, img, init_boxes):
        """交互式校准预览：四个可拖动变大小的矩形框。返回 {name: [x1%,y1%,x2%,y2%]} 或 None"""
        H, W = img.shape[:2]
        DEFAULT_BOXES = {
            'shangjia':  [0.0, 0.0, 0.347, 0.425],
            'duijia':    [0.347, 0.0, 0.653, 0.305],
            'xiajia':    [0.653, 0.0, 1.0, 0.425],
            'shoupaiqu': [0.0, 0.425, 1.0, 1.0],
        }
        title = "Calibration"
        RED = (0, 0, 255)

        def props_to_pixels(props):
            """比例 → 像素"""
            return {k: [int(round(W * v[0])), int(round(H * v[1])),
                        int(round(W * v[2])), int(round(H * v[3]))]
                    for k, v in props.items()}

        def boxes_to_props(px):
            """像素 → 比例"""
            return {k: [v[0] / W, v[1] / H, v[2] / W, v[3] / H] for k, v in px.items()}

        boxes = props_to_pixels(init_boxes)
        drag_state = {'box': None, 'edge': None}
        MARGIN = 12

        def get_edge(mx, my, box):
            bx1, by1, bx2, by2 = box
            nl = abs(mx - bx1) < MARGIN and by1 - MARGIN < my < by2 + MARGIN
            nr = abs(mx - bx2) < MARGIN and by1 - MARGIN < my < by2 + MARGIN
            nt = abs(my - by1) < MARGIN and bx1 - MARGIN < mx < bx2 + MARGIN
            nb = abs(my - by2) < MARGIN and bx1 - MARGIN < mx < bx2 + MARGIN
            if nl and nt: return 'tl'
            if nr and nt: return 'tr'
            if nl and nb: return 'bl'
            if nr and nb: return 'br'
            if nl: return 'l'
            if nr: return 'r'
            if nt: return 't'
            if nb: return 'b'
            return None

        def inside(mx, my, box):
            bx1, by1, bx2, by2 = box
            return bx1 < mx < bx2 and by1 < my < by2

        def redraw():
            disp = img.copy()
            overlay = disp.copy()
            for name, (rx1, ry1, rx2, ry2) in boxes.items():
                rx1, ry1 = max(0, rx1), max(0, ry1)
                rx2, ry2 = min(W, rx2), min(H, ry2)
                c = _REGION_COLORS[name]
                cv2.rectangle(overlay, (rx1, ry1), (rx2, ry2), c, -1)
            cv2.addWeighted(overlay, 0.18, disp, 0.82, 0, disp)
            for name, (rx1, ry1, rx2, ry2) in boxes.items():
                rx1, ry1 = max(0, rx1), max(0, ry1)
                rx2, ry2 = min(W, rx2), min(H, ry2)
                c = _REGION_COLORS[name]
                thick = 3 if drag_state['box'] == name else 2
                cv2.rectangle(disp, (rx1, ry1), (rx2, ry2), c, thick)
                label = _REGION_LABELS.get(name, name)
                cv2.putText(disp, label, (rx1 + 6, ry1 + 22),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.55, c, 2)
                cv2.putText(disp, f"{rx2 - rx1}x{ry2 - ry1}", (rx1 + 6, ry2 - 6),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.4, c, 1)
            hint = "ENTER=保存  ESC=取消  R=恢复默认  拖拽框体移动 | 拖拽边缘缩放"
            (tw, th), _ = cv2.getTextSize(hint, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2)
            cv2.rectangle(disp, (4, H - th - 10), (tw + 12, H - 2), (0, 0, 0), -1)
            cv2.putText(disp, hint, (8, H - 8),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.55, RED, 2)
            bp = boxes_to_props(boxes)
            line1 = f"上家:[{bp['shangjia'][0]:.3f},{bp['shangjia'][3]:.3f}]  对家:[{bp['duijia'][0]:.3f},{bp['duijia'][2]:.3f},{bp['duijia'][3]:.3f}]"
            line2 = f"下家:[{bp['xiajia'][0]:.3f},{bp['xiajia'][3]:.3f}]  手牌:[y={bp['shoupaiqu'][1]:.3f}]"
            cv2.putText(disp, line1, (8, H - 50), cv2.FONT_HERSHEY_SIMPLEX, 0.38, RED, 1)
            cv2.putText(disp, line2, (8, H - 34), cv2.FONT_HERSHEY_SIMPLEX, 0.38, RED, 1)
            cv2.imshow(title, disp)
            cv2.resizeWindow(title, W, H)

        def mouse(event, mx, my, flags, param):
            nonlocal boxes
            rx, ry = mx, my
            if event == cv2.EVENT_LBUTTONDOWN:
                if drag_state['box']:
                    edge = get_edge(rx, ry, boxes[drag_state['box']])
                    if edge:
                        drag_state['edge'] = edge
                        redraw()
                        return
                for name in ['shoupaiqu', 'xiajia', 'duijia', 'shangjia']:
                    bx = boxes[name]
                    edge = get_edge(rx, ry, bx)
                    if edge:
                        drag_state['box'] = name
                        drag_state['edge'] = edge
                        redraw()
                        return
                for name in ['shoupaiqu', 'xiajia', 'duijia', 'shangjia']:
                    if inside(rx, ry, boxes[name]):
                        bx = boxes[name]
                        drag_state['box'] = name
                        drag_state['edge'] = None
                        drag_state['offset_x'] = rx - bx[0]
                        drag_state['offset_y'] = ry - bx[1]
                        redraw()
                        return
                drag_state['box'] = None
                drag_state['edge'] = None
                redraw()
            elif event == cv2.EVENT_MOUSEMOVE:
                if not drag_state['box']:
                    return
                bx = boxes[drag_state['box']]
                edge = drag_state['edge']
                if edge is None:
                    bw = bx[2] - bx[0]
                    bh = bx[3] - bx[1]
                    nx1 = max(0, min(rx - drag_state.get('offset_x', 0), W - bw))
                    ny1 = max(0, min(ry - drag_state.get('offset_y', 0), H - bh))
                    boxes[drag_state['box']] = [nx1, ny1, nx1 + bw, ny1 + bh]
                else:
                    if 'l' in edge:
                        bx[0] = max(0, min(rx, bx[2] - 20))
                    if 'r' in edge:
                        bx[2] = max(bx[0] + 20, min(rx, W))
                    if 't' in edge:
                        bx[1] = max(0, min(ry, bx[3] - 20))
                    if 'b' in edge:
                        bx[3] = max(bx[1] + 20, min(ry, H))
                redraw()
            elif event == cv2.EVENT_LBUTTONUP:
                drag_state['box'] = None
                drag_state['edge'] = None
                redraw()

        cv2.namedWindow(title, cv2.WINDOW_NORMAL)
        cv2.resizeWindow(title, W, H)
        cv2.setMouseCallback(title, mouse)
        redraw()

        while True:
            k = cv2.waitKey(50) & 0xFF
            try:
                if cv2.getWindowProperty(title, cv2.WND_PROP_VISIBLE) < 1:
                    return None
            except Exception:
                return None
            if k == 13:
                cv2.destroyAllWindows()
                return boxes_to_props(boxes)
            elif k == 27:
                cv2.destroyAllWindows()
                return None
            elif k == ord('r') or k == ord('R'):
                boxes = props_to_pixels(DEFAULT_BOXES)
                redraw()

    # ===== 拖拽 =====
    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            # 点在按钮上不拖拽，其余区域均可拖
            child = self.childAt(e.pos())
            if isinstance(child, QPushButton):
                self._drag_pos = None
            else:
                self._drag_pos = e.globalPos() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if e.buttons() == Qt.LeftButton and self._drag_pos:
            self.move(e.globalPos() - self._drag_pos)

    # ===== 配置 =====
    def _close(self):
        self.timer.stop()
        self.capture.close()
        try:
            cv2.destroyAllWindows()
        except Exception:
            pass
        reply = QMessageBox.question(
            self, "退出", "确定退出掼蛋记牌器？\n当前记牌数据将丢失。",
            QMessageBox.Yes | QMessageBox.No, QMessageBox.No
        )
        if reply != QMessageBox.Yes:
            return
        self._save_config()
        sys.exit(0)

    def _load_config(self):
        try:
            if os.path.exists(CONFIG_PATH):
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
                regions = cfg.get("capture_regions", {})
                if regions:
                    self.capture.set_regions_from_config(regions)
                pos = cfg.get("window_pos")
                if pos and len(pos) == 2:
                    # 检查屏幕边界，防止越界
                    from PyQt5.QtWidgets import QDesktopWidget
                    screen = QDesktopWidget().availableGeometry(self)
                    x = max(screen.left(), min(pos[0], screen.right() - 200))
                    y = max(screen.top(), min(pos[1], screen.bottom() - 100))
                    self.move(x, y)
        except Exception:
            pass

    def _save_config(self):
        try:
            cfg = {}
            if os.path.exists(CONFIG_PATH):
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    cfg = json.load(f)
            cfg["window_pos"] = [self.x(), self.y()]
            with open(CONFIG_PATH, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
        except Exception:
            pass
