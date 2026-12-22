import sys
import ctypes
from ctypes import wintypes

import mss
from PySide6.QtCore import Qt, QTimer, QRect, QPoint
from PySide6.QtGui import QGuiApplication, QPixmap, QImage, QPainter, QColor, QPen
from PySide6.QtWidgets import (
    QApplication, QWidget, QLabel, QRubberBand, QVBoxLayout,
    QHBoxLayout, QPushButton, QSlider, QMenu
)

# Windows: keep the overlay and selection UI out of captured screen frames.
def exclude_from_capture(widget):
    if sys.platform != "win32":
        return
    try:
        hwnd = int(widget.winId())
        ctypes.windll.user32.SetWindowDisplayAffinity(hwnd, 0x00000011)  # WDA_EXCLUDEFROMCAPTURE
    except Exception:
        pass


class AreaSelector(QWidget):
    def __init__(self, callback):
        super().__init__()
        self.callback = callback
        self.origin = QPoint()
        self.rubber = QRubberBand(QRubberBand.Rectangle, self)
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.Tool)
        self.setWindowState(Qt.WindowFullScreen)
        self.setCursor(Qt.CrossCursor)
        self.setStyleSheet("background: rgba(0,0,0,65);")
        self.show()
        self.raise_()
        exclude_from_capture(self)

    def paintEvent(self, event):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor(0, 0, 0, 65))
        p.setPen(QPen(QColor(255, 255, 255), 1))
        p.drawText(24, 38, "Зажми левую кнопку мыши и выдели область. Esc — отмена.")
        p.end()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.origin = event.position().toPoint()
            self.rubber.setGeometry(QRect(self.origin, self.origin))
            self.rubber.show()

    def mouseMoveEvent(self, event):
        if self.rubber.isVisible():
            self.rubber.setGeometry(QRect(self.origin, event.position().toPoint()).normalized())

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self.rubber.isVisible():
            rect = self.rubber.geometry().normalized()
            if rect.width() >= 20 and rect.height() >= 20:
                self.close()
                self.callback(rect)
            else:
                self.rubber.hide()

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.close()


class PreviewWindow(QWidget):
    def __init__(self, source_rect):
        super().__init__()
        self.source_rect = source_rect
        self.drag_pos = None
        self.resize(420, 260)
        self.setWindowTitle("Screen Overlay")
        self.setWindowFlags(Qt.Window | Qt.WindowStaysOnTopHint)
        self.setMinimumSize(180, 120)
        self.setStyleSheet("background:#151515; color:white;")

        self.image = QLabel("Захват запускается…")
        self.image.setAlignment(Qt.AlignCenter)
        self.image.setMinimumSize(100, 70)
        self.image.setStyleSheet("background:#101010;")

        self.opacity_slider = QSlider(Qt.Horizontal)
        self.opacity_slider.setRange(35, 100)
        self.opacity_slider.setValue(100)
        self.opacity_slider.valueChanged.connect(lambda v: self.setWindowOpacity(v / 100))
        self.opacity_slider.setFixedWidth(90)

        self.reselect_btn = QPushButton("Выбрать область")
        self.reselect_btn.clicked.connect(self.reselect)
        self.hide_btn = QPushButton("Скрыть (F6)")
        self.hide_btn.clicked.connect(self.toggle_visible)
        self.close_btn = QPushButton("×")
        self.close_btn.setFixedWidth(28)
        self.close_btn.clicked.connect(QApplication.quit)

        controls = QHBoxLayout()
        controls.setContentsMargins(5, 3, 5, 3)
        controls.addWidget(self.reselect_btn)
        controls.addWidget(self.hide_btn)
        controls.addWidget(QLabel("Прозр."))
        controls.addWidget(self.opacity_slider)
        controls.addWidget(self.close_btn)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(4)
        layout.addWidget(self.image, 1)
        layout.addLayout(controls)

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_frame)
        self.timer.start(33)  # approximately 30 FPS
        self.show()
        exclude_from_capture(self)
        self.update_frame()

    def update_frame(self):
        try:
            r = self.source_rect
            with mss.mss() as sct:
                shot = sct.grab({"left": r.x(), "top": r.y(),
                                 "width": r.width(), "height": r.height()})
            img = QImage(shot.rgb, shot.width, shot.height,
                         shot.width * 3, QImage.Format_RGB888).copy()
            pix = QPixmap.fromImage(img).scaled(
                self.image.size(), Qt.KeepAspectRatio, Qt.SmoothTransformation
            )
            self.image.setPixmap(pix)
        except Exception as e:
            self.image.setText(f"Ошибка захвата: {e}")

    def reselect(self):
        self.timer.stop()
        self.hide()
        QTimer.singleShot(250, lambda: AreaSelector(self.set_new_area))

    def set_new_area(self, rect):
        self.source_rect = rect
        self.show()
        self.timer.start(33)
        self.update_frame()

    def toggle_visible(self):
        self.setVisible(not self.isVisible())

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_F6:
            self.toggle_visible()
        elif event.key() == Qt.Key_Escape:
            self.close()
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        choose = menu.addAction("Выбрать область заново")
        toggle = menu.addAction("Скрыть / показать")
        quit_action = menu.addAction("Выход")
        chosen = menu.exec(event.globalPos())
        if chosen == choose:
            self.reselect()
        elif chosen == toggle:
            self.toggle_visible()
        elif chosen == quit_action:
            QApplication.quit()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.drag_pos = event.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, event):
        if self.drag_pos and event.buttons() & Qt.LeftButton:
            self.move(event.globalPosition().toPoint() - self.drag_pos)

    def mouseReleaseEvent(self, event):
        self.drag_pos = None


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Screen Overlay")
    screen = QGuiApplication.primaryScreen()
    if screen is None:
        return 1
    selector = AreaSelector(lambda rect: start_preview(rect, app))
    app._selector = selector
    return app.exec()

def start_preview(rect, app):
    app._preview = PreviewWindow(rect)

if __name__ == "__main__":
    sys.exit(main())
