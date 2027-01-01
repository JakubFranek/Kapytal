"""Fonts are created on first use, because a font which is created before QApplication
has no family and no size, and Qt then measures texts wrongly."""

from functools import cache

from PyQt6.QtGui import QFont


@cache
def get_font(*, bold: bool = False, overline: bool = False) -> QFont:
    font = QFont()
    if bold:
        font.setBold(True)
    if overline:
        font.setOverline(True)
    return font


@cache
def get_monospace_font() -> QFont:
    return QFont("Consolas")
