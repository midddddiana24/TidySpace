from PySide6.QtCore import Qt, QRectF
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap, QPainterPath
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QWidget


COLORS = dict(Documents="#4679ed", Photos="#23ad94", Videos="#966ced", Audio="#de6792",
              Installers="#f4a640", Archives="#6472ae", Code="#2ba9d4", Others="#93a3b9", Folders="#e9aa33")
PATHS = {
    "Overview": "M3 3h7v7H3z M14 3h7v7h-7z M3 14h7v7H3z M14 14h7v7h-7z",
    "Organizer": "M2 6Q2 4 4 4H9L12 7H20Q22 7 22 9V18Q22 20 20 20H4Q2 20 2 18Z M2 10H22",
    "Duplicates": "M10 8H19Q21 8 21 10V19Q21 21 19 21H10Q8 21 8 19V10Q8 8 10 8Z M5 16Q3 16 3 14V5Q3 3 5 3H14Q16 3 16 5",
    "History": "M3 11A9 9 0 1 1 5 18 M3 5V11H9 M12 7V12L15 14",
    "Settings": "M3 6H13M17 6H21M3 12H7M11 12H21M3 18H13M17 18H21 M13 6A2 2 0 1 0 17 6A2 2 0 1 0 13 6 M7 12A2 2 0 1 0 11 12A2 2 0 1 0 7 12 M13 18A2 2 0 1 0 17 18A2 2 0 1 0 13 18",
    "Documents": "M5 2H14L19 7V22H5Z M13 2V8H19 M9 12H15 M9 16H14",
    "Photos": "M3 4H21V20H3Z M3 17L10 11L15 16L18 13L21 16 M14 8A1.5 1.5 0 1 0 17 8A1.5 1.5 0 1 0 14 8",
    "Videos": "M3 5H16V19H3Z M16 10L22 7V17L16 14",
    "Audio": "M9 18V6L20 3V15 M9 18A3 3 0 1 1 3 18A3 3 0 1 1 9 18 M20 15A3 3 0 1 1 14 15A3 3 0 1 1 20 15",
    "Code": "M7 6L2 12L7 18 M17 6L22 12L17 18 M14 3L10 21",
    "Installers": "M12 2V15 M7 10L12 15L17 10 M3 15V21H21V15",
    "Archives": "M3 4H21V9H3Z M5 9V20H19V9 M10 13H14",
    "Others": "M3 7L12 2L21 7V17L12 22L3 17Z M3 7L12 12L21 7 M12 12V22",
    "Next": "M9 5L16 12L9 19",
    "Refresh": "M21 10A9 9 0 1 0 20 17 M21 4V10H15",
    "Shield": "M12 2L21 6Q21 18 12 22Q3 18 3 6Z M8 12L11 15L16 9",
    "Plus": "M4 12H20 M12 4V20",
    "Arrow": "M3 12H21 M14 5L21 12L14 19",
    "Undo": "M9 4L3 10L9 16 M3 10H14Q21 10 21 17V20",
}
PATHS["Folders"] = PATHS["Organizer"]
PATHS["Desktop"] = "M3 4H21V17H3Z M12 17V21 M8 21H16"
PATHS["Local Desktop"] = PATHS["Organizer"]
PATHS["Downloads"] = PATHS["Installers"]
PATHS["Apps"] = "M3 3H21V21H3Z M3 9H21 M7 6H8 M11 6H12 M7 13H11V17H7Z M15 13H17 M15 17H17"
COLORS["Apps"] = "#5283e8"

