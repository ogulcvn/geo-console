"""Native Qt command palette, with keyboard and live layer context support."""
import os

from qgis.PyQt.QtCore import QEvent, QPoint, QRectF, QSize, Qt, QTimer
from qgis.PyQt.QtGui import QColor, QFont, QFontDatabase, QIcon, QKeySequence, QPainter, QPen, QPixmap
from qgis.PyQt.QtWidgets import (
    QApplication, QCheckBox, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QListWidgetItem, QMessageBox, QPushButton, QSizeGrip,
    QStackedWidget, QStyledItemDelegate, QStyle, QToolButton, QVBoxLayout, QSizePolicy,
)
from qgis.core import QgsProject, QgsVectorLayer

from .search import rank_entries


LABELS = {"processing": "ARAÇ", "command": "KOMUT", "layer": "KATMAN", "snapshot": "GÖRÜNTÜ"}
COLORS = {"processing": "#7ee5c9", "command": "#a7b9ef", "layer": "#e8c081", "snapshot": "#b8a2e6"}
ENTRY_ROLE = int(Qt.ItemDataRole.UserRole) + 1


class ElidedLabel(QLabel):
    """Keep accessible, full text while fitting unusually long layer names."""
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.setFont(self.font())
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())
        painter.drawText(self.rect(), self.alignment(), text)


