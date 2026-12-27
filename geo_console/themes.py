"""Geo Console's complete visual system.

Kehribar, Neon and Grafit are independent screenshot-derived palettes. Every
QSS rule, paint color, font and theme metric lives here. Applying a theme only
touches the supplied plugin widget, never QGIS's application palette.
"""
from dataclasses import dataclass, replace
from functools import lru_cache

from qgis.PyQt.QtCore import QPointF, QRectF, Qt
from qgis.PyQt.QtGui import QColor, QFont, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF


DEFAULT_THEME = "graphite"


@dataclass(frozen=True)
class Theme:
    id: str
    name: str
    description: str
    background: str
    surface: str
    surface_alt: str
    input_background: str
    border: str
    border_focus: str
    text: str
    muted: str
    subtle: str
    accent: str
    accent_text: str
    selection: str
    hover: str
    icon_background: str
    disabled: str
    selection_end: str
    badge_background: str
    scrollbar: str
    favorite: str
    shadow: str
    contour: str
    header_background: str
    radius: int = 8
    row_height: int = 58
    input_radius: int = 5
    tab_radius: int = 0
    input_height: int = 48
    font_family: str = "Segoe UI"
    font_size: int = 14
    title_size: int = 26
    row_title_size: int = 18
    row_subtitle_size: int = 11
    type_size: int = 11
    header_height: int = 70
    padding: int = 24
    spacing: int = 14
    icon_size: int = 24
    sidebar_width: int = 290
    sidebar: bool = True
    topography: bool = False
    normal_weight: QFont.Weight = QFont.Weight.Normal
    selected_weight: QFont.Weight = QFont.Weight.DemiBold
    title_weight: QFont.Weight = QFont.Weight.DemiBold
    logo_top: str = ""
    logo_middle: str = ""
    logo_bottom: str = ""
    base_id: str = ""

    @property
    def style_id(self):
        return self.base_id or self.id

    def color(self, name):
        """A fresh QColor avoids shared mutable paint objects."""
        return QColor(getattr(self, name) or self.accent)

    @property
    def qss(self):
        return _stylesheet(self)


THEMES = {
    "amber": Theme(
        id="amber", name="Toprak",
        description="Sıcak altın, bronz yüzeyler ve ince topoğrafya çizgileri.",
        background="#1B1713", surface="#211C17", surface_alt="#282119",
        input_background="#2B251C", border="#625343", border_focus="#FFBD3B",
        text="#F6F1E7", muted="#D0C4AF", subtle="#9D8C70", accent="#FFB82F",
        accent_text="#241806", selection="#5B411D", hover="#342A1D",
        icon_background="#4C391B", disabled="#7A7161", selection_end="#3D2D19",
        badge_background="#342E16", scrollbar="#897042", favorite="#FFD36D",
        shadow="#0D0A07", contour="#72501F", header_background="#241E17",
        radius=14, row_height=58, input_radius=18, tab_radius=7,
        input_height=54, topography=True,
    ),
    "neon": Theme(
        id="neon", name="Neon",
        description="Gece laciverti, indigo sekmeler ve parlak camgöbeği vurgular.",
        background="#090D29", surface="#0D1332", surface_alt="#111A40",
        input_background="#0C1538", border="#535BCE", border_focus="#08E8FA",
        text="#F4F3FF", muted="#C2C7EA", subtle="#8893C0", accent="#09DFF3",
        accent_text="#071226", selection="#2538A7", hover="#172150",
        icon_background="#13214B", disabled="#70799B", selection_end="#172261",
        badge_background="#19284B", scrollbar="#4653A0", favorite="#A7F7FF",
        shadow="#030518", contour="#283D7A", header_background="#0B102D",
        radius=24, row_height=72, input_radius=18, tab_radius=16,
        input_height=68, font_size=15, title_size=29, row_title_size=20,
        row_subtitle_size=12, header_height=78, padding=28, spacing=17,
        icon_size=30, sidebar=False,
        logo_top="#27D7EA", logo_middle="#259CDF", logo_bottom="#3044ED",
    ),
    "graphite": Theme(
        id="graphite", name="Modern",
        description="Kömür grisi, sade çizgiler ve amber vurgular.",
        background="#141719", surface="#181C1E", surface_alt="#202426",
        input_background="#1D2224", border="#383D40", border_focus="#FFB52C",
        text="#F1F0EC", muted="#C5C6C3", subtle="#8D9292", accent="#FFB52C",
        accent_text="#201807", selection="#302D25", hover="#24282A",
        icon_background="#262A2B", disabled="#73797A", selection_end="#292820",
        badge_background="#202527", scrollbar="#5A6061", favorite="#FFC963",
        shadow="#090B0C", contour="#51462B", header_background="#15191B",
    ),
}