# A layered file wallet shared by the app icon and the overview.
ART = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 150">
<defs>
<linearGradient id="back" x2="0.6" y2="1"><stop stop-color="#518efd"/><stop offset="1" stop-color="#193ea8"/></linearGradient>
<linearGradient id="front" x2="0.2" y2="1"><stop stop-color="#66b5ff"/><stop offset="1" stop-color="#2462e6"/></linearGradient>
</defs>
<ellipse cx="104" cy="137" rx="75" ry="7" fill="#2859ba" opacity=".16"/>
<path d="M27 37Q25 25 37 25H74L88 39H161Q171 39 172 49L179 122Q180 135 164 135H52Q41 135 40 124Z" fill="url(#back)"/>
<g transform="rotate(-12 95 68)">
<rect x="55" y="24" width="75" height="87" rx="7" fill="#ffd174"/>
<path d="M65 39H100M65 49H110" stroke="#ed9a42" stroke-width="5" stroke-linecap="round"/></g>
<g transform="rotate(10 120 65)">
<rect x="87" y="15" width="72" height="92" rx="7" fill="#fff"/>
<rect x="97" y="26" width="52" height="36" rx="4" fill="#a7e7f1"/>
<circle cx="110" cy="37" r="6" fill="#fff"/>
<path d="M97 55L112 45L123 53L135 40L149 52V62H97Z" fill="#28b4a1"/></g>
<path d="M40 124L46 68Q47 58 57 58H96L107 69H181Q191 69 189 81L181 124Q179 135 167 135H51Q40 135 40 124" fill="url(#front)"/>
<path d="M103 101L112 110L131 91" stroke="#fff" stroke-width="7" fill="none" stroke-linecap="round" stroke-linejoin="round"/>
<path d="M22 64L25 74L35 77L25 80L22 90L19 80L9 77L19 74Z M179 15L181 23L189 25L181 27L179 35L177 27L169 25L177 23Z" fill="#6eaaff"/>
</svg>"""


def render(svg, width, height):
    img = QPixmap(width*2, height*2)
    img.fill(Qt.transparent)
    p = QPainter(img)
    QSvgRenderer(svg.encode()).render(p)
    p.end()
    img.setDevicePixelRatio(2)
    return img


def icon(name, color="#385478"):
    svg = f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><path d="{PATHS[name]}" fill="none" stroke="{color}" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round"/></svg>'
    return QIcon(render(svg, 22, 22))


class Distribution(QWidget):
    def __init__(self, sizes, track):
        super().__init__()
        self.sizes, self.track = sizes, track
        self.setFixedHeight(15)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        shape = QPainterPath()
        shape.addRoundedRect(QRectF(self.rect()), 7, 7)
        p.setClipPath(shape)
        p.fillRect(self.rect(), QColor(self.track))
        total = sum(self.sizes.values())
        x = 0
        if total:
            for name, size in self.sizes.items():
                w = self.width()*size/total
                p.fillRect(QRectF(x, 0, w, self.height()), QColor(COLORS[name]))
                x += w
        p.end()


def theme(dark):
    if dark:
        bg, side, ink, muted, edge, accent, tint, hover, hero = (
            "#161d2a", "#111825", "#edf4ff", "#acbcd1", "#334054", "#91baff", "#253e66",
            "#212d40", "#1d3455")
    else:
        bg, side, ink, muted, edge, accent, tint, hover, hero = (
            "#ffffff", "#f5f8fc", "#172845", "#556783", "#dfe6ef", "#245dcc", "#e0ecff",
            "#f1f6ff", "#eaf3ff")
    style = f"""
    QWidget {{ font-family: "Segoe UI"; font-size: 14px; color: {ink}; }}
    QMainWindow, QDialog, QMessageBox, #main, #viewport, QScrollArea, QMenu, QComboBox QAbstractItemView {{ background: {bg}; }}
    QLabel {{ background: transparent; }}
    #brand {{ font-size: 21px; font-weight: 700; }}
    #title {{ font-size: 27px; font-weight: 700; }}
    #heading {{ font-size: 18px; font-weight: 650; }}
    #strong {{ font-weight: 600; }}
    #muted {{ color: {muted}; font-size: 13px; }}
    #notice {{ color: {accent}; font-weight: 600; }}
    #rail {{ background: {side}; border-right: 1px solid {edge}; }}
    #hero {{ background: {hero}; border-radius: 18px; }}
    #line {{ background: {edge}; }}
    QPushButton, QComboBox, QLineEdit {{
        background: {bg}; border: 1px solid {edge}; border-radius: 8px;
        padding: 7px 12px; min-height: 20px;
    }}
    QPushButton {{ font-weight: 600; }}
    QPushButton:hover, QComboBox:hover {{ background: {hover}; border-color: {accent}; }}
    QComboBox {{ padding-right: 25px; }}
    QComboBox::drop-down {{ border: none; width: 23px; }}
    QPushButton:pressed {{ background: {tint}; }}
    QPushButton#primary {{ color: white; background: #2562d9; border: 1px solid #2562d9; padding: 9px 17px; }}
    QPushButton#primary:hover {{ background: #174fb8; }}
    QPushButton:disabled, QPushButton#primary:disabled {{ color: {muted}; background: {side}; border-color: {edge}; }}
    QPushButton#nav, QPushButton#link {{ background: transparent; border: 1px solid transparent; color: {muted}; text-align: left; }}
    QPushButton#nav {{ padding: 8px 14px; }}
    QPushButton#place {{ padding: 6px 10px; background: transparent; border: 1px solid transparent; text-align: left; color: {muted}; }}
    QPushButton#place:hover, QPushButton#place:checked {{ background: {tint}; color: {accent}; }}
    QPushButton#place:focus {{ border-color: {accent}; }}
    QPushButton#link {{ color: {accent}; padding: 5px 7px; }}
    QPushButton#nav:hover, QPushButton#link:hover {{ background: {hover}; color: {accent}; }}
    QPushButton#nav:checked {{ background: {tint}; color: {accent}; }}
    QPushButton:focus, QComboBox:focus, QLineEdit:focus, QPushButton#nav:focus, QPushButton#link:focus {{ border: 1px solid {accent}; }}
    QScrollArea {{ border: none; }}
    QTableWidget {{ background: {bg}; border: 1px solid {edge}; border-radius: 10px; outline: none;
                   selection-background-color: {tint}; selection-color: {ink}; }}
    QTableWidget::item {{ border-bottom: 1px solid {edge}; padding: 4px; }}
    QTableWidget::item:hover, QMenu::item:selected {{ background: {hover}; }}
    QHeaderView::section {{ background: {side}; color: {muted}; border: none; padding: 9px 5px;
                           font-size: 13px; font-weight: 600; }}
    QMenu {{ border: 1px solid {edge}; }}
    QMenu::item {{ padding: 8px 14px; }}
    QCheckBox {{ spacing: 9px; }}
    QTableWidget::indicator, QCheckBox::indicator {{ width: 16px; height: 16px; }}
    QTableWidget::indicator:unchecked, QCheckBox::indicator:unchecked {{
        border: 1px solid #8193ab; border-radius: 4px; background: {bg};
    }}
    QTableWidget::indicator:unchecked:hover, QCheckBox::indicator:unchecked:hover {{ background: {tint}; border-color: {accent}; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; }}
    QScrollBar::handle:vertical {{ background: {edge}; min-height: 32px; border-radius: 5px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QToolTip {{ color: {ink}; background: {bg}; border: 1px solid {edge}; padding: 5px; }}
    """
    return style, dict(bg=bg, side=side, ink=ink, muted=muted, edge=edge, accent=accent, tint=tint)
