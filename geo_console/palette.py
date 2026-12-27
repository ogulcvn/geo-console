"""Native Qt command palette, with keyboard and live layer context support."""
import math
import re
from pathlib import Path
from html import unescape

from qgis.PyQt import sip

from qgis.PyQt.QtCore import QEvent, QRectF, QSize, Qt, QTimer
from qgis.PyQt.QtGui import QFont, QIcon, QKeySequence, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from qgis.PyQt.QtWidgets import (
    QApplication, QCheckBox, QComboBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QListView, QMessageBox, QPushButton, QSizeGrip,
    QStackedWidget, QStyledItemDelegate, QStyle, QToolButton, QVBoxLayout, QSizePolicy, QPlainTextEdit, QColorDialog,
)
from qgis.core import Qgis, QgsApplication, QgsProject, QgsVectorLayer

from .search import rank_entries
from .themes import apply_theme as apply_widget_theme, get_theme, theme_icon, custom_preview


LABELS = {"processing": "ARAÇ", "command": "KOMUT", "layer": "KATMAN", "snapshot": "GÖRÜNTÜ"}
ENTRY_ROLE = int(Qt.ItemDataRole.UserRole) + 1


class ElidedLabel(QLabel):
    """Keep accessible, full text while fitting unusually long layer names."""
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.setFont(self.font())
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())
        painter.drawText(self.rect(), self.alignment(), text)


