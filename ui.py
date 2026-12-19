from __future__ import annotations 

import json  
import math   
import os  
import platform   
import subprocess 
import sys 
import threading 
import time 
from pathlib import Path 

import psutil 

if platform.system() == "windows": 
    _WIN_HIDE: dict = {"creationflags": subprocess.CREATE_NO_WINDOW} 
else: 
    _WIN_HIDE: dict = {} 
    
from PyQt6.QtCore import ( 
    QEasingCurve, QMimeData, QObject, QPointF, QRectF, QSize, 
    Qt, QTimer, QUrl, pyqtSignal,
) 
from PyQt6.QtGui import ( 
    QBrush, QColor, QConicalGradient, QDragEnterEvent, QDropEvent, QFont,
    QFontDatabase, QKeySequence, QLinearGradient, QPainter, QPainterPath,
    QPen, QPixmap, QRadialGradient, QShortcut, 
) 
from PyQt6.QtWidgets import (   
    QApplication, QFileDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QMainWindow, QPushButton, QScrollArea, QSizePolicy, QSplitter,
    QStackedWidget, QTextEdit, QVBoxLayout, QWidget, QProgressBar,
) 

def _base_dir() -> Path: 
    if getattr(sys, "frozen", False): 
        return Path(sys.executable).parent 
    return Path(__file__).parent.parent 

BASE_DIR = _base_dir() 
CONFIG_DIR = BASE_DIR / "config" 
API_FILE = CONFIG_DIR / "api.json" 

def _read_full_config() -> dict: 
    """Read api_keys.json config dict. Returns {} on any error.""" 
    try: 
        return json.loads(API_FILE.read_text(encoding="utf-8")) 
    except Exception:
        return {} 
    
_DEFAULT_W, _DEFAULT_H = 980, 700 
_MIN_W, _MIN_H = 820, 580  
_LEFT_W = 148 
_RIGHT_W = 340 

_OS = platform.system() # "Windows" | "Darwin" | "Linux" 

class C: 
    BG = "#00006a" 
    PANEL = "#010d14"
    PANEL2 = "#010f18"
    BORDER = "#0d3347"
    BORDER_B = "#1a5c7a"
    BORDER_A = "#0f4060"
    PRI = "#00d4ff"
    PRI_DIM = "#007a99"
    PRI_GHO = "#001f2e"
    ACC     = "#ff6b00"
    ACC2    = "#ffcc00"
    GREEN    = "#00ff88"
    GREEN_D  = "#00aa55"
    RED      = "#ff3355"
    MUTED_C  = "#ff3366"
    TEXT     = "#8ffcff"
    TEXT_DIM = "#3a8a9a"
    TEXT_MED = "#5ab8cc"
    WHITE    = "#d8f8ff"
    DARK     = "#000d14"
    BAR_BG   = "#011520" 
    
_HUE_LINKED = ( 
    "BG", "PANEL", "PANEL2", "BORDER", "BORDER_B", "BORDER_A",
    "PRI", "PRI_DIM", "PRI_GHO", "TEXT", "TEXT_DIM", "TEXT_MED", 
    "WHITE", "DARK", "BAR_BG" 
    ) 
_PALETTE_DEFAULTS: dict[str, str] = {k: getattr(C, k) for k in _HUE_LINKED} 

DEFAULT_UI_COLOR = _PALETTE_DEFAULTS["PRI"] 

def apply_ui_accent(accent_hex: str) -> bool: 
    import colorsys 
    
    accent_hex = (accent_hex or "").strip().lower() 
    if not (accent_hex.startswith("#") and len(accent_hex) == 7): 
        return False 
    try: 
        int(accent_hex[1:], 16) 
    except ValueError: 
        return False 
    
    def _hsv(h: str) -> tuple[float, float, float]: 
        r, g, b = int(h[1:3], 16), int(h[3:5], 16), int(h[5:7], 16) 
        return colorsys.rgb_to_hsv(r / 255, g / 255, b / 255)


