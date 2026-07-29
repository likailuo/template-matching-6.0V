"""屏幕截取 - 多区域支持"""

import cv2
import numpy as np
import mss
from typing import Optional, Dict, Tuple


class ScreenCapture:
    def __init__(self):
        self.sct = mss.mss()
        self.regions: Dict[str, dict] = {}

    def set_region(self, name: str, left: int, top: int, width: int, height: int):
        self.regions[name] = {"left": left, "top": top, "width": width, "height": height}

    def set_regions_from_config(self, cfg: dict):
        for name, (l, t, w, h) in cfg.items():
            self.set_region(name, l, t, w, h)

    def has_region(self, name: str) -> bool:
        return name in self.regions

    def capture(self, name: str) -> Optional[np.ndarray]:
        if name not in self.regions:
            return None
        img = self.sct.grab(self.regions[name])
        return cv2.cvtColor(np.array(img), cv2.COLOR_BGRA2BGR)

    def capture_all(self) -> Dict[str, Optional[np.ndarray]]:
        return {name: self.capture(name) for name in self.regions}

    def close(self):
        """释放 mss 截图资源（GDI 句柄）"""
        try:
            self.sct.close()
        except Exception:
            pass

    def __del__(self):
        self.close()