def _symbol(painter, rect, category, color, identifier=""):
    """Theme-colored line art; no external icon font or host theme dependency."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(rect.x(), rect.y())
    painter.scale(rect.width() / 24.0, rect.height() / 24.0)
    painter.setPen(QPen(color, 1.6, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    leaf = str(identifier).rsplit(":", 1)[-1]
    if category == "processing" and leaf in ("buffer", "multiringconstantbuffer"):
        painter.drawEllipse(QRectF(7, 7, 10, 10))
        if leaf == "multiringconstantbuffer":
            painter.drawEllipse(QRectF(3, 3, 18, 18))
            painter.drawEllipse(QRectF(10, 10, 4, 4))
        else:
            painter.setPen(QPen(color, 1.6, Qt.PenStyle.DashLine))
            painter.drawEllipse(QRectF(2, 2, 20, 20))
    elif category in ("processing", "settings"):
        path = QPainterPath()
        for i in range(32):
            radius = 9.7 if i % 4 in (0, 1) else 7.5
            angle = math.pi * i / 16.0
            x, y = 12 + radius * math.cos(angle), 12 + radius * math.sin(angle)
            path.moveTo(x, y) if i == 0 else path.lineTo(x, y)
        path.closeSubpath()
        painter.drawPath(path)
        painter.drawEllipse(QRectF(8.8, 8.8, 6.4, 6.4))
    elif category == "layer":
        for y in (7, 12, 17):
            painter.drawLine(3, y, 12, y + 4)
            painter.drawLine(12, y + 4, 21, y)
        painter.drawLine(3, 7, 12, 3)
        painter.drawLine(12, 3, 21, 7)
    elif category == "snapshot":
        painter.drawRoundedRect(QRectF(3, 5, 18, 14), 2, 2)
        painter.drawEllipse(QRectF(6, 8, 3, 3))
        painter.drawLine(4, 17, 10, 12)
        painter.drawLine(10, 12, 14, 15)
        painter.drawLine(14, 15, 18, 11)
        painter.drawLine(18, 11, 21, 14)
    elif category == "search":
        painter.drawEllipse(QRectF(4, 3, 12, 12))
        painter.drawLine(14, 14, 21, 21)
    else:
        painter.drawLine(5, 6, 11, 12)
        painter.drawLine(11, 12, 5, 18)
        painter.drawLine(14, 18, 21, 18)
    painter.restore()


def _symbol_icon(theme, category, identifier=""):
    pixmap = QPixmap(32, 32)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    _symbol(painter, QRectF(3, 3, 26, 26), category,
            theme.color("muted" if category == "search" else "accent"), identifier)
    painter.end()
    return QIcon(pixmap)


class ResultDelegate(QStyledItemDelegate):
    """All row colors, sizes and typography come from the active Theme."""
    def __init__(self, palette):
        super().__init__(palette.list)
        self.palette = palette

    def sizeHint(self, option, index):
        if self.palette._compact:
            return QSize(self.palette._compact_cell_width(), 32)
        return QSize(300, self.palette.theme_spec.row_height)

    def paint(self, painter, option, index):
        entry = index.data(ENTRY_ROLE)
        if entry is None:
            return
        theme = self.palette.theme_spec
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(1, 1, -1, -1)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
        if self.palette._compact:
            rect = rect.adjusted(3, 2, -3, -2)
            painter.setBrush(theme.color("selection" if selected else "hover" if hovered else "surface"))
            painter.setPen(QPen(theme.color("accent" if selected else "border"), 1))
            painter.drawRoundedRect(rect, theme.radius, theme.radius)
            icon = QRectF(rect.x()+5, rect.center().y()-8, 16, 16)
            _symbol(painter, icon, entry.category, theme.color("accent" if enabled else "disabled"),
                    entry.payload if isinstance(entry.payload, str) else "")
            font = QFont(self.palette.font())
            font.setPixelSize(theme.row_subtitle_size + 1)
            painter.setFont(font)
            painter.setPen(theme.color("text" if enabled else "disabled"))
            short = painter.fontMetrics().elidedText(": " + entry.title, Qt.TextElideMode.ElideRight, max(1, int(rect.width()-27)))
            painter.drawText(QRectF(rect.x()+24, rect.y(), rect.width()-27, rect.height()),
                             Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, short)
            painter.restore()
            return
        if selected:
            gradient = QLinearGradient(rect.topLeft(), rect.topRight())
            gradient.setColorAt(0, theme.color("selection"))
            gradient.setColorAt(1, theme.color("selection_end"))
            painter.setBrush(gradient)
            painter.setPen(QPen(theme.color("border_focus"), 1) if theme.style_id != "graphite" else Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect, theme.radius, theme.radius)
            painter.setBrush(theme.color("accent"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(rect.x(), rect.y(), 3, rect.height()), min(3, theme.radius), min(3, theme.radius))
        elif hovered:
            painter.setBrush(theme.color("hover"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(rect, theme.radius, theme.radius)
        else:
            painter.setPen(QPen(theme.color("border"), 0.6))
            painter.drawLine(rect.bottomLeft(), rect.bottomRight())
        icon_size = theme.icon_size
        icon_box = QRectF(rect.x() + 13, rect.center().y() - icon_size / 2, icon_size, icon_size)
        if theme.style_id == "amber":
            painter.setBrush(theme.color("icon_background"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(icon_box, theme.radius, theme.radius)
        symbol_color = theme.color("accent" if selected and enabled or theme.style_id == "neon" and enabled else "text" if enabled else "disabled")
        _symbol(painter, icon_box.adjusted(4, 4, -4, -4), entry.category,
                symbol_color, entry.payload if isinstance(entry.payload, str) else "")
        left = icon_box.right() + 15
        right = rect.right() - 14
        if entry.key in self.palette.plugin.favorites:
            font = QFont(self.palette.font())
            font.setPixelSize(theme.row_title_size)
            painter.setFont(font)
            painter.setPen(theme.color("favorite" if enabled else "disabled"))
            painter.drawText(QRectF(right - 17, rect.y(), 18, rect.height()), Qt.AlignmentFlag.AlignCenter, "★")
            right -= 25
        kind_font = QFont(self.palette.font())
        kind_font.setPixelSize(theme.type_size)
        painter.setFont(kind_font)
        kind = LABELS.get(entry.category, "KOMUT")
        kind_width = painter.fontMetrics().horizontalAdvance(kind) + 15
        kind_rect = QRectF(right - kind_width, rect.center().y() - 11, kind_width, 22)
        if theme.style_id != "graphite":
            painter.setBrush(theme.color("badge_background"))
            painter.setPen(QPen(theme.color("border_focus" if selected else "border"), 1))
            painter.drawRoundedRect(kind_rect, theme.radius, theme.radius)
        painter.setPen(theme.color("accent" if selected and theme.style_id == "neon" else "muted" if enabled else "disabled"))
        painter.drawText(kind_rect, Qt.AlignmentFlag.AlignCenter, kind)
        title_font = QFont(self.palette.font())
        title_font.setPixelSize(theme.row_title_size)
        title_font.setWeight(theme.selected_weight if selected else theme.normal_weight)
        painter.setFont(title_font)
        painter.setPen(theme.color("text" if enabled else "disabled"))
        available = max(12, int(kind_rect.x() - left - 14))
        title = painter.fontMetrics().elidedText(entry.title, Qt.TextElideMode.ElideRight, available)
        title_rect = QRectF(left, rect.center().y() - 20, available, 25)
        painter.drawText(title_rect, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, title)
        subtitle_font = QFont(self.palette.font())
        subtitle_font.setPixelSize(theme.row_subtitle_size)
        painter.setFont(subtitle_font)
        painter.setPen(theme.color("muted" if enabled else "disabled"))
        subtitle = entry.subtitle or "QGIS"
        if not enabled:
            subtitle = "Şu an kullanılamıyor · " + subtitle
        subtitle = painter.fontMetrics().elidedText(subtitle, Qt.TextElideMode.ElideRight, available)
        painter.drawText(QRectF(left, rect.center().y() + 5, available, 18),
                         Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, subtitle)
        painter.restore()


class Palette(QDialog):
    def __init__(self, plugin):
        super().__init__(plugin.iface.mainWindow(), Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.plugin = plugin
        self.setObjectName("GeoConsolePalette")
        self.setWindowTitle("Geo Console")
        self.theme_spec = get_theme(getattr(plugin, "theme_id", "graphite"))
        self.resize(980, 570)
        self.setMinimumSize(520, 440)
        self.all_entries = []
        self.visible_entries = []
        self.category = "all"
        self.buttons = {}
        self.caption_editor = None
        self.message_dialog = None
        self.theme_selector = None
        self._rendered_query = None
        self._connections = []
        self._layer_connections = []
        self._context_layer = None
        self._layer_metadata = None
        self._detail_key = None
        self._drag_origin = None
        self._disposed = False
        self._compact = False
        self._position_ready = False
        self._position_timer = QTimer(self)
        self._position_timer.setSingleShot(True)
        self._position_timer.setInterval(250)
        self._position_timer.timeout.connect(self._save_compact_position)
        self._expanded_size = QSize(980, 570)
        self.theme_cards = {}
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(70)
        self.timer.timeout.connect(self.refresh_results)

        self.root_layout = QVBoxLayout(self)
        self.root_layout.setContentsMargins(1, 1, 1, 1)
        self.root_layout.setSpacing(0)
        self.header = QFrame()
        self.header.setObjectName("header")
        self.header.installEventFilter(self)
        self.header_layout = QHBoxLayout(self.header)
        self.header_layout.setSpacing(10)
        self.logo = QLabel()
        self.logo.setObjectName("logo")
        self.logo.installEventFilter(self)
        self.header_layout.addWidget(self.logo)
        divider = QFrame()
        divider.setObjectName("headerDivider")
        divider.setFrameShape(QFrame.Shape.VLine)
        self.header_layout.addWidget(divider)
        title_group = QVBoxLayout()
        title_group.setSpacing(0)
        title_line = QHBoxLayout()
        title_line.setSpacing(5)
        self.title_label = QLabel("Geo")
        self.title_label.setObjectName("title")
        self.title_label.installEventFilter(self)
        title_line.addWidget(self.title_label)
        self.title_accent = QLabel("Console")
        self.title_accent.setObjectName("titleAccent")
        self.title_accent.installEventFilter(self)
        title_line.addWidget(self.title_accent)
        title_line.addStretch()
        title_group.addLayout(title_line)
        self.caption_label = ElidedLabel()
        self.caption_label.setObjectName("headerSubtitle")
        self.caption_label.setAccessibleName("Geo Console alt yazısı")
        self.caption_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.caption_label.setMinimumWidth(32)
        self.caption_label.installEventFilter(self)
        title_group.addWidget(self.caption_label)
        self.header_layout.addLayout(title_group, 1)
        self.shortcut_label = QLabel("CTRL + SPACE")
        self.shortcut_label.setObjectName("shortcut")
        self.shortcut_label.setToolTip("QGIS kısayol ayarlarında değiştirilebilir")
        self.header_layout.addWidget(self.shortcut_label)
        self.caption_button = QToolButton()
        self.caption_button.setObjectName("captionSettingsButton")
        self.caption_button.setAccessibleName("Görünüm ve görünen yazı")
        self.caption_button.setToolTip("Tema ve görünen yazıyı değiştir")
        self.caption_button.clicked.connect(self.edit_caption)
        self.header_layout.addWidget(self.caption_button)
        self.help_button = QToolButton()
        self.help_button.setText("?")
        self.help_button.setObjectName("headerButton")
        self.help_button.setToolTip("Kullanım ve kısayollar")
        self.help_button.clicked.connect(self.show_help)
        self.header_layout.addWidget(self.help_button)
        self.compact_button = QToolButton()
        self.compact_button.setObjectName("headerButton")
        self.compact_button.setText("−")
        self.compact_button.setToolTip("Kompakt moda geç")
        self.compact_button.clicked.connect(self.toggle_compact)
        self.header_layout.addWidget(self.compact_button)
        close = QToolButton()
        close.setText("×")
        close.setObjectName("headerButton")
        close.setToolTip("Kapat · Esc / Ctrl+Space")
        close.clicked.connect(self.hide)
        self.header_layout.addWidget(close)
        self.root_layout.addWidget(self.header)

        self.main_content = QFrame()
        self.main_content.setObjectName("mainContent")
        self.content_layout = QHBoxLayout(self.main_content)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(0)
        self.left_column = QFrame()
        self.left_column.setObjectName("leftColumn")
        self.left_layout = QVBoxLayout(self.left_column)
        self.left_layout.setSpacing(10)
        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setPlaceholderText("Araç, komut, katman…  ör. tampon veya buffer")
        self.search.setClearButtonEnabled(True)
        self._search_action = self.search.addAction(_symbol_icon(self.theme_spec, "search"), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self._search_changed)
        self.left_layout.addWidget(self.search)
        self.filter_frame = QFrame()
        self.filter_frame.setObjectName("filterBar")
        self.filter_layout = QHBoxLayout(self.filter_frame)
        self.filter_layout.setContentsMargins(0, 0, 0, 0)
        self.filter_layout.setSpacing(4)
        for key, label in (("all", "Tümü"), ("processing", "Araçlar"), ("command", "Komutlar"),
                           ("layer", "Katmanlar"), ("snapshot", "Görüntüler"), ("favorites", "Favoriler")):
            button = QPushButton(label)
            button.setObjectName("filter")
            button.setCheckable(True)
            button.setChecked(key == "all")
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setToolTip({"all": "Tüm sonuçlar", "processing": "İşlem araçları · #",
                               "command": "QGIS ve stil komutları · >", "layer": "Proje katmanları · @",
                               "snapshot": "Harita görüntüsü kaydet ve kopyala", "favorites": "Favori sonuçlar · *"}[key])
            button.clicked.connect(lambda checked=False, category=key: self.set_category(category))
            self.buttons[key] = button
            button.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
            self.filter_layout.addWidget(button, 1)
        self.left_layout.addWidget(self.filter_frame)
        self.compact_result = ElidedLabel()
        self.compact_result.setObjectName("muted")
        self.left_layout.addWidget(self.compact_result)
        self.compact_result.hide()
        self.context_frame = QFrame()
        self.context_frame.setObjectName("context")
        context = QHBoxLayout(self.context_frame)
        context.setContentsMargins(1, 5, 1, 5)
        context.setSpacing(8)
        self.context_label = ElidedLabel()
        self.context_label.setObjectName("contextText")
        self.context_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.context_label.setMinimumWidth(40)
        context.addWidget(self.context_label, 1)
        self.selected_only = QCheckBox("Seçili objeler")
        self.selected_only.setToolTip("Seçili objeler yalnız destekleyen araçların kaynak girişine aktarılır.")
        self.selected_only.toggled.connect(self.update_star)
        context.addWidget(self.selected_only)
        self.left_layout.addWidget(self.context_frame)
        results_header = QHBoxLayout()
        self.section_label = QLabel("SONUÇLAR")
        self.section_label.setObjectName("section")
        results_header.addWidget(self.section_label)
        results_header.addStretch()
        self.count_label = QLabel()
        self.count_label.setObjectName("muted")
        results_header.addWidget(self.count_label)
        self.left_layout.addLayout(results_header)
        self.results_stack = QStackedWidget()
        self.results_stack.setObjectName("resultStack")
        self.results_stack.setMinimumHeight(88)
        self.list = QListWidget()
        self.list.setObjectName("results")
        self.list.setSpacing(1)
        self.list.setUniformItemSizes(True)
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setItemDelegate(ResultDelegate(self))
        self.list.viewport().installEventFilter(self)
        self.list.itemDoubleClicked.connect(self._double_clicked)
        self.list.currentRowChanged.connect(self.update_star)
        self.results_stack.addWidget(self.list)
        empty_frame = QFrame()
        empty_frame.setObjectName("emptyState")
        empty_layout = QVBoxLayout(empty_frame)
        empty_layout.setSpacing(7)
        empty_layout.addStretch()
        self.empty_symbol = QLabel("⌕")
        self.empty_symbol.setObjectName("emptySymbol")
        self.empty_symbol.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty_symbol)
        self.empty = QLabel("Sonuç bulunamadı")
        self.empty.setObjectName("emptyTitle")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        empty_layout.addWidget(self.empty)
        self.empty_detail = QLabel("Başka bir kelime dene veya filtreyi değiştir.")
        self.empty_detail.setObjectName("muted")
        self.empty_detail.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty_detail.setWordWrap(True)
        empty_layout.addWidget(self.empty_detail)
        empty_layout.addStretch()
        self.results_stack.addWidget(empty_frame)
        self.left_layout.addWidget(self.results_stack, 1)
        self.content_layout.addWidget(self.left_column, 1)

        self.sidebar = QFrame()
        self.sidebar.setObjectName("contextSidebar")
        self.sidebar_layout = QVBoxLayout(self.sidebar)
        self.sidebar_layout.setSpacing(12)
        self.sidebar_eyebrow = QLabel("AKTİF KATMAN")
        self.sidebar_eyebrow.setObjectName("sidebarEyebrow")
        self.sidebar_layout.addWidget(self.sidebar_eyebrow)
        layer_line = QHBoxLayout()
        self.layer_icon = QLabel()
        self.layer_icon.setObjectName("sidebarIcon")
        layer_line.addWidget(self.layer_icon)
        self.layer_name = ElidedLabel("Katman seçilmedi")
        self.layer_name.setObjectName("sidebarLayerName")
        self.layer_name.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.layer_name.setMinimumWidth(50)
        layer_line.addWidget(self.layer_name, 1)
        self.sidebar_layout.addLayout(layer_line)
        self.layer_details = QLabel()
        self.layer_details.setObjectName("sidebarMeta")
        self.layer_details.setWordWrap(True)
        self.sidebar_layout.addWidget(self.layer_details)
        self.layer_selection = QLabel()
        self.layer_selection.setObjectName("sidebarSelection")
        self.layer_selection.setWordWrap(True)
        self.sidebar_layout.addWidget(self.layer_selection)
        rule = QFrame()
        rule.setObjectName("sidebarRule")
        rule.setFrameShape(QFrame.Shape.HLine)
        self.sidebar_layout.addWidget(rule)
        self.detail_eyebrow = QLabel("SEÇİLİ SONUÇ")
        self.detail_eyebrow.setObjectName("sidebarEyebrow")
        self.sidebar_layout.addWidget(self.detail_eyebrow)
        self.detail_title = QLabel("Bir sonuç seç")
        self.detail_title.setObjectName("detailTitle")
        self.detail_title.setWordWrap(True)
        self.sidebar_layout.addWidget(self.detail_title)
        self.detail_kind = QLabel()
        self.detail_kind.setObjectName("detailKind")
        self.detail_kind.setWordWrap(True)
        self.sidebar_layout.addWidget(self.detail_kind)
        self.detail_help = QPlainTextEdit()
        self.detail_help.setObjectName("detailHelp")
        self.detail_help.setReadOnly(True)
        self.detail_help.setFrameShape(QFrame.Shape.NoFrame)
        self.detail_help.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.detail_help.setMinimumHeight(60)
        self.detail_help.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.sidebar_layout.addWidget(self.detail_help, 1)
        self.content_layout.addWidget(self.sidebar)
        self.compact_panel = QFrame()
        self.compact_panel.setObjectName("contextSidebar")
        compact_layout = QVBoxLayout(self.compact_panel)
        compact_layout.setContentsMargins(12, 7, 12, 7)
        self.compact_layer = ElidedLabel()
        self.compact_layer.setObjectName("muted")
        compact_layout.addWidget(self.compact_layer)
        self.compact_run = QPushButton("Aracı aç ↵")
        self.compact_run.setObjectName("runButton")
        self.compact_run.clicked.connect(self.run_current)
        compact_layout.addWidget(self.compact_run)
        compact_layout.addStretch()
        self.compact_panel.setFixedWidth(180)
        self.content_layout.addWidget(self.compact_panel)
        self.compact_panel.hide()
        self.root_layout.addWidget(self.main_content, 1)

        self.footer = QFrame()
        self.footer.setObjectName("footer")
        self.footer_layout = QHBoxLayout(self.footer)
        self.footer_layout.setSpacing(10)
        self.selection_hint = ElidedLabel("Bir sonuç seç")
        self.selection_hint.setObjectName("muted")
        self.selection_hint.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.selection_hint.setMinimumWidth(30)
        self.footer_layout.addWidget(self.selection_hint, 1)
        self.star = QToolButton()
        self.star.setObjectName("favoriteButton")
        self.star.setText("☆ Favoriye ekle")
        self.star.setToolTip("Favoriye ekle / çıkar · Ctrl+D")
        self.star.clicked.connect(self.toggle_favorite)
        self.footer_layout.addWidget(self.star)
        self.run_button = QPushButton("Aç  ↵")
        self.run_button.setObjectName("runButton")
        self.run_button.setDefault(False)
        self.run_button.setAutoDefault(False)
        self.run_button.setMinimumWidth(116)
        self.run_button.setToolTip("Seçili sonucu aç · Enter")
        self.run_button.clicked.connect(self.run_current)
        self.footer_layout.addWidget(self.run_button)
        self.root_layout.addWidget(self.footer)
        self.lower = QFrame()
        self.lower.setObjectName("footerHint")
        self.lower_layout = QHBoxLayout(self.lower)
        self.lower_layout.setContentsMargins(22, 0, 12, 8)
        hint = QLabel("↑↓ seç   ·   Enter aç   ·   Tab filtre   ·   Ctrl+D favori   ·   Esc kapat")
        hint.setObjectName("keyboardHint")
        self.lower_layout.addWidget(hint)
        self.lower_layout.addStretch()
        self.version_label = QLabel("4.5.0")
        self.version_label.setObjectName("version")
        self.lower_layout.addWidget(self.version_label)
        grip = QSizeGrip(self)
        grip.setFixedSize(13, 13)
        self.lower_layout.addWidget(grip)
        self.root_layout.addWidget(self.lower)

        for label in self.findChildren(QLabel):
            label.setTextFormat(Qt.TextFormat.PlainText)
        self.installEventFilter(self)
        for widget in self.findChildren(QLineEdit) + self.findChildren(QListWidget) + self.findChildren(QPushButton) + self.findChildren(QToolButton) + self.findChildren(QCheckBox):
            widget.installEventFilter(self)
        self._connect(getattr(plugin.iface, "currentLayerChanged", None), self._active_layer_changed)
        project = QgsProject.instance()
        self._connect(getattr(project, "layersAdded", None), self._catalog_changed)
        self._connect(getattr(project, "layersRemoved", None), self._catalog_changed)
        self._connect(getattr(project, "cleared", None), self._catalog_changed)
        self.refresh_caption()
        self.apply_theme(getattr(plugin, "theme_id", "graphite"))
        self.sync_context()
        self.update_star()

    def apply_theme(self, theme_id):
        """Restyle existing controls while preserving query, focus and selection."""
        if self._disposed or sip.isdeleted(self):
            return self.theme_spec
        self.theme_spec = apply_widget_theme(self, self.plugin.resolved_theme(theme_id))
        theme = self.theme_spec
        self.header_layout.setContentsMargins(theme.padding, theme.spacing // 2, theme.padding, theme.spacing // 2)
        self.header.setFixedHeight(theme.header_height)
        self.left_layout.setContentsMargins(theme.padding, theme.spacing, theme.padding, theme.spacing // 2)
        self.left_layout.setSpacing(max(6, theme.spacing // 2))
        self.sidebar_layout.setContentsMargins(theme.padding, theme.spacing + 4, theme.padding, theme.spacing)
        self.sidebar_layout.setSpacing(theme.spacing)
        self.sidebar.setFixedWidth(theme.sidebar_width)
        self.footer_layout.setContentsMargins(theme.padding, theme.spacing // 2, theme.padding, theme.spacing // 2)
        self.lower_layout.setContentsMargins(theme.padding, 0, theme.spacing // 2, theme.spacing // 2)
        self.search.setMinimumHeight(theme.input_height)
        self.logo.setPixmap(theme_icon(theme).pixmap(theme.icon_size + 14, theme.icon_size + 14))
        self.caption_button.setIcon(_symbol_icon(theme, "settings"))
        self.caption_button.setIconSize(QSize(theme.icon_size - 4, theme.icon_size - 4))
        self._search_action.setIcon(_symbol_icon(theme, "search"))
        self.layer_icon.setPixmap(_symbol_icon(theme, "layer").pixmap(theme.icon_size + 2, theme.icon_size + 2))
        for row in range(self.list.count()):
            self.list.item(row).setSizeHint(QSize(300, theme.row_height))
        self._update_compact_grid()
        self.list.doItemsLayout()
        self.list.viewport().update()
        if self.caption_editor is not None:
            apply_widget_theme(self.caption_editor, theme)
        if self.message_dialog is not None:
            apply_widget_theme(self.message_dialog, theme)
        if self.theme_selector is not None:
            self.theme_selector.blockSignals(True)
            self.theme_selector.setCurrentIndex(self.theme_selector.findData(theme.id))
            self.theme_selector.blockSignals(False)
            for key, card in self.theme_cards.items():
                card.setChecked(key == theme.id)
                if key == "custom":
                    card.setIcon(custom_preview(self.plugin.resolved_theme("custom"), self.plugin.custom_configured))
            if hasattr(self, "custom_controls"):
                self.custom_controls.setVisible(theme.id == "custom")
                self.custom_base_selector.blockSignals(True)
                self.custom_base_selector.setCurrentIndex(self.custom_base_selector.findData(self.plugin.custom_base))
                self.custom_base_selector.blockSignals(False)
                self.custom_color_button.setToolTip(self.plugin.custom_accent)
        self._update_sidebar_visibility()
        if self._compact:
            self._compact_metrics()
        self.update()

    def _compact_metrics(self):
        self.header.setFixedHeight(43)
        self.header_layout.setContentsMargins(10, 3, 10, 3)
        self.left_layout.setContentsMargins(12, 7, 12, 3)
        self.left_layout.setSpacing(3)
        self.search.setMinimumHeight(32)
        self.search.setMaximumHeight(36)
        self.logo.setPixmap(theme_icon(self.theme_spec).pixmap(27, 27))

    def toggle_compact(self):
        self.set_compact(not self._compact)

    def _compact_cell_width(self):
        return max(1, self.list.viewport().width() // 5)

    def _update_compact_grid(self):
        if self._disposed or not hasattr(self, "list"):
            return
        if self._compact:
            cell = QSize(self._compact_cell_width(), 32)
            self.list.setGridSize(cell)
            for row in range(self.list.count()):
                self.list.item(row).setSizeHint(cell)
            self.list.doItemsLayout()
            self.list.viewport().update()

    def set_compact(self, enabled, persist=True):
        enabled = bool(enabled)
        entering_compact = enabled and not self._compact
        position_ready = self._position_ready
        if not enabled and self._compact:
            self._save_compact_position()
        # Layout changes may move the window. Keep full-window coordinates out
        # of compact preferences until its own saved position is restored.
        self._position_timer.stop()
        self._position_ready = False
        if not enabled and not self._compact:
            self._expanded_size = self.size()
        if enabled and not self._compact:
            self._expanded_size = self.size()
        self._compact = enabled
        self.setProperty("compact", enabled)
        self.setMinimumSize(520, 145 if enabled else 440)
        self.setMaximumHeight(180 if enabled else 16777215)
        for widget in (self.section_label, self.count_label, self.context_frame, self.footer, self.lower):
            widget.setVisible(not enabled)
        self.results_stack.show()
        self.list.setViewMode(QListView.ViewMode.IconMode if enabled else QListView.ViewMode.ListMode)
        self.list.setFlow(QListView.Flow.LeftToRight if enabled else QListView.Flow.TopToBottom)
        self.list.setWrapping(enabled)
        self.list.setMovement(QListView.Movement.Static)
        self.list.setResizeMode(QListView.ResizeMode.Adjust)
        self.list.setSpacing(0 if enabled else 1)
        if not enabled:
            self.list.setGridSize(QSize())
        self.compact_result.hide()
        self.filter_frame.setVisible(not enabled)
        self.results_stack.setMinimumHeight(0 if enabled else 88)
        self.results_stack.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Ignored if enabled else QSizePolicy.Policy.Expanding)
        self.empty_symbol.setVisible(not enabled)
        self.empty_detail.setVisible(not enabled)
        self.compact_panel.setVisible(enabled)
        self.caption_label.setVisible(not enabled)
        self.compact_button.setText("□" if enabled else "−")
        self.compact_button.setToolTip("Tam pencereye dön" if enabled else "Kompakt moda geç")
        self.search.setMaximumHeight(16777215)
        self.apply_theme(self.plugin.theme_id)
        self.resize(max(680, min(self.width(), 980)), 165) if enabled else self.resize(self._expanded_size)
        if persist:
            self.plugin.set_compact_mode(enabled)
        if entering_compact and position_ready:
            saved = self.plugin.compact_position
            if saved is not None:
                self.move(*saved)
        self._constrain()
        self._position_ready = position_ready
        if entering_compact and position_ready:
            self._save_compact_position()
        self._update_compact_grid()
        self.sync_context()
        self.search.setFocus()

    def _update_sidebar_visibility(self):
        if not hasattr(self, "sidebar"):
            return
        self.sidebar.setVisible(not self._compact and self.theme_spec.sidebar and self.width() >= 820)
        self.shortcut_label.setVisible(self.width() >= 650)
        self.help_button.setVisible(self.width() >= 580)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_sidebar_visibility()
        if getattr(self, "_compact", False):
            self._update_compact_grid()

    def _save_compact_position(self):
        if not self._disposed and self._compact and self._position_ready:
            self.plugin.save_compact_position(self.x(), self.y())

    def moveEvent(self, event):
        super().moveEvent(event)
        if getattr(self, "_position_ready", False) and self._compact and self.isVisible():
            self._position_timer.start()

    def paintEvent(self, event):
        super().paintEvent(event)
        theme = getattr(self, "theme_spec", None)
        if theme is None or not theme.topography:
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(theme.color("contour"), 0.7))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        # Decorative contour lines are deliberately outside data content; they
        # do not depict or imply any geometry from the current project.
        for offset in range(0, 100, 15):
            path = QPainterPath()
            path.moveTo(self.width() * 0.40 + offset, 0)
            path.cubicTo(self.width() * 0.46 + offset, 65,
                         self.width() * 0.58 + offset, -25,
                         self.width() * 0.72 + offset, self.header.height())
            painter.drawPath(path)
            path = QPainterPath()
            path.moveTo(0, self.height() - 180 + offset)
            path.cubicTo(100, self.height() - 170 + offset,
                         60, self.height() - 100 + offset,
                         220, self.height() - 50 + offset)
            painter.drawPath(path)
        painter.end()

    def _layer_data_changed(self, *_):
        self._layer_metadata = None
        self._selection_changed()

    @staticmethod
    def _plain_help(value):
        value = str(value or "")[:20000]
        value = re.sub(r"(?is)<(script|style)\b[^>]*>.*?</\1>", "", value)
        value = re.sub(r"(?i)</?(p|br|li|div|h[1-6])\b[^>]*>", "\n", value)
        value = re.sub(r"<[^>]+>", "", value)
        value = unescape(value)
        return "\n\n".join(" ".join(line.split()) for line in value.splitlines() if line.strip())[:4000]

    def _sync_sidebar(self, layer, valid, count, name, entry):
        self.layer_name.setText(name)
        self.layer_name.setToolTip(name)
        if not valid:
            self.layer_details.setText("Projeden bir katman seç.")
            self.layer_selection.setText("Seçili obje yok")
            self._layer_metadata = None
        else:
            if self._layer_metadata is None:
                try:
                    geometry = {
                        Qgis.GeometryType.Point: "Nokta", Qgis.GeometryType.Line: "Çizgi",
                        Qgis.GeometryType.Polygon: "Çokgen", Qgis.GeometryType.Null: "Geometrisiz tablo",
                    }.get(layer.geometryType(), "Vektör") if isinstance(layer, QgsVectorLayer) else layer.type().name
                    crs = layer.crs().authid()
                    total = layer.featureCount() if isinstance(layer, QgsVectorLayer) else None
                    self._layer_metadata = (geometry, crs, total)
                except (RuntimeError, AttributeError):
                    self._layer_metadata = ("", "", None)
            geometry, crs, total = self._layer_metadata
            self.layer_details.setText(" · ".join(part for part in (geometry, crs) if part))
            self.layer_selection.setText(str(count) + " obje seçili" +
                                         (" / " + str(total) + " toplam" if total is not None and total >= 0 else ""))
        key = (entry.key, entry.title, entry.subtitle) if entry else None
        if key == self._detail_key:
            return
        self._detail_key = key
        self.detail_title.setText(entry.title if entry else "Bir sonuç seç")
        self.detail_title.setToolTip(entry.title if entry else "")
        self.detail_kind.setText((LABELS.get(entry.category, "KOMUT") + " · " + entry.subtitle) if entry else "")
        help_text = ""
        if entry and entry.category == "processing":
            algorithm = QgsApplication.processingRegistry().algorithmById(entry.payload)
            if algorithm is not None:
                try:
                    help_text = self._plain_help(algorithm.shortHelpString())
                except (RuntimeError, AttributeError):
                    pass
        if entry and not help_text:
            help_text = entry.subtitle
        self.detail_help.setPlainText(help_text)

    def _connect(self, signal, slot, layer=False):
        if signal is not None:
            try:
                signal.connect(slot)
                (self._layer_connections if layer else self._connections).append((signal, slot))
            except (AttributeError, RuntimeError, TypeError):
                pass

    @staticmethod
    def _disconnect(connections):
        for signal, slot in connections:
            try:
                signal.disconnect(slot)
            except (RuntimeError, TypeError):
                pass
        connections.clear()

    def dispose(self):
        self._position_timer.stop()
        self._save_compact_position()
        self._disposed = True
        self.timer.stop()
        for dialog in (self.caption_editor, self.message_dialog):
            if dialog is not None and not sip.isdeleted(dialog):
                dialog.reject()
        self._disconnect(self._layer_connections)
        self._disconnect(self._connections)
        self._context_layer = None

    def _active_layer_changed(self, *_):
        if self._disposed:
            return
        self.sync_context()
        if self.isVisible():
            self.all_entries = self.plugin.entries()
            self.refresh_results()

    def _catalog_changed(self, *_):
        if self._disposed:
            return
        self.sync_context()
        if self.isVisible():
            self.all_entries = self.plugin.entries()
            self.refresh_results()

    def _selection_changed(self, *_):
        if not self._disposed:
            self.sync_context()

    def sync_context(self):
        layer = self.plugin.iface.activeLayer()
        if layer is not self._context_layer:
            self._disconnect(self._layer_connections)
            self._context_layer = layer
            self._layer_metadata = None
            if layer is not None:
                self._connect(getattr(layer, "selectionChanged", None), self._selection_changed, layer=True)
                self._connect(getattr(layer, "nameChanged", None), self._selection_changed, layer=True)
                self._connect(getattr(layer, "featureAdded", None), self._layer_data_changed, layer=True)
                self._connect(getattr(layer, "featureDeleted", None), self._layer_data_changed, layer=True)
        try:
            valid = layer is not None and layer.isValid()
            count = layer.selectedFeatureCount() if valid and isinstance(layer, QgsVectorLayer) else 0
            name = layer.name() if valid else "Katman seçilmedi"
        except RuntimeError:
            valid, count, name = False, 0, "Katman seçilmedi"
        label = "Aktif katman: " + name if valid else name
        if count:
            label += "  ·  " + str(count) + " obje seçili"
        self.context_label.setText(label)
        self.context_label.setToolTip(label)
        entry = self.current_entry()
        supported = False
        reason = "Seçili objeler yalnız destekleyen araçların kaynak girişine aktarılır."
        support = getattr(self.plugin, "selection_support", None)
        if callable(support):
            try:
                supported, reason = support(entry)
            except (RuntimeError, AttributeError, TypeError):
                reason = "Bu sonuç için seçili obje aktarımı kullanılamıyor."
        if entry is not None and entry.category != "processing" and self.selected_only.isChecked():
            self.selected_only.blockSignals(True)
            self.selected_only.setChecked(False)
            self.selected_only.blockSignals(False)
        self.selected_only.setEnabled(bool(supported) or self.selected_only.isChecked())
        self.selected_only.setText("Seçili objeler (" + str(count) + ")" if count else "Seçili objeler")
        self.selected_only.setToolTip(str(reason))
        # Keep a checked selection request if the selection disappears. The
        # plugin revalidates it at execution instead of silently using all data.
        if entry is not None:
            unavailable_selection = entry.category == "processing" and self.selected_only.isChecked() and not supported
            self.run_button.setEnabled(self._entry_enabled(entry) and not unavailable_selection)
            if unavailable_selection:
                self.selection_hint.setText(str(reason))
                self.selection_hint.setToolTip(str(reason))
        self._sync_sidebar(layer, valid, count, name, entry)
        self.compact_layer.setText(name)
        self.compact_layer.setToolTip(label)
        self.compact_run.setEnabled(self.run_button.isEnabled())
        self.compact_run.setText(self.run_button.text())
        self.compact_result.setText((entry.title if entry else "Sonuç yok") + "  ·  ↑↓ seç  ·  Enter aç")
        self.compact_result.setToolTip(entry.title if entry else "")

    def _search_changed(self, *_):
        self.timer.start()

    def _screen_bounds(self, center=None):
        if center is None:
            center = self.frameGeometry().center()
        screen = QApplication.screenAt(center) or QApplication.primaryScreen()
        return screen.availableGeometry() if screen is not None else None

    def _constrain(self, center=None):
        bounds = self._screen_bounds(center)
        if bounds is None:
            return
        max_width = max(1, bounds.width() - 24)
        max_height = max(1, bounds.height() - 24)
        self.setMinimumSize(min(520, max_width), min(145 if self._compact else 440, max_height))
        self.setMaximumSize(max_width, min(180, max_height) if self._compact else max_height)
        if self.width() > max_width or self.height() > max_height:
            self.resize(min(self.width(), max_width), min(self.height(), max_height))
        if center is not None:
            x, y = center.x() - self.width() // 2, center.y() - self.height() // 2
        else:
            x, y = self.x(), self.y()
        self.move(max(bounds.left() + 12, min(x, bounds.right() - self.width() - 11)),
                  max(bounds.top() + 12, min(y, bounds.bottom() - self.height() - 11)))

    def open_palette(self):
        if self._disposed:
            return
        self._position_ready = False
        self.apply_theme(getattr(self.plugin, "theme_id", "graphite"))
        self.set_compact(self.plugin.compact_mode, persist=False)
        self.refresh_caption()
        self.all_entries = self.plugin.entries()
        action = self.plugin.action
        try:
            shortcut = action.shortcut().toString(QKeySequence.SequenceFormat.NativeText) if action else ""
        except RuntimeError:
            shortcut = ""
        self.shortcut_label.setText(shortcut.upper() or "KISAYOL ATANMADI")
        self.selected_only.setChecked(False)
        self.search.clear()
        self.refresh_results()
        self.sync_context()
        canvas = self.plugin.iface.mapCanvas()
        center = canvas.mapToGlobal(canvas.rect().center())
        saved = self.plugin.compact_position if self._compact else None
        if saved is not None:
            self.move(*saved)
            self._constrain()
        else:
            self._constrain(center)
        self.show()
        self.raise_()
        self.activateWindow()
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self._position_ready = True

    def set_category(self, category):
        if category not in self.buttons:
            return
        self.category = category
        text = self.search.text().lstrip()
        if text[:1] in ("@", "#", ">", "*"):
            # A clicked/keyboard filter is an explicit choice and should not be
            # silently overridden by the previous query's category prefix.
            self.search.setText(text[1:].lstrip())
        for key, button in self.buttons.items():
            button.setChecked(key == category)
        self.refresh_results()
        self.search.setFocus()

    def _query(self):
        query = self.search.text().strip()
        category = "all" if self._compact else self.category
        if query[:1] in ("@", "#", ">", "*"):
            category = {"@": "layer", "#": "processing", ">": "command", "*": "favorites"}[query[0]]
            query = query[1:].strip()
        return category, query

    def _entry_enabled(self, entry):
        available = getattr(self.plugin, "entry_available", None)
        if callable(available):
            try:
                return bool(available(entry)[0])
            except (AttributeError, RuntimeError, ReferenceError, TypeError):
                return False
        if not entry.key.startswith("action:"):
            return True
        try:
            return bool(entry.payload.isEnabled() and entry.payload.isVisible())
        except (AttributeError, RuntimeError, ReferenceError):
            return False

    def refresh_results(self):
        self.timer.stop()
        category, query = self._query()
        previous = self.current_entry()
        previous_key = previous.key if previous and self._rendered_query == (category, query) else None
        entries = self.all_entries
        if category == "favorites":
            entries = [entry for entry in entries if entry.key in self.plugin.favorites]
        elif category != "all":
            entries = [entry for entry in entries if entry.category == category]
        results = rank_entries(entries, query, sorted(self.plugin.favorites), self.plugin.recent)
        self.list.blockSignals(True)
        self.list.clear()
        self.visible_entries = results
        first_enabled = -1
        selected_row = -1
        for row, entry in enumerate(results):
            item = QListWidgetItem(entry.title)
            item.setData(ENTRY_ROLE, entry)
            item.setData(Qt.ItemDataRole.AccessibleDescriptionRole,
                         LABELS.get(entry.category, "KOMUT") + ": " + entry.subtitle)
            item.setToolTip(entry.title + "\n" + entry.subtitle)
            item.setSizeHint(QSize(300, self.theme_spec.row_height))
            enabled = self._entry_enabled(entry)
            if not enabled:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled & ~Qt.ItemFlag.ItemIsSelectable)
            elif first_enabled < 0:
                first_enabled = row
            if enabled and entry.key == previous_key:
                selected_row = row
            self.list.addItem(item)
        self._update_compact_grid()
        self.list.setCurrentRow(selected_row if selected_row >= 0 else first_enabled)
        self.list.blockSignals(False)
        if self.list.currentItem() is not None:
            self.list.scrollToItem(self.list.currentItem())
        self._rendered_query = (category, query)
        empty = not results
        self.results_stack.setCurrentIndex(1 if empty else 0)
        favorites_empty = category == "favorites" and not query and empty
        self.empty.setText("Favorilerin burada" if favorites_empty else "Sonuç bulunamadı")
        self.empty_symbol.setText("☆" if favorites_empty else "⌕")
        self.empty_detail.setText("Bir sonuç seçip ☆ Favoriye ekle veya Ctrl+D kullan." if favorites_empty
                                  else "Başka bir kelime dene veya filtreyi değiştir.")
        names = {"all": "SONUÇLAR", "processing": "ARAÇLAR", "command": "KOMUTLAR", "layer": "KATMANLAR",
                 "snapshot": "GÖRÜNTÜLER", "favorites": "FAVORİLER"}
        self.section_label.setText(names.get(category, "SONUÇLAR"))
        count = len(results)
        if not query and len(entries) > count:
            self.count_label.setText(str(count) + " / " + str(len(entries)) + " · arayarak daralt")
        elif query and count >= 80:
            self.count_label.setText("İlk " + str(count) + " sonuç · aramayı daralt")
        else:
            self.count_label.setText(str(count) + " sonuç")
        self.update_star()

    def current_entry(self):
        row = self.list.currentRow()
        if 0 <= row < len(self.visible_entries):
            return self.visible_entries[row]
        return None

    def update_star(self, *_):
        entry = self.current_entry()
        item = self.list.currentItem()
        enabled = bool(entry and item and item.flags() & Qt.ItemFlag.ItemIsEnabled and self._entry_enabled(entry))
        favorite = bool(entry and entry.key in self.plugin.favorites)
        self.star.setEnabled(bool(entry))
        self.star.setText("★ Favoriden çıkar" if favorite else "☆ Favoriye ekle")
        self.run_button.setEnabled(enabled)
        caption = {"processing": "Aracı aç", "command": "Komutu aç", "layer": "Katmanı seç", "snapshot": "Aç"}
        self.run_button.setText(caption.get(entry.category, "Aç") + "  ↵" if entry else "Aç  ↵")
        if entry is None:
            self.selection_hint.setText("Aramak için yazmaya başla" if not self.visible_entries else "Kullanılabilir sonuç yok")
        elif not enabled:
            self.selection_hint.setText("Bu sonuç şu an kullanılamıyor")
        elif entry.category == "processing":
            self.selection_hint.setText("Parametreler QGIS işlem penceresinde açılır")
        elif entry.category == "layer":
            self.selection_hint.setText("Bu katmanı aktif yap")
        else:
            self.selection_hint.setText(entry.subtitle or "Seçili sonucu aç")
        self.selection_hint.setToolTip(self.selection_hint.text())
        self.sync_context()

    def toggle_favorite(self):
        # Ctrl+D can arrive before the text-change debounce, like Enter.
        if self.timer.isActive():
            self.refresh_results()
        entry = self.current_entry()
        if entry is None:
            return
        if entry.key in self.plugin.favorites:
            self.plugin.favorites.remove(entry.key)
        else:
            self.plugin.favorites.add(entry.key)
        self.plugin.save_preferences()
        self.refresh_results()

    def run_current(self):
        previous = self.current_entry()
        intended_key = previous.key if previous and self._rendered_query == self._query() else None
        self.refresh_results()
        entry = self.current_entry()
        item = self.list.currentItem()
        # An entry becoming unavailable must not turn Enter into execution of
        # the next unrelated result. A newly typed query intentionally selects
        # its own first enabled result after the debounce is flushed.
        if intended_key and (entry is None or entry.key != intended_key):
            return
        if entry and item and item.flags() & Qt.ItemFlag.ItemIsEnabled and self._entry_enabled(entry):
            self.sync_context()
            if not self.run_button.isEnabled():
                return
            self.plugin.execute(entry, entry.category == "processing" and self.selected_only.isChecked())

    def _double_clicked(self, item):
        if item is not None:
            self.list.setCurrentItem(item)
            self.run_current()

    def _move_selection(self, step):
        if self.timer.isActive():
            self.refresh_results()
        row = self.list.currentRow()
        if row < 0:
            row = -1 if step > 0 else self.list.count()
        row += step
        while 0 <= row < self.list.count():
            if self.list.item(row).flags() & Qt.ItemFlag.ItemIsEnabled:
                self.list.setCurrentRow(row)
                break
            row += step
        if self.list.currentItem() is not None:
            self.list.scrollToItem(self.list.currentItem())

    @staticmethod
    def _is_ctrl_space(event):
        return event.key() == Qt.Key.Key_Space and bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)

    def eventFilter(self, watched, event):
        if hasattr(self, "list") and watched is self.list.viewport() and event.type() == QEvent.Type.Resize and self._compact:
            QTimer.singleShot(0, self._update_compact_grid)
        event_type = event.type()
        if event_type == QEvent.Type.ShortcutOverride:
            # Accepting override prevents a main-window shortcut from opening
            # the palette again after its own Ctrl+Space handler hides it.
            if self._is_ctrl_space(event) or event.key() == Qt.Key.Key_D and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                event.accept()
                return True
        if event_type == QEvent.Type.KeyPress:
            key = event.key()
            if key == Qt.Key.Key_Escape or self._is_ctrl_space(event):
                self.hide()
                return True
            if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
                self.run_current()
                return True
            if key in (Qt.Key.Key_Tab, Qt.Key.Key_Backtab):
                keys = list(self.buttons)
                step = -1 if key == Qt.Key.Key_Backtab or event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1
                self.set_category(keys[(keys.index(self.category) + step) % len(keys)])
                return True
            if key == Qt.Key.Key_D and event.modifiers() & Qt.KeyboardModifier.ControlModifier:
                self.toggle_favorite()
                return True
            if watched in (self.search, self.list) and key in (Qt.Key.Key_Up, Qt.Key.Key_Down):
                self._move_selection(1 if key == Qt.Key.Key_Down else -1)
                return True
        # Header labels route pointer events here as well as the header frame.
        if watched is self.header or isinstance(watched, QLabel) and watched.parent() is self.header:
            if event_type == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                self._drag_origin = event.globalPosition().toPoint() - self.frameGeometry().topLeft()
                return True
            if event_type == QEvent.Type.MouseMove and self._drag_origin is not None:
                self.move(event.globalPosition().toPoint() - self._drag_origin)
                self._constrain()
                return True
            if event_type == QEvent.Type.MouseButtonRelease:
                self._drag_origin = None
                return True
        return super().eventFilter(watched, event)

    def hideEvent(self, event):
        self._position_timer.stop()
        self._save_compact_position()
        self.timer.stop()
        self._drag_origin = None
        super().hideEvent(event)

    def _default_caption(self):
        return getattr(self.plugin, "DEFAULT_CAPTION", "QGIS için hızlı erişim")

    def refresh_caption(self):
        text = getattr(self.plugin, "caption", self._default_caption())
        text = text if isinstance(text, str) else self._default_caption()
        self.caption_label.setText(text)
        self.caption_label.setToolTip(text)

    def edit_caption(self):
        """Edit the subtitle without changing it until Save is pressed."""
        if self._disposed or sip.isdeleted(self):
            return
        dialog = QDialog(self)
        dialog.setObjectName("GeoConsoleCaptionEditor")
        dialog.setWindowTitle("Görünüm ve kişiselleştirme")
        dialog.setMinimumWidth(360)
        dialog.resize(620, 575)
        dialog.setFont(self.font())
        self.caption_editor = dialog
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)
        heading = QLabel("Geo Console'u kişiselleştir")
        heading.setObjectName("captionHeading")
        layout.addWidget(heading)
        theme_label = QLabel("Tema")
        theme_label.setObjectName("captionNote")
        layout.addWidget(theme_label)
        self.theme_selector = QComboBox()
        self.theme_selector.setObjectName("themeSelector")
        self.theme_selector.setAccessibleName("Görünüm teması")
        for identifier in ("amber", "neon", "graphite", "custom"):
            spec = self.plugin.resolved_theme(identifier)
            self.theme_selector.addItem(theme_icon(spec), spec.name, identifier)
        self.theme_selector.setCurrentIndex(self.theme_selector.findData(self.theme_spec.id))
        theme_label.setBuddy(self.theme_selector)
        self.theme_selector.hide()
        cards = QHBoxLayout()
        self.theme_cards = {}
        for identifier in ("amber", "neon", "graphite", "custom"):
            spec = self.plugin.resolved_theme(identifier)
            card = QToolButton()
            card.setObjectName("themeCard")
            card.setText(spec.name)
            image_id = self.plugin.custom_base if identifier == "custom" else identifier
            card.setIcon(custom_preview(spec, self.plugin.custom_configured) if identifier == "custom"
                         else QIcon(str(Path(__file__).parent / "previews" / (image_id + ".png"))))
            card.setIconSize(QSize(112, 66))
            card.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            card.setCheckable(True)
            card.setChecked(identifier == self.plugin.theme_id)
            card.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            card.setMinimumWidth(0)
            card.setToolTip(spec.description if identifier != "custom" else "Orijinalleri değiştirmeyen bağımsız renk ayarın")
            card.clicked.connect(lambda checked=False, key=identifier: self.theme_selector.setCurrentIndex(self.theme_selector.findData(key)))
            cards.addWidget(card, 1)
            self.theme_cards[identifier] = card
        layout.addLayout(cards)
        self.custom_controls = QFrame()
        custom_row = QHBoxLayout(self.custom_controls)
        custom_row.setContentsMargins(0, 0, 0, 0)
        self.custom_base_selector = QComboBox()
        self.custom_base_selector.setObjectName("themeSelector")
        for key in ("amber", "neon", "graphite"):
            self.custom_base_selector.addItem(get_theme(key).name, key)
        self.custom_base_selector.setCurrentIndex(self.custom_base_selector.findData(self.plugin.custom_base))
        custom_row.addWidget(QLabel("Temel:"))
        custom_row.addWidget(self.custom_base_selector, 1)
        self.custom_color_button = QPushButton("Renk seç…")
        self.custom_color_button.setObjectName("customColor")
        self.custom_color_button.setToolTip(self.plugin.custom_accent)
        custom_row.addWidget(self.custom_color_button)
        self.custom_controls.setVisible(self.plugin.theme_id == "custom")
        layout.addWidget(self.custom_controls)
        def change_base(index):
            self.plugin.set_custom_theme(self.custom_base_selector.itemData(index), self.plugin.custom_accent)
        def choose_color():
            from qgis.PyQt.QtGui import QColor
            selected = QColorDialog.getColor(QColor(self.plugin.custom_accent), dialog, "Özel tema vurgu rengi")
            if selected.isValid():
                self.plugin.set_custom_theme(self.plugin.custom_base, selected.name())
                self.custom_color_button.setToolTip(selected.name())
        self.custom_base_selector.currentIndexChanged.connect(change_base)
        self.custom_color_button.clicked.connect(choose_color)
        theme_note = QLabel("Tema seçimi hemen kaydedilir. Vazgeç yalnızca yazı değişikliğini iptal eder.")
        theme_note.setObjectName("captionNote")
        theme_note.setWordWrap(True)
        layout.addWidget(theme_note)
        label = QLabel("Başlığın altında görünen yazı")
        label.setObjectName("captionNote")
        layout.addWidget(label)
        editor = QLineEdit()
        editor.setObjectName("captionEdit")
        editor.setAccessibleName("Başlığın altında görünen yazı")
        editor.setText(getattr(self.plugin, "caption", self._default_caption()))
        editor.setMaxLength(80)
        label.setBuddy(editor)
        layout.addWidget(editor)
        preview_frame = QFrame()
        preview_frame.setObjectName("captionPreviewPanel")
        preview_layout = QVBoxLayout(preview_frame)
        preview_layout.setContentsMargins(12, 9, 12, 9)
        preview_layout.setSpacing(4)
        preview_title = QLabel("Geo Console")
        preview_title.setObjectName("captionPreviewTitle")
        preview_layout.addWidget(preview_title)
        preview = ElidedLabel()
        preview.setObjectName("captionPreview")
        preview.setAccessibleName("Alt yazı önizlemesi")
        preview.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        preview.setMinimumHeight(18)
        preview_layout.addWidget(preview)
        layout.addWidget(preview_frame)
        note = QLabel("En fazla 80 karakter. Boş bırakırsan varsayılan yazı geri gelir.\n"
                      "Kaydedilen yazı, bu QGIS profilinde her açılışta görünür.")
        note.setObjectName("captionNote")
        note.setWordWrap(True)
        layout.addWidget(note)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        restore = QPushButton("Varsayılanı getir")
        restore.setObjectName("captionRestore")
        restore.setAutoDefault(False)
        restore.clicked.connect(lambda: editor.setText(self._default_caption()))
        actions.addWidget(restore)
        actions.addStretch()
        cancel = QPushButton("Vazgeç")
        cancel.setObjectName("captionCancel")
        cancel.setAutoDefault(False)
        cancel.clicked.connect(dialog.reject)
        actions.addWidget(cancel)
        save = QPushButton("Kaydet")
        save.setObjectName("captionSave")
        save.setDefault(True)
        actions.addWidget(save)
        layout.addLayout(actions)

        def update_preview(text):
            caption = text.strip() or self._default_caption()
            preview.setText(caption)
            preview.setToolTip(caption)

        def save_caption():
            try:
                self.plugin.set_caption(editor.text())
            except (AttributeError, ValueError, TypeError, RuntimeError, OSError) as exc:
                self._show_message("Yazı kaydedilemedi", str(exc), dialog)
                return
            self.refresh_caption()
            dialog.accept()

        def choose_theme(index):
            identifier = self.theme_selector.itemData(index)
            try:
                self.plugin.set_theme(identifier)
            except (AttributeError, ValueError, TypeError, RuntimeError, OSError) as exc:
                self._show_message("Tema kaydedilemedi", str(exc), dialog)
                self.apply_theme(getattr(self.plugin, "theme_id", "graphite"))

        editor.textChanged.connect(update_preview)
        save.clicked.connect(save_caption)
        self.theme_selector.currentIndexChanged.connect(choose_theme)
        update_preview(editor.text())
        for item in dialog.findChildren(QLabel):
            item.setTextFormat(Qt.TextFormat.PlainText)
        apply_widget_theme(dialog, self.theme_spec)
        editor.selectAll()
        editor.setFocus()
        bounds = self._screen_bounds()
        if bounds is not None:
            dialog.setMaximumWidth(max(1, bounds.width() - 24))
            dialog.move(max(bounds.left() + 12, min(self.x() + (self.width() - dialog.width()) // 2,
                        bounds.right() - dialog.width() - 11)),
                        max(bounds.top() + 12, min(self.y() + (self.height() - dialog.height()) // 2,
                        bounds.bottom() - dialog.height() - 11)))
        dialog.exec()
        self.theme_selector = None
        self.theme_cards = {}
        self.caption_editor = None
        if not sip.isdeleted(dialog):
            dialog.deleteLater()
        if not self._disposed and not sip.isdeleted(self) and self.isVisible():
            self.search.setFocus()

    def _show_message(self, title, text, parent=None):
        if self._disposed or sip.isdeleted(self):
            return
        dialog = QMessageBox(parent or self)
        dialog.setObjectName("GeoConsoleHelp")
        dialog.setWindowTitle(title)
        dialog.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setText(text)
        dialog.setStandardButtons(QMessageBox.StandardButton.Ok)
        self.message_dialog = dialog
        apply_widget_theme(dialog, self.theme_spec)
        dialog.exec()
        self.message_dialog = None
        if not sip.isdeleted(dialog):
            dialog.deleteLater()

    def show_help(self):
        self._show_message("Geo Console 4.3.1 — kullanım",
            "Araçları, QGIS komutlarını ve proje katmanlarını tek yerden ara.\n\n"
            "Ctrl+Space: aç / kapat\nEnter: seçili sonucu aç\n↑↓: sonuçlar arasında gez\n"
            "Tab / Shift+Tab: filtre değiştir\nCtrl+D: favoriye ekle / çıkar\nEsc: kapat\n\n"
            "# araçlar · > komutlar · @ katmanlar · * favoriler\n"
            "Türkçe ve İngilizce arama: buffer / tampon, clip / kırp…\n\n"
            "Araçlar QGIS işlem penceresinde açılır. Uyumlu aktif katman girişe hazır gelir. "
            "Parametreleri kontrol ederek işlemi QGIS'te çalıştır. Seçili objeler seçeneği "
            "yalnız uyumlu kaynak girişlerinde etkinleşir.\n\n"
            "Görüntü sekmesinden PNG/JPEG kaydet veya panoya kopyala. .qml stil "
            "yükleme ve kaydetme komutlarını da arayabilirsin.\n\n"
            "Başlıktan sürükleyerek taşı, sağ alt köşeden boyutlandır.\n"
            "Başlıktaki ayar düğmesiyle Kehribar, Neon veya Grafit temasını seç. Tema seçimi hemen saklanır.\n"
            "Aynı pencereden alt yazıyı değiştir; Kaydet ile bu QGIS profilinde saklanır.\n"
            "Kısayol: QGIS → Ayarlar → Kısayolları yapılandır → Geo Console.")