def get_theme(theme_id=None):
    """Unknown/corrupt stored IDs always resolve to the default Grafit theme."""
    if isinstance(theme_id, Theme):
        return theme_id
    return THEMES.get(theme_id, THEMES[DEFAULT_THEME]) if isinstance(theme_id, str) else THEMES[DEFAULT_THEME]


def custom_theme(base_id="graphite", accent="#FFB52C"):
    """Create an independent immutable variant; built-in themes never change."""
    if base_id not in THEMES:
        raise ValueError("Özel tema için geçerli bir temel tema seç.")
    color = QColor(accent)
    if not color.isValid() or color.alpha() != 255:
        raise ValueError("Geçerli, opak bir vurgu rengi seç.")
    base = THEMES[base_id]
    def mix(amount):
        bg = QColor(base.background)
        return QColor(round(bg.red()*(1-amount)+color.red()*amount),
                      round(bg.green()*(1-amount)+color.green()*amount),
                      round(bg.blue()*(1-amount)+color.blue()*amount)).name()
    def linear(value):
        value /= 255
        return value / 12.92 if value <= .04045 else ((value + .055) / 1.055) ** 2.4
    luminance = .2126*linear(color.red())+.7152*linear(color.green())+.0722*linear(color.blue())
    foreground = "#101010" if luminance > .179 else "#FFFFFF"
    return replace(base, id="custom", name="Özel", base_id=base_id,
                   accent=color.name(), border_focus=color.name(), accent_text=foreground,
                   selection=mix(.24), selection_end=mix(.12), hover=mix(.10),
                   favorite=color.lighter(125).name(), scrollbar=mix(.55),
                   contour=color.darker(220).name(), logo_top=color.name(),
                   logo_middle=color.darker(120).name(), logo_bottom=color.darker(155).name())