def _symbol(painter, rect, category, color):
    """Draw category symbols without depending on theme or icon fonts."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.translate(rect.x(), rect.y())
    painter.scale(rect.width() / 24.0, rect.height() / 24.0)
    painter.setPen(QPen(QColor(color), 1.7, Qt.PenStyle.SolidLine,
                        Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    if category == "processing":
        painter.drawRoundedRect(QRectF(3, 3, 6, 6), 1.5, 1.5)
        painter.drawRoundedRect(QRectF(15, 3, 6, 6), 1.5, 1.5)
        painter.drawRoundedRect(QRectF(9, 15, 6, 6), 1.5, 1.5)
        painter.drawLine(6, 10, 6, 12)
        painter.drawLine(18, 10, 18, 12)
        painter.drawLine(6, 12, 18, 12)
        painter.drawLine(12, 12, 12, 15)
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


def _search_icon():
    pixmap = QPixmap(24, 24)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    _symbol(painter, QRectF(0, 0, 24, 24), "search", "#8aa3b5")
    painter.end()
    return QIcon(pixmap)


class ResultDelegate(QStyledItemDelegate):
    """Render title, source, type and favorite marker as distinct elements."""
    def __init__(self, palette):
        super().__init__(palette.list)
        self.palette = palette

    def sizeHint(self, option, index):
        return QSize(300, 64)

    def paint(self, painter, option, index):
        entry = index.data(ENTRY_ROLE)
        if entry is None:
            return
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(option.rect).adjusted(1, 1, -1, -2)
        selected = bool(option.state & QStyle.StateFlag.State_Selected)
        hovered = bool(option.state & QStyle.StateFlag.State_MouseOver)
        enabled = bool(option.state & QStyle.StateFlag.State_Enabled)
        painter.setBrush(QColor("#203c3c" if selected else "#1b2a38" if hovered else "#162432"))
        painter.setPen(QPen(QColor("#4cc6aa" if selected else "#263b4c" if hovered else "#203243"), 1))
        painter.drawRoundedRect(rect, 8, 8)
        if selected:
            painter.setBrush(QColor("#76e2c5"))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawRoundedRect(QRectF(rect.x() + 1, rect.y() + 16, 3, rect.height() - 32), 1.5, 1.5)
        icon_box = QRectF(rect.x() + 13, rect.y() + 13, 36, 36)
        painter.setBrush(QColor("#2b4949" if selected else "#213545"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(icon_box, 8, 8)
        accent = COLORS.get(entry.category, COLORS["command"]) if enabled else "#64788a"
        _symbol(painter, icon_box.adjusted(7, 7, -7, -7), entry.category, accent)

        text_left = rect.x() + 61
        favorite = entry.key in self.palette.plugin.favorites
        right = rect.right() - 13
        if favorite:
            star_font = QFont(self.palette.font())
            star_font.setPixelSize(17)
            painter.setFont(star_font)
            painter.setPen(QColor("#e9c681" if enabled else "#7b7f78"))
            painter.drawText(QRectF(right - 17, rect.y() + 10, 18, 23),
                             Qt.AlignmentFlag.AlignCenter, "★")
            right -= 26
        type_font = QFont(self.palette.font())
        type_font.setPixelSize(10)
        type_font.setWeight(QFont.Weight.DemiBold)
        painter.setFont(type_font)
        kind = LABELS.get(entry.category, "KOMUT")
        kind_width = painter.fontMetrics().horizontalAdvance(kind) + 14
        kind_rect = QRectF(right - kind_width, rect.y() + 12, kind_width, 20)
        painter.setBrush(QColor("#284443" if selected else "#223444"))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(kind_rect, 5, 5)
        painter.setPen(QColor(accent))
        painter.drawText(kind_rect, Qt.AlignmentFlag.AlignCenter, kind)

        title_font = QFont(self.palette.font())
        title_font.setPixelSize(14)
        title_font.setWeight(QFont.Weight.DemiBold if selected else QFont.Weight.Medium)
        painter.setFont(title_font)
        painter.setPen(QColor("#edf7f6" if enabled else "#74899b"))
        title_width = max(20, int(kind_rect.x() - text_left - 14))
        title = painter.fontMetrics().elidedText(entry.title, Qt.TextElideMode.ElideRight, title_width)
        painter.drawText(QRectF(text_left, rect.y() + 9, title_width, 23),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, title)
        sub_font = QFont(self.palette.font())
        sub_font.setPixelSize(11)
        painter.setFont(sub_font)
        painter.setPen(QColor("#b6cec9" if selected and enabled else "#8ba0b2" if enabled else "#687d8e"))
        subtitle = entry.subtitle or "QGIS"
        if not enabled:
            subtitle = "Şu an kullanılamıyor · " + subtitle
        sub_width = max(20, int(rect.right() - text_left - 13))
        subtitle = painter.fontMetrics().elidedText(subtitle, Qt.TextElideMode.ElideRight, sub_width)
        painter.drawText(QRectF(text_left, rect.y() + 34, sub_width, 18),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, subtitle)
        painter.restore()


class Palette(QDialog):
    def __init__(self, plugin):
        super().__init__(plugin.iface.mainWindow(), Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint)
        self.plugin = plugin
        self.setObjectName("GeoConsolePalette")
        self.setWindowTitle("Geo Console")
        font = QFontDatabase.systemFont(QFontDatabase.SystemFont.GeneralFont)
        font.setPixelSize(12)
        self.setFont(font)
        self.resize(748, 606)
        self.setMinimumSize(520, 440)
        self.all_entries = []
        self.visible_entries = []
        self.category = "all"
        self.buttons = {}
        self._rendered_query = None
        self._connections = []
        self._layer_connections = []
        self._context_layer = None
        self._drag_origin = None
        self._disposed = False
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(70)
        self.timer.timeout.connect(self.refresh_results)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 16, 20, 12)
        layout.setSpacing(10)
        self.header = QFrame()
        self.header.setObjectName("header")
        self.header.installEventFilter(self)
        header = QHBoxLayout(self.header)
        header.setContentsMargins(0, 0, 0, 0)
        header.setSpacing(8)
        logo = QLabel()
        logo.setPixmap(QIcon(os.path.join(os.path.dirname(__file__), "icon.svg")).pixmap(40, 40))
        logo.installEventFilter(self)
        header.addWidget(logo)
        title_group = QVBoxLayout()
        title_group.setSpacing(1)
        title = QLabel("Geo Console")
        title.setObjectName("title")
        title.installEventFilter(self)
        title_group.addWidget(title)
        self.caption_label = ElidedLabel()
        self.caption_label.setObjectName("headerSubtitle")
        self.caption_label.setTextFormat(Qt.TextFormat.PlainText)
        self.caption_label.setAccessibleName("Geo Console alt yazısı")
        self.caption_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.caption_label.setMinimumWidth(32)
        self.caption_label.installEventFilter(self)
        title_group.addWidget(self.caption_label)
        header.addLayout(title_group, 1)
        self.shortcut_label = QLabel("CTRL + SPACE")
        self.shortcut_label.setObjectName("shortcut")
        self.shortcut_label.setToolTip("QGIS kısayol ayarlarında değiştirilebilir")
        header.addWidget(self.shortcut_label)
        self.caption_button = QToolButton()
        self.caption_button.setText("⚙")
        self.caption_button.setObjectName("captionSettingsButton")
        self.caption_button.setAccessibleName("Görünen yazıyı değiştir")
        self.caption_button.setToolTip("Görünen yazıyı değiştir")
        self.caption_button.clicked.connect(self.edit_caption)
        header.addWidget(self.caption_button)
        self.help_button = QToolButton()
        self.help_button.setText("?")
        self.help_button.setObjectName("headerButton")
        self.help_button.setToolTip("Kullanım ve kısayollar")
        self.help_button.clicked.connect(self.show_help)
        header.addWidget(self.help_button)
        close = QToolButton()
        close.setText("×")
        close.setObjectName("headerButton")
        close.setToolTip("Kapat · Esc / Ctrl+Space")
        close.clicked.connect(self.hide)
        header.addWidget(close)
        layout.addWidget(self.header)

        self.search = QLineEdit()
        self.search.setObjectName("search")
        self.search.setMinimumHeight(46)
        self.search.setPlaceholderText("Araç, komut, katman…  ör. tampon veya buffer")
        self.search.setClearButtonEnabled(True)
        self.search.addAction(_search_icon(), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(self._search_changed)
        layout.addWidget(self.search)

        filters = QHBoxLayout()
        filters.setSpacing(5)
        for key, label in (("all", "Tümü"), ("processing", "Araçlar"), ("command", "Komutlar"),
                           ("layer", "Katmanlar"), ("snapshot", "Görüntüler"), ("favorites", "★ Favoriler")):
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
            filters.addWidget(button)
        filters.addStretch(1)
        layout.addLayout(filters)

        context_frame = QFrame()
        context_frame.setObjectName("context")
        context = QHBoxLayout(context_frame)
        context.setContentsMargins(12, 8, 12, 8)
        context.setSpacing(10)
        self.context_label = ElidedLabel()
        self.context_label.setObjectName("contextText")
        self.context_label.setMinimumWidth(40)
        context.addWidget(self.context_label, 1)
        self.selected_only = QCheckBox("Seçili objeler")
        self.selected_only.setToolTip("Seçili objeler yalnız destekleyen araçların kaynak girişine aktarılır.")
        self.selected_only.toggled.connect(self.update_star)
        context.addWidget(self.selected_only)
        layout.addWidget(context_frame)

        results_header = QHBoxLayout()
        results_header.setContentsMargins(2, 0, 2, 0)
        self.section_label = QLabel("SONUÇLAR")
        self.section_label.setObjectName("section")
        results_header.addWidget(self.section_label)
        results_header.addStretch()
        self.count_label = QLabel()
        self.count_label.setObjectName("muted")
        results_header.addWidget(self.count_label)
        layout.addLayout(results_header)

        self.results_stack = QStackedWidget()
        self.results_stack.setMinimumHeight(88)
        self.list = QListWidget()
        self.list.setObjectName("results")
        self.list.setSpacing(2)
        self.list.setUniformItemSizes(True)
        self.list.setMouseTracking(True)
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.list.setItemDelegate(ResultDelegate(self))
        self.list.itemDoubleClicked.connect(self._double_clicked)
        self.list.currentRowChanged.connect(self.update_star)
        self.results_stack.addWidget(self.list)
        empty_frame = QFrame()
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
        layout.addWidget(self.results_stack, 1)

        footer = QHBoxLayout()
        footer.setSpacing(8)
        self.selection_hint = ElidedLabel("Bir sonuç seç")
        self.selection_hint.setObjectName("muted")
        self.selection_hint.setMinimumWidth(30)
        footer.addWidget(self.selection_hint, 1)
        self.star = QToolButton()
        self.star.setObjectName("favoriteButton")
        self.star.setText("☆ Favoriye ekle")
        self.star.setToolTip("Favoriye ekle / çıkar · Ctrl+D")
        self.star.clicked.connect(self.toggle_favorite)
        footer.addWidget(self.star)
        self.run_button = QPushButton("Aç  ↵")
        self.run_button.setObjectName("runButton")
        self.run_button.setDefault(False)
        self.run_button.setAutoDefault(False)
        self.run_button.setMinimumWidth(116)
        self.run_button.setToolTip("Seçili sonucu aç · Enter")
        self.run_button.clicked.connect(self.run_current)
        footer.addWidget(self.run_button)
        layout.addLayout(footer)
        lower = QHBoxLayout()
        lower.setContentsMargins(2, 0, 0, 0)
        hint = QLabel("↑↓ seç   ·   Enter aç   ·   Tab filtre   ·   Ctrl+D favori   ·   Esc kapat")
        hint.setObjectName("keyboardHint")
        lower.addWidget(hint)
        lower.addStretch()
        version = QLabel("0.3.0")
        version.setObjectName("version")
        lower.addWidget(version)
        grip = QSizeGrip(self)
        grip.setFixedSize(13, 13)
        lower.addWidget(grip)
        layout.addLayout(lower)

        for label in self.findChildren(QLabel):
            label.setTextFormat(Qt.TextFormat.PlainText)

        self.setStyleSheet("""
            QDialog#GeoConsolePalette { background:#101d2b; border:1px solid #3a5263; border-radius:12px; }
            QLabel { color:#ddebf1; }
            QLabel#title { font-size:21px; font-weight:600; }
            QLabel#headerSubtitle { color:#8fa6b7; font-size:11px; }
            QLabel#shortcut { background:#203a3c; color:#90e5d0; border:1px solid #345653; border-radius:5px; padding:5px 8px; font-size:10px; font-weight:600; }
            QLineEdit#search { color:#f1f8fb; background:#1a2c3b; border:1px solid #395269; border-radius:8px; padding:6px 10px; font-size:15px; selection-background-color:#3c806f; }
            QLineEdit#search:focus { border-color:#69d7bc; background:#1b2e3d; }
            QPushButton#filter { color:#9db3c3; background:#182939; border:1px solid transparent; border-radius:6px; padding:6px 9px; font-size:11px; }
            QPushButton#filter:checked { color:#a6efdc; background:#264745; border-color:#3a7367; }
            QPushButton#filter:hover { color:#e5f6f3; border-color:#4d706f; }
            QFrame#context { background:#142737; border:1px solid #243e50; border-radius:7px; }
            QLabel#contextText { color:#a8bdcc; font-size:11px; }
            QCheckBox { color:#addacb; font-size:11px; spacing:6px; }
            QCheckBox:disabled { color:#698091; }
            QCheckBox::indicator { width:13px; height:13px; border:1px solid #536c7c; border-radius:3px; background:#1b3041; }
            QCheckBox::indicator:checked { background:#77d7ba; border-color:#77d7ba; image:none; }
            QCheckBox::indicator:disabled { border-color:#344c5f; background:#192b3b; }
            QLabel#section { color:#9fb5c4; font-size:10px; font-weight:600; }
            QLabel#muted { color:#8fa7b9; font-size:11px; }
            QListWidget#results { background:transparent; border:0; outline:0; }
            QListWidget#results::item { border:0; padding:0; background:transparent; }
            QListWidget#results::item:selected { background:transparent; }
            QStackedWidget { border:0; background:transparent; }
            QLabel#emptyTitle { color:#c1d4df; font-size:16px; font-weight:600; }
            QLabel#emptySymbol { color:#74cfb9; font-size:33px; }
            QToolButton#headerButton, QToolButton#captionSettingsButton { color:#99b2c4; background:transparent; border:1px solid transparent; border-radius:6px; padding:3px; min-width:18px; font-size:17px; }
            QToolButton#headerButton:hover, QToolButton#captionSettingsButton:hover { color:#e5f7f1; background:#263d48; border-color:#3a5865; }
            QToolButton#favoriteButton { color:#b7c9d4; background:#1c3142; border:1px solid #365166; border-radius:6px; padding:8px 12px; font-size:11px; }
            QToolButton#favoriteButton:hover { color:#e8ce94; background:#314341; border-color:#64765a; }
            QToolButton#favoriteButton:disabled { color:#647d8e; background:#172a3a; border-color:#253d50; }
            QPushButton#runButton { color:#09271f; background:#86e0c4; border:1px solid #9fecda; border-radius:6px; padding:8px 12px; font-size:12px; font-weight:600; }
            QPushButton#runButton:hover { background:#a4ebd6; }
            QPushButton#runButton:pressed { background:#65c6a8; }
            QPushButton#runButton:disabled { color:#748d9b; background:#263f4e; border-color:#344f60; }
            QLabel#keyboardHint, QLabel#version { color:#657f94; font-size:10px; }
            QScrollBar:vertical { width:7px; background:transparent; margin:2px 0; }
            QScrollBar::handle:vertical { background:#3b5769; border-radius:3px; min-height:26px; }
            QScrollBar::handle:vertical:hover { background:#5e847f; }
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height:0; }
            QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background:transparent; }
        """)
        # Install the keyboard filter on every interactive child, including Qt's
        # private clear button, so shortcuts work regardless of click focus.
        self.installEventFilter(self)
        for widget in self.findChildren(QLineEdit) + self.findChildren(QListWidget) + self.findChildren(QPushButton) + self.findChildren(QToolButton) + self.findChildren(QCheckBox):
            widget.installEventFilter(self)
        self._connect(getattr(plugin.iface, "currentLayerChanged", None), self._active_layer_changed)
        project = QgsProject.instance()
        self._connect(getattr(project, "layersAdded", None), self._catalog_changed)
        self._connect(getattr(project, "layersRemoved", None), self._catalog_changed)
        self._connect(getattr(project, "cleared", None), self._catalog_changed)
        self.refresh_caption()
        self.sync_context()
        self.update_star()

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
        self._disposed = True
        self.timer.stop()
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
            if layer is not None:
                self._connect(getattr(layer, "selectionChanged", None), self._selection_changed, layer=True)
                self._connect(getattr(layer, "nameChanged", None), self._selection_changed, layer=True)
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
        self.setMinimumSize(min(520, max_width), min(440, max_height))
        self.setMaximumSize(max_width, max_height)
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
        self._constrain(center)
        self.show()
        self.raise_()
        self.activateWindow()
        self.search.setFocus(Qt.FocusReason.ShortcutFocusReason)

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
        category = self.category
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
            item.setSizeHint(QSize(300, 64))
            enabled = self._entry_enabled(entry)
            if not enabled:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled & ~Qt.ItemFlag.ItemIsSelectable)
            elif first_enabled < 0:
                first_enabled = row
            if enabled and entry.key == previous_key:
                selected_row = row
            self.list.addItem(item)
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
        dialog = QDialog(self)
        dialog.setObjectName("GeoConsoleCaptionEditor")
        dialog.setWindowTitle("Görünen yazıyı değiştir")
        dialog.setMinimumWidth(360)
        dialog.resize(460, 276)
        dialog.setFont(self.font())
        self.caption_editor = dialog
        layout = QVBoxLayout(dialog)
        layout.setContentsMargins(22, 20, 22, 18)
        layout.setSpacing(12)
        heading = QLabel("Geo Console'u kişiselleştir")
        heading.setObjectName("captionHeading")
        layout.addWidget(heading)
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
                QMessageBox.warning(dialog, "Yazı kaydedilemedi", str(exc))
                return
            self.refresh_caption()
            dialog.accept()

        editor.textChanged.connect(update_preview)
        save.clicked.connect(save_caption)
        update_preview(editor.text())
        for item in dialog.findChildren(QLabel):
            item.setTextFormat(Qt.TextFormat.PlainText)
        dialog.setStyleSheet("""
            QDialog#GeoConsoleCaptionEditor { background:#101d2b; }
            QLabel#captionHeading { color:#e1efef; font-size:17px; font-weight:600; }
            QLabel#captionNote { color:#91aabd; font-size:11px; }
            QLineEdit#captionEdit { color:#eef8f5; background:#1a2c3b; border:1px solid #395269; border-radius:7px; padding:9px; font-size:13px; selection-background-color:#3c806f; }
            QLineEdit#captionEdit:focus { border-color:#69d7bc; }
            QFrame#captionPreviewPanel { background:#18303c; border:1px solid #345552; border-radius:7px; }
            QLabel#captionPreviewTitle { color:#e1efef; font-size:15px; font-weight:600; }
            QLabel#captionPreview { color:#a5cabb; font-size:11px; }
            QPushButton { color:#b7c9d4; background:#1c3142; border:1px solid #365166; border-radius:6px; padding:8px 11px; font-size:11px; }
            QPushButton:hover { color:#e1efef; border-color:#6c958e; }
            QPushButton#captionSave { color:#09271f; background:#86e0c4; border-color:#9fecda; font-weight:600; }
            QPushButton#captionSave:hover { background:#a4ebd6; }
        """)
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
        self.caption_editor = None
        dialog.deleteLater()
        if self.isVisible():
            self.search.setFocus()

    def show_help(self):
        QMessageBox.information(self, "Geo Console 0.3.0 — kullanım",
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
            "Başlıktaki ⚙ düğmesiyle alt yazıyı değiştir; Kaydet ile bu QGIS profilinde saklanır.\n"
            "Kısayol: QGIS → Ayarlar → Kısayolları yapılandır → Geo Console.")
