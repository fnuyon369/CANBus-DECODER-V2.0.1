"""Tema putih dengan gradasi merah."""
RED = "#E11D48"
RED_DARK = "#B3122F"
RED_DEEP = "#6F0A1B"
INK = "#16121A"
MUTED = "#596170"
GRAPHITE = "#0000FF" # Ganti warna biru
ORANGE = "#25D904" # Ganti warna hijau 
BORDER = "#EAD3D8"
SLOT_COLORS = [RED, GRAPHITE, ORANGE]  # warna tiap slot data di grafik

QSS = f"""
QWidget {{ font-family: "Segoe UI", "Inter", "Noto Sans", sans-serif; font-size: 12px; color: {INK}; }}
QMainWindow, QWidget#root {{ background: qradialgradient(cx:1, cy:0, radius:1.1, fx:1, fy:0,
    stop:0 #FDECEF, stop:0.55 #FFFFFF, stop:1 #FFFFFF); }}
QFrame#bar {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {RED_DEEP}, stop:0.55 {RED_DARK}, stop:1 {RED}); }}
QFrame#bar QLabel {{ color: white; background: transparent; }}
QLabel#title {{ font-size: 15px; font-weight: 700; }}
QFrame#bar QPushButton {{ background: rgba(255,255,255,40); color: white; border: 1px solid rgba(255,255,255,120);
    border-radius: 8px; padding: 4px 12px; }}
QFrame#bar QPushButton:hover {{ background: rgba(255,255,255,80); }}
QFrame#bar QPushButton:disabled {{ color: rgba(255,255,255,140); }}
QFrame#side {{ background: rgba(255,255,255,200); border-right: 1px solid {BORDER}; }}
QLabel[class="h"] {{ color: #9F1239; font-size: 11px; font-weight: 600; }}
QLabel[class="m"] {{ color: {MUTED}; font-size: 11px; }}
QFrame#card {{ background: rgba(255,255,255,235); border: 1px solid {BORDER}; border-radius: 10px; }}
QFrame#accent {{ background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {RED_DARK}, stop:0.5 #FF5A5F, stop:1 rgba(255,90,95,0));
    border: none; border-radius: 1px; }}
QLabel#kpiValue {{ font-family: "Consolas", "JetBrains Mono", monospace; font-size: 18px; font-weight: 700; }}
QPushButton {{ background: white; border: 1px solid {BORDER}; border-radius: 8px; padding: 3px 10px; min-height: 18px; }}
QPushButton:hover {{ border-color: {RED}; }}
QPushButton:disabled {{ color: #9AA3AF; background: #F4F6F8; }}
QPushButton:checked {{ color: white; border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {RED_DARK}, stop:1 {RED}); }}
QPushButton#primary {{ border: 2px solid {RED}; }}
QListWidget {{ background: transparent; border: none; outline: none; }}
QListWidget::item {{ border: 1px solid {BORDER}; border-radius: 10px; padding: 6px; margin: 2px 0; background: white; }}
QListWidget::item:selected {{ border: 2px solid {RED}; color: {INK}; background: #FFF1F3; }}
QTabWidget::pane {{ border: none; }}
QTabBar::tab {{ background: white; border: 1px solid {BORDER}; border-radius: 8px; padding: 4px 14px; margin-right: 5px; }}
QTabBar::tab:selected {{ color: white; border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 {RED_DARK}, stop:1 {RED}); }}
QCheckBox {{ spacing: 6px; padding: 2px 6px; border: 2px solid #D9DEE5; border-radius: 9px; font-size: 11px; color: {MUTED}; background: white; }}
QCheckBox:checked {{ border-color: {RED_DARK}; font-weight: 600; background: white; }}
QCheckBox:disabled {{ color: #A8B0BB; background: #F7F8FA; }}
QTableWidget {{ background: white; border: 1px solid {BORDER}; gridline-color: #F0E4E7; }}
QHeaderView::section {{ background: {RED_DARK}; color: white; border: none; padding: 4px; font-weight: 600; }}
QStatusBar {{ background: rgba(255,255,255,230); color: {MUTED}; border-top: 1px solid {BORDER}; }}
QProgressBar {{ border: none; background: #F3E3E7; height: 6px; border-radius: 3px; }}
QProgressBar::chunk {{ background: {RED}; border-radius: 3px; }}
QFrame#ev {{ border-radius: 8px; border: 1px solid {BORDER}; border-left: 4px solid {BORDER}; background: white; }}
QFrame#ev:hover {{ border-color: {RED}; background: #FFF6F8; }}
QFrame#ev QLabel {{ background: transparent; border: none; }}
QLabel#warn {{ background: #FFF4DD; border: 1px solid #E0A526; border-radius: 8px; padding: 6px 10px; color: #7A4B00; }}
QScrollArea {{ background: transparent; border: none; }}
"""