def custom_preview(theme, configured=False):
    """Render the actual custom palette, or a softly blurred unconfigured card."""
    theme = get_theme(theme)
    mini = QPixmap(112, 64)
    mini.fill(theme.color("background") if configured else QColor("#35383A"))
    p = QPainter(mini)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(theme.color("surface_alt") if configured else QColor("#66696B"))
    p.drawRoundedRect(QRectF(5, 5, 102, 9), 2, 2)
    p.setBrush(theme.color("input_background") if configured else QColor("#45494B"))
    p.setPen(QPen(theme.color("accent") if configured else QColor("#929597"), 1))
    p.drawRoundedRect(QRectF(5, 18, 102, 10), 2, 2)
    p.setPen(Qt.PenStyle.NoPen)
    for i in range(3):
        p.setBrush(theme.color("selection" if i == 0 else "surface") if configured else QColor("#565A5C"))
        p.drawRoundedRect(QRectF(5, 33 + i*9, 102, 7), 2, 2)
        p.setBrush(theme.color("accent") if configured else QColor("#929597"))
        p.drawEllipse(QRectF(8, 35+i*9, 3, 3))
    p.end()
    image = mini.scaled(224, 128, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    p = QPainter(image)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    if not configured:
        p.fillRect(image.rect(), QColor(60, 62, 64, 110))
        font = QFont(theme.font_family)
        font.setPixelSize(74)
        path = QPainterPath()
        path.addText(QPointF(91, 91), font, "?")
        for width, alpha in ((14, 16), (9, 26), (5, 45)):
            p.setPen(QPen(QColor(255,255,255,alpha), width))
            p.drawPath(path)
        p.setPen(Qt.PenStyle.NoPen)
        p.fillPath(path, QColor("#FFFFFF"))
    p.end()
    return QIcon(image)


def _stylesheet(t):
    """Generate one scoped sheet shared by the palette and its own dialogs."""
    if t.style_id == "neon":
        tab_background = "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #6558FF,stop:1 #353EF4)"
        tab_text = t.text
        input_border = "2px solid " + t.accent
        selected_tab_border = "1px solid " + t.border
        input_bottom = ""
    elif t.style_id == "amber":
        tab_background = "qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #A77826,stop:1 #6C4917)"
        tab_text = t.text
        input_border = "2px solid " + t.accent
        selected_tab_border = "1px solid " + t.accent
        input_bottom = ""
    else:
        tab_background = "transparent"
        tab_text = t.text
        input_border = "1px solid " + t.border
        selected_tab_border = "0px solid transparent"
        input_bottom = "border-bottom:2px solid " + t.accent + ";"
    button_background = ("qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 " + t.accent + ",stop:1 " + t.favorite + ")")
    input_focus = ("border-color:" + t.border + ";border-bottom-color:" + t.accent + ";"
                   if t.style_id == "graphite" else "border-color:" + t.border_focus + ";")
    tab_bottom = "border-bottom:3px solid " + t.accent + ";" if t.style_id == "graphite" else ""
    if t.id == "custom":
        tab_background, tab_text = t.accent, t.accent_text
    return f"""
        QDialog#GeoConsolePalette, QDialog#GeoConsoleCaptionEditor,
        QDialog#GeoConsoleHelp {{
            background:{t.background}; color:{t.text};
            border:1px solid {t.border}; border-radius:{t.radius}px;
        }}
        QWidget {{ font-family:'{t.font_family}'; font-size:{t.font_size}px; }}
        QLabel {{ color:{t.text}; background:transparent; }}
        QFrame#header {{ background:transparent; border:0; border-bottom:1px solid {t.border}; }}
        QLabel#title {{ color:{t.text}; font-size:{t.title_size}px; font-weight:650; }}
        QLabel#consoleTitle, QLabel#titleAccent {{ color:{t.accent}; font-size:{t.title_size}px; font-weight:650; }}
        QLabel#headerSubtitle {{ color:{t.subtle}; font-size:11px; }}
        QLabel#shortcut {{ color:{t.text}; background:{t.badge_background}; border:1px solid {t.border};
            border-radius:6px; padding:6px 10px; font-size:12px; }}
        QDialog#GeoConsolePalette[compact="true"] QLineEdit#search {{ font-size:16px; padding:3px 9px; }}
        QDialog#GeoConsolePalette[compact="true"] QLabel#title, QDialog#GeoConsolePalette[compact="true"] QLabel#titleAccent {{ font-size:20px; }}
        QDialog#GeoConsolePalette[compact="true"] QPushButton#filter {{ font-size:12px; padding:3px 6px; }}
        QToolButton#themeCard {{ color:{t.text}; background:{t.surface}; border:1px solid {t.border}; border-radius:8px; padding:6px; }}
        QToolButton#themeCard:checked {{ border:2px solid {t.accent}; background:{t.selection}; }}
        QToolButton#themeCard:hover {{ border-color:{t.accent}; }}
        QPushButton#customColor {{ color:{t.accent_text}; background:{t.accent}; border:1px solid {t.border}; padding:8px; border-radius:6px; }}
        QLineEdit#search {{ color:{t.text}; background:{t.input_background};
            border:{input_border}; border-radius:{t.input_radius}px; {input_bottom}
            padding:7px 14px; font-size:20px; selection-background-color:{t.selection}; }}
        QLineEdit#search:focus {{ {input_focus} }}
        QPushButton#filter {{ color:{t.muted}; background:transparent; border:0;
            border-bottom:3px solid transparent; border-radius:{t.tab_radius}px;
            padding:7px 10px; font-size:14px; }}
        QPushButton#filter:hover {{ color:{t.text}; background:{t.hover}; }}
        QPushButton#filter:checked {{ color:{tab_text}; background:{tab_background};
            border:{selected_tab_border}; {tab_bottom} font-weight:650; }}
        QFrame#context {{ border:0; border-top:1px solid {t.border}; border-bottom:1px solid {t.border};
            border-radius:0; background:transparent; }}
        QLabel#contextText {{ color:{t.muted}; font-size:13px; }}
        QCheckBox {{ color:{t.muted}; font-size:12px; spacing:6px; background:transparent; }}
        QCheckBox:disabled {{ color:{t.disabled}; }}
        QCheckBox::indicator {{ width:14px; height:14px; border:1px solid {t.subtle};
            border-radius:3px; background:{t.input_background}; }}
        QCheckBox::indicator:checked {{ background:{t.accent}; border-color:{t.accent}; }}
        QCheckBox::indicator:disabled {{ border-color:{t.border}; background:{t.surface}; }}
        QLabel#section, QLabel#muted {{ color:{t.subtle}; font-size:11px; }}
        QListWidget#results {{ background:transparent; border:0; outline:0; padding:0; }}
        QListWidget#results::item {{ background:transparent; border:0; padding:0; }}
        QListWidget#results::item:selected {{ background:transparent; }}
        QStackedWidget {{ border:0; background:transparent; }}
        QLabel#emptyTitle {{ color:{t.text}; font-size:18px; font-weight:600; }}
        QLabel#emptySymbol {{ color:{t.accent}; font-size:34px; }}
        QToolButton#headerButton, QToolButton#captionSettingsButton {{ color:{t.muted}; background:transparent;
            border:1px solid transparent; border-radius:5px; padding:3px; min-width:22px; font-size:20px; }}
        QToolButton#headerButton:hover, QToolButton#captionSettingsButton:hover {{ color:{t.accent};
            background:{t.hover}; border-color:{t.border}; }}
        QToolButton#favoriteButton {{ color:{t.text}; background:transparent; border:1px solid transparent;
            border-radius:5px; padding:8px 12px; font-size:14px; }}
        QToolButton#favoriteButton:hover {{ color:{t.favorite}; background:{t.hover}; border-color:{t.border}; }}
        QToolButton#favoriteButton:disabled {{ color:{t.disabled}; }}
        QPushButton#runButton {{ color:{t.accent_text}; background:{button_background}; border:1px solid {t.accent};
            border-radius:6px; padding:9px 17px; font-size:15px; font-weight:650; }}
        QPushButton#runButton:hover {{ background:{t.favorite}; }}
        QPushButton#runButton:pressed {{ background:{t.accent}; }}
        QPushButton#runButton:disabled {{ color:{t.disabled}; background:{t.surface_alt}; border-color:{t.border}; }}
        QLabel#keyboardHint, QLabel#version {{ color:{t.subtle}; font-size:11px; }}
        QFrame#footer {{ background:transparent; border:0; border-top:1px solid {t.border}; }}
        QFrame#detailsPanel {{ background:transparent; border:0; border-left:1px solid {t.border}; }}
        QFrame#mainContent, QFrame#leftColumn {{ background:transparent; border:0; }}
        QFrame#contextSidebar {{ background:transparent; border:0; border-left:1px solid {t.border}; }}
        QFrame#headerDivider {{ background:{t.accent}; border:0; min-width:1px; max-width:1px; }}
        QFrame#sidebarRule {{ background:{t.border}; border:0; min-height:1px; max-height:1px; }}
        QLabel#sidebarEyebrow, QLabel#sidebarMeta, QLabel#sidebarSelection {{ color:{t.muted}; font-size:14px; }}
        QLabel#sidebarLayerName {{ color:{t.accent}; font-size:19px; font-weight:650; }}
        QFrame#footerHint {{ background:transparent; border:0; }}
        QLabel#detailLayerName {{ color:{t.accent}; font-size:18px; font-weight:650; }}
        QLabel#detailTitle {{ color:{t.text}; font-size:19px; font-weight:650; }}
        QLabel#detailBody {{ color:{t.muted}; font-size:14px; }}
        QLabel#detailKind {{ color:{t.subtle}; font-size:12px; }}
        QPlainTextEdit#detailHelp {{ color:{t.muted}; background:transparent; border:0;
            font-size:14px; padding:0; selection-background-color:{t.selection}; }}
        QFrame#detailDivider {{ background:{t.border}; border:0; min-height:1px; max-height:1px; }}
        QScrollBar:vertical {{ width:7px; background:transparent; margin:2px 0; }}
        QScrollBar::handle:vertical {{ background:{t.scrollbar}; border-radius:3px; min-height:26px; }}
        QScrollBar::handle:vertical:hover {{ background:{t.accent}; }}
        QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height:0; }}
        QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{ background:transparent; }}
        QToolTip {{ color:{t.text}; background:{t.surface_alt}; border:1px solid {t.border}; padding:6px; }}
        QLabel#captionHeading {{ color:{t.text}; font-size:20px; font-weight:650; }}
        QLabel#captionNote {{ color:{t.muted}; font-size:12px; }}
        QLineEdit#captionEdit, QComboBox#themeSelector {{ color:{t.text}; background:{t.input_background};
            border:1px solid {t.border}; border-radius:6px; padding:9px 11px; font-size:14px; }}
        QLineEdit#captionEdit:focus, QComboBox#themeSelector:focus {{ border-color:{t.border_focus}; }}
        QComboBox#themeSelector {{ min-height:20px; padding-right:28px; }}
        QComboBox#themeSelector::drop-down {{ border:0; width:24px; }}
        QComboBox#themeSelector QAbstractItemView {{ color:{t.text}; background:{t.surface};
            border:1px solid {t.border}; selection-background-color:{t.selection};
            selection-color:{t.text}; outline:0; padding:4px; }}
        QFrame#captionPreviewPanel {{ background:{t.surface_alt}; border:1px solid {t.border}; border-radius:7px; }}
        QLabel#captionPreviewTitle {{ color:{t.text}; font-size:17px; font-weight:600; }}
        QLabel#captionPreview {{ color:{t.muted}; font-size:12px; }}
        QDialog#GeoConsoleCaptionEditor QPushButton, QDialog#GeoConsoleHelp QPushButton {{
            color:{t.muted}; background:{t.surface_alt}; border:1px solid {t.border};
            border-radius:6px; padding:8px 12px; font-size:13px; }}
        QDialog#GeoConsoleCaptionEditor QPushButton:hover, QDialog#GeoConsoleHelp QPushButton:hover {{
            color:{t.text}; border-color:{t.accent}; }}
        QDialog#GeoConsoleCaptionEditor QPushButton#captionSave {{ color:{t.accent_text};
            background:{t.accent}; border-color:{t.accent}; font-weight:650; }}
        QDialog#GeoConsoleCaptionEditor QPushButton#captionSave:hover {{ background:{t.favorite}; }}
    """


def apply_theme(widget, theme_id=None):
    """The only QSS/font application entry point for plugin-owned windows."""
    theme = get_theme(theme_id)
    widget.theme_spec = theme
    widget.setProperty("geoConsoleTheme", theme.id)
    font = QFont(theme.font_family)
    font.setPixelSize(theme.font_size)
    widget.setFont(font)
    widget.setStyleSheet(theme.qss)
    widget.update()
    return theme


def theme_icon(theme_id=DEFAULT_THEME):
    """Layer-stack icon drawn from the active theme; no legacy bitmap colors."""
    return _theme_icon(get_theme(theme_id))


@lru_cache(maxsize=16)
def _theme_icon(theme):
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(theme.color("accent"), 3, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    positions = ((40, "logo_bottom"), (29, "logo_middle"), (18, "logo_top"))
    for y, role in positions:
        polygon = QPolygonF([QPointF(10, y + 5), QPointF(32, y - 6),
                             QPointF(54, y + 5), QPointF(32, y + 16)])
        if theme.style_id == "neon":
            painter.setBrush(theme.color(role))
        elif y == 18:
            painter.setBrush(theme.color("accent") if theme.style_id == "amber" else Qt.BrushStyle.NoBrush)
        else:
            painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolygon(polygon)
    painter.end()
    return QIcon(pixmap)
