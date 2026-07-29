"""牌面识别 - 模板匹配（无需YOLO/GPU/训练）"""
import os, json, sys
from datetime import datetime
from typing import List
from pathlib import Path

import cv2
import numpy as np

from card_data import Rank, CLASS_TO_RANK

# 打包兼容：资源路径（exe内只读）vs 开发路径
if getattr(sys, 'frozen', False):
    _DATA_DIR = Path(sys._MEIPASS)          # Nuitka/PyInstaller 打包后
    _WRITE_DIR = Path(sys.executable).parent # exe 所在目录（可写）
else:
    _DATA_DIR = Path(__file__).parent
    _WRITE_DIR = _DATA_DIR

_LOG_FILE = str(_WRITE_DIR / "recognizer.log")
_TEMPLATES = {}  # {class_id: [template1, ...]}
# 文件名 → class_id 映射
_FILE_TO_CID = {
    'A': 0, '2': 1, '3': 2, '4': 3, '5': 4, '6': 5,
    '7': 6, '8': 7, '9': 8, '10': 9, 'J': 10, 'Q': 11,
    'K': 12, 'X': 13, 'D': 14,
}


def _load_templates():
    """从 templates/ 文件夹加载模板（支持多模板：A.png, A_2.png, ...）"""
    global _TEMPLATES
    if _TEMPLATES:
        return

    tpl_dir = _DATA_DIR / "templates"
    for cid in range(15):
        _TEMPLATES[cid] = []

    for fname, cid in _FILE_TO_CID.items():
        # 加载主模板 + 编号变体：A.png, A_2.png, A_3.png, ...
        for idx in range(20):  # 最多20个变体
            if idx == 0:
                path = tpl_dir / f"{fname}.png"
            else:
                path = tpl_dir / f"{fname}_{idx}.png"
            if not path.exists():
                continue
            img = cv2.imdecode(np.fromfile(str(path), dtype=np.uint8), cv2.IMREAD_GRAYSCALE)
            if img is not None:
                _TEMPLATES[cid].append(img)

    for cid in range(15):
        n = len(_TEMPLATES.get(cid, []))
        if n == 0:
            _log(f"  [WARN] 缺失模板 class {cid}")
        else:
            rank = CLASS_TO_RANK.get(cid)
            _log(f"  模板 class {cid:2d} ({rank.display if rank else '?'}): {n} 个")
    total = sum(len(v) for v in _TEMPLATES.values())
    _log(f"共加载 {total} 个模板")


def _log(msg: str):
    ts = datetime.now().strftime("%H:%M:%S")
    line = f"[{ts}] {msg}"
    try:
        with open(_LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _init_log():
    """每次启动清空旧日志"""
    try:
        with open(_LOG_FILE, "w", encoding="utf-8") as f:
            pass
    except Exception:
        pass


_init_log()
_log("=" * 40)
_log("card_recognizer 初始化(模板匹配模式)")


def _match(image: np.ndarray, threshold: float = 0.72, nms_overlap: float = 0.15) -> List[int]:
    """多模板匹配，返回 class_id 列表"""
    if len(image.shape) == 3:
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    else:
        gray = image

    raw = []
    for cid, tmpl_list in _TEMPLATES.items():
        for tmpl in tmpl_list:
            th, tw = tmpl.shape[:2]
            h, w = gray.shape[:2]
            if th > h or tw > w:
                continue
            result = cv2.matchTemplate(gray, tmpl, cv2.TM_CCOEFF_NORMED)
            ys, xs = np.where(result >= threshold)
            for x, y in zip(xs, ys):
                raw.append({
                    'cid': cid,
                    'score': float(result[y, x]),
                    'x1': x, 'y1': y, 'x2': x+tw, 'y2': y+th,
                })

    raw.sort(key=lambda d: -d['score'])
    kept = []
    for d in raw:
        conflict = False
        for k in kept:
            ox = max(0, min(d['x2'], k['x2']) - max(d['x1'], k['x1']))
            oy = max(0, min(d['y2'], k['y2']) - max(d['y1'], k['y1']))
            ov = ox * oy
            da = (d['x2']-d['x1']) * (d['y2']-d['y1'])
            if da > 0 and ov / da > nms_overlap:
                conflict = True
                break
        if not conflict:
            kept.append(d)

    return [d['cid'] for d in kept]


def recognize(image: np.ndarray, conf=0.72) -> List[Rank]:
    """识别手牌区"""
    if not _TEMPLATES:
        _load_templates()
    if not _TEMPLATES:
        _log("recognize: 无可用模板")
        return []

    class_ids = _match(image, threshold=conf)
    ranks = [CLASS_TO_RANK[cid] for cid in class_ids if cid in CLASS_TO_RANK]
    _log(f"recognize: {len(ranks)} 张牌")
    return ranks


def recognize_play(image: np.ndarray, region_name: str = "") -> tuple:
    """识别出牌区——放大补偿尺寸差
    返回: (ranks, fingerprint) 其中 fingerprint 是排序后的 class_id 元组，
          用于区分 小王(cid=13) 和 大王(cid=14)，避免 Counter 合并导致漏记"""
    if not _TEMPLATES:
        _load_templates()
    if not _TEMPLATES:
        return [], ()

    h, w = image.shape[:2]
    scaled = cv2.resize(image, (int(w * 1.15), int(h * 1.15)),
                        interpolation=cv2.INTER_LANCZOS4)
    class_ids = _match(scaled, threshold=0.62, nms_overlap=0.20)
    ranks = [CLASS_TO_RANK[cid] for cid in class_ids if cid in CLASS_TO_RANK]
    fingerprint = tuple(sorted(class_ids))
    rank_names = ' '.join(r.display for r in ranks) if ranks else '(无)'
    # 王额外标注 cid：13=小王 14=大王
    wang_detail = ''
    if 13 in class_ids or 14 in class_ids:
        wang_detail = ' [王详情: ' + ','.join(f'cid={c}' for c in class_ids if c in (13,14)) + ']'
    _log(f"recognize_play [{region_name}]: {len(ranks)} 张牌 [{rank_names}] (放大1.15x) fp={fingerprint}{wang_detail}")
    # ★ 调试：查看王模板的最佳匹配分数（即使低于阈值）
    if region_name:
        gray_scaled = cv2.cvtColor(scaled, cv2.COLOR_BGR2GRAY) if len(scaled.shape) == 3 else scaled
        wang_scores = []
        for cid in (13, 14):
            for tmpl in _TEMPLATES.get(cid, []):
                th, tw = tmpl.shape[:2]
                h2, w2 = gray_scaled.shape[:2]
                if th > h2 or tw > w2:
                    continue
                result = cv2.matchTemplate(gray_scaled, tmpl, cv2.TM_CCOEFF_NORMED)
                max_score = float(result.max())
                wang_scores.append((cid, max_score))
        if wang_scores:
            best = max(wang_scores, key=lambda x: x[1])
            all_scores = ','.join(f'cid{c}={s:.3f}' for c, s in sorted(wang_scores, key=lambda x: -x[1]))
            _log(f"recognize_play [{region_name}]: 王调试 top={best[1]:.3f} (cid={best[0]}) all=[{all_scores}]")
    return ranks, fingerprint


