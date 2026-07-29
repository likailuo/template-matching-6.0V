"""掼蛋记牌器 - 模板匹配版
电脑微信小程序 边锋掼蛋 专用记牌器
"""

import sys
import os
from PyQt5.QtCore import Qt
from PyQt5.QtWidgets import QApplication
from PyQt5.QtGui import QFont, QIcon
from ui.main_window import MainWindow

if __name__ == "__main__":
    # 高 DPI 适配
    os.environ["QT_AUTO_SCREEN_SCALE_FACTOR"] = "1"
    QApplication.setAttribute(Qt.AA_EnableHighDpiScaling, True)
    QApplication.setAttribute(Qt.AA_UseHighDpiPixmaps, True)

    app = QApplication(sys.argv)
    app.setFont(QFont("Microsoft YaHei", 9))
    app.setStyleSheet(
        "QToolTip{background:#2d2d2d;color:#ccc;border:1px solid #555;padding:4px;}"
    )

    # 应用图标（任务栏 + Alt+Tab）
    if getattr(sys, 'frozen', False):
        icon_path = os.path.join(os.path.dirname(sys.executable), "图标.ico")
    else:
        icon_path = os.path.join(os.path.dirname(os.path.dirname(__file__)), "图标.ico")
    app.setWindowIcon(QIcon(icon_path))

    window = MainWindow()
    window.show()
    sys.exit(app.exec_())
