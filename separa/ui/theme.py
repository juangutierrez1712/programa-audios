"""Paleta y hoja de estilos. Dos temas (oscuro / claro) con la misma identidad:
fondo berenjena profundo, acento coral y un segundo acento menta."""
from __future__ import annotations

from ..config import resource_path

PALETTES = {
    "dark": {
        "bg": "#15121F", "surface": "#1E1A2E", "surface2": "#29243D", "border": "#3A3354",
        "text": "#F4F1FF", "muted": "#A9A3C4", "accent": "#FF6B5B", "accent_text": "#1A0F0D",
        "accent2": "#3DDBB4", "danger": "#FF5577", "wave": "#5B5380", "wave_played": "#FF8A7D",
    },
    "light": {
        "bg": "#F6F4FC", "surface": "#FFFFFF", "surface2": "#EEEAF8", "border": "#D9D3EC",
        "text": "#1D1933", "muted": "#615B7A", "accent": "#E4503F", "accent_text": "#FFFFFF",
        "accent2": "#0F9F7F", "danger": "#C9304F", "wave": "#C5BEDF", "wave_played": "#E4503F",
    },
}


def stylesheet(name: str) -> str:
    p = PALETTES[name]
    check = resource_path("assets", "check.svg").as_posix()
    return f"""
    QWidget {{ background: {p['bg']}; color: {p['text']}; font-family: 'Segoe UI Variable', 'Segoe UI', 'Inter', sans-serif; font-size: 10pt; }}
    QToolTip {{ background: {p['surface2']}; color: {p['text']}; border: 1px solid {p['border']}; padding: 6px; }}
    #Card {{ background: {p['surface']}; border: 1px solid {p['border']}; border-radius: 14px; }}
    #Card QWidget {{ background: transparent; }}
    #Brand {{ font-size: 17pt; font-weight: 700; }}
    #BrandDot {{ color: {p['accent']}; font-size: 17pt; font-weight: 800; }}
    #Section {{ color: {p['muted']}; font-size: 8.5pt; font-weight: 700; letter-spacing: 1px; }}
    #Muted {{ color: {p['muted']}; }}
    #Big {{ font-size: 12pt; font-weight: 600; }}
    #Time {{ font-family: 'Cascadia Mono', 'Consolas', monospace; font-size: 11pt; }}
    #DropZone {{ border: 2px dashed {p['border']}; border-radius: 12px; background: {p['surface2']}; }}
    #DropZone[hover="true"] {{ border-color: {p['accent']}; }}
    QPushButton {{ background: {p['surface2']}; border: 1px solid {p['border']}; border-radius: 9px; padding: 7px 14px; }}
    QPushButton:hover {{ border-color: {p['accent']}; }}
    QPushButton:focus {{ border: 2px solid {p['accent2']}; }}
    QPushButton:disabled {{ color: {p['muted']}; background: {p['surface']}; }}
    QPushButton#Primary {{ background: {p['accent']}; color: {p['accent_text']}; border: none; font-weight: 700; padding: 11px 16px; font-size: 11pt; }}
    QPushButton#Primary:disabled {{ background: {p['border']}; color: {p['muted']}; }}
    QPushButton#Round {{ border-radius: 22px; min-width: 44px; min-height: 44px; max-width: 44px; max-height: 44px; padding: 0; font-size: 14pt; }}
    QPushButton#Round#Play {{ background: {p['accent']}; color: {p['accent_text']}; }}
    QPushButton#Toggle {{ min-width: 30px; max-width: 30px; padding: 4px 0; font-weight: 700; }}
    QPushButton#Toggle:checked[kind="mute"] {{ background: {p['danger']}; color: white; border: none; }}
    QPushButton#Toggle:checked[kind="solo"] {{ background: {p['accent2']}; color: #08201A; border: none; }}
    QPushButton#Link {{ background: transparent; border: none; color: {p['accent2']}; padding: 2px 4px; }}
    QCheckBox {{ spacing: 8px; padding: 3px 0; }}
    QCheckBox::indicator {{ width: 18px; height: 18px; border-radius: 5px; border: 2px solid {p['border']}; background: {p['surface']}; }}
    QCheckBox::indicator:checked {{ background: {p['accent']}; border-color: {p['accent']}; image: url({check}); }}
    QCheckBox:focus {{ color: {p['accent2']}; }}
    QComboBox {{ background: {p['surface2']}; border: 1px solid {p['border']}; border-radius: 8px; padding: 6px 10px; }}
    QComboBox QAbstractItemView {{ background: {p['surface']}; selection-background-color: {p['accent']}; }}
    QProgressBar {{ background: {p['surface2']}; border: none; border-radius: 5px; height: 10px; text-align: center; color: transparent; }}
    QProgressBar::chunk {{ background: {p['accent']}; border-radius: 5px; }}
    QSlider::groove:horizontal {{ height: 6px; background: {p['surface2']}; border-radius: 3px; }}
    QSlider::sub-page:horizontal {{ background: {p['accent2']}; border-radius: 3px; }}
    QSlider::handle:horizontal {{ width: 16px; height: 16px; margin: -6px 0; border-radius: 8px; background: {p['text']}; }}
    QSlider:focus::handle:horizontal {{ background: {p['accent2']}; }}
    QScrollArea {{ border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; }}
    QScrollBar::handle:vertical {{ background: {p['border']}; border-radius: 5px; min-height: 30px; }}
    QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
    QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background: transparent; }}
    #TrackRow {{ background: {p['surface2']}; border-radius: 10px; }}
    #TrackRow QWidget {{ background: transparent; }}
    #TrackRow QLabel#Badge {{ background: {p['muted']}; }}
    #TrackRow QLabel#BadgeWarn, QLabel#BadgeWarn {{ color: #1A1300; background: #F2C14E; border-radius: 6px; padding: 1px 6px; font-size: 7.5pt; font-weight: 700; }}
    QPushButton#Accent {{ border: 1px solid {p['accent']}; color: {p['text']}; font-weight: 600; }}
    #TrackRow QLabel#Badge, QLabel#Badge {{ color: {p['bg']}; background: {p['muted']}; border-radius: 6px; padding: 1px 6px; font-size: 7.5pt; font-weight: 700; }}
    QMenuBar {{ background: {p['bg']}; }}
    QMenuBar::item:selected, QMenu::item:selected {{ background: {p['surface2']}; }}
    QMenu {{ background: {p['surface']}; border: 1px solid {p['border']}; }}
    """
