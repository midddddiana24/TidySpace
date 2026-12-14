from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QPixmap, QPainter
from PySide6.QtCore import Qt
from design import render, ART

app = QApplication([])
img = QPixmap(256, 256)
img.fill(Qt.transparent)
p = QPainter(img)
p.drawPixmap(0, 32, render(ART, 256, 192))
p.end()
if not img.save("TidySpace.ico", "ICO"):
    raise RuntimeError("Could not save Windows icon")
