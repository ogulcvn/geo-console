"""Geo Console: native QGIS actions with validated inputs and atomic exports."""
import json
import os
from pathlib import Path
import tempfile
import xml.etree.ElementTree as ET

from qgis.PyQt import sip
from qgis.PyQt.QtCore import QIODevice, QSaveFile
from qgis.PyQt.QtGui import QAction, QImageWriter, QKeySequence, QShortcut
from qgis.PyQt.QtWidgets import QApplication, QFileDialog
from qgis.gui import QgsGui
from qgis.core import (
    Qgis, QgsApplication, QgsMapLayerStyle, QgsMessageLog, QgsProcessingContext,
    QgsProcessingFeatureSourceDefinition, QgsProcessingParameterFeatureSource,
    QgsProcessingParameterMapLayer, QgsProcessingParameterRasterLayer,
    QgsProcessingParameterVectorLayer, QgsProject, QgsSettings, QgsVectorLayer,
)

from .search import Entry, aliases_for
from .bilingual import bilingual_keywords, bilingual_labels
from .themes import DEFAULT_THEME, THEMES, get_theme, theme_icon, custom_theme

VERSION = "4.5.0"
DEFAULT_CAPTION = "QGIS için hızlı erişim"
LABELS = {"processing": "Araç", "command": "Komut", "layer": "Katman", "snapshot": "Görüntü"}
ACTION_ALIASES = {
    "mActionOpenTable": "öznitelik tablosu attribute table tablo",
    "mActionLayerProperties": "katman özellikleri layer properties",
    "mActionZoomToLayer": "katmana yaklaş zoom to layer",
    "mActionZoomToLayers": "katmanlara yaklaş zoom to layers",
    "mActionZoomToSelected": "seçilene yaklaş zoom to selected",
    "mActionZoomFullExtent": "tüm harita tam kapsam zoom full extent",
    "mActionSaveProject": "projeyi kaydet save project",
    "mActionOpenProject": "proje aç open project",
    "mActionOpenFieldCalc": "alan hesaplayıcı field calculator",
    "mActionToggleEditing": "düzenleme aç kapat toggle editing",
    "mActionDeselectAll": "seçimi kaldır deselect",
    "mActionSelectByExpression": "ifadeyle seç select by expression",
    "mActionAddOgrLayer": "vektör katman ekle vector",
    "mActionAddRasterLayer": "raster katman ekle",
    "mActionOptions": "ayarlar seçenekler settings options",
    "mActionManagePlugins": "eklenti yönetimi plugins",
    "mActionShowPythonDialog": "python konsolu console",
}


def plain_title(text):
    return text.replace("&&", "\0").replace("&", "").replace("\0", "&").split("\t")[0].strip()


def primary_input(algorithm, layer):
    """Return a compatible primary layer parameter, including geometry constraints."""
    if layer is None or sip.isdeleted(layer) or not layer.isValid():
        return None
    types = (QgsProcessingParameterFeatureSource, QgsProcessingParameterVectorLayer,
             QgsProcessingParameterRasterLayer, QgsProcessingParameterMapLayer)
    primary = algorithm.parameterDefinition("INPUT")
    candidates = [primary] if isinstance(primary, types) else [
        p for p in algorithm.parameterDefinitions() if isinstance(p, types) and not p.isDestination()
    ][:1]
    context = QgsProcessingContext()
    context.setProject(QgsProject.instance())
    for parameter in candidates:
        is_vector = isinstance(layer, QgsVectorLayer)
        if isinstance(parameter, (QgsProcessingParameterFeatureSource, QgsProcessingParameterVectorLayer)) and not is_vector:
            continue
        if isinstance(parameter, QgsProcessingParameterRasterLayer) and layer.type() != Qgis.LayerType.Raster:
            continue
        if hasattr(parameter, "dataTypes"):
            allowed = set(parameter.dataTypes())
            source = Qgis.ProcessingSourceType
            accepted = {source.MapLayer}
            if is_vector:
                accepted.add(source.Vector)
                geometry = {
                    Qgis.GeometryType.Point: source.VectorPoint,
                    Qgis.GeometryType.Line: source.VectorLine,
                    Qgis.GeometryType.Polygon: source.VectorPolygon,
                }.get(layer.geometryType())
                if geometry is not None:
                    accepted.update((source.VectorAnyGeometry, geometry))
            else:
                source_type = {
                    Qgis.LayerType.Raster: source.Raster, Qgis.LayerType.Mesh: source.Mesh,
                    Qgis.LayerType.PointCloud: source.PointCloud, Qgis.LayerType.VectorTile: source.VectorTile,
                    Qgis.LayerType.TiledScene: source.TiledScene, Qgis.LayerType.Annotation: source.Annotation,
                    Qgis.LayerType.Plugin: source.Plugin,
                }.get(layer.type())
                if source_type is not None:
                    accepted.add(source_type)
            if allowed and not allowed.intersection(accepted):
                continue
        if parameter.checkValueIsAcceptable(layer, context):
            return parameter
    return None


def initial_parameters(algorithm, layer, selected_only=False):
    parameter = primary_input(algorithm, layer)
    if selected_only:
        if (not isinstance(layer, QgsVectorLayer) or sip.isdeleted(layer) or not layer.isValid()
                or layer.selectedFeatureCount() == 0):
            raise ValueError("Seçim değişti. Önce katmanda işlenecek objeleri seç.")
        if not isinstance(parameter, QgsProcessingParameterFeatureSource):
            raise ValueError("Bu araç yalnız seçili objeleri giriş olarak desteklemiyor. Seçili objeleri ayrı bir katmana aktarabilirsin.")
        return {parameter.name(): QgsProcessingFeatureSourceDefinition(layer.id(), selectedFeaturesOnly=True)}
    return {parameter.name(): layer} if parameter is not None else {}


def output_path(path, selected_filter, kind="image"):
    """Preserve explicit supported extensions; derive omitted ones from the filter."""
    suffix = Path(path).suffix.lower()
    if kind == "style":
        if not suffix:
            return path + ".qml"
        if suffix != ".qml":
            raise ValueError("Stil dosyası için .qml uzantısı kullan.")
    else:
        if not suffix:
            return path + (".jpg" if selected_filter.startswith("JPEG") else ".png")
        if suffix not in (".png", ".jpg", ".jpeg"):
            raise ValueError("Görüntü için .png, .jpg veya .jpeg uzantısı kullan.")
    return path


def write_snapshot(path, image):
    """Write atomically so failed exports cannot damage an existing image."""
    if image.isNull():
        raise ValueError("Harita görüntüsü henüz hazır değil. Haritanın çizilmesini bekle.")
    destination = QSaveFile(path)
    if not destination.open(QIODevice.OpenModeFlag.WriteOnly):
        raise OSError("Görüntü kaydedilemedi: " + destination.errorString())
    fmt = b"png" if Path(path).suffix.lower() == ".png" else b"jpeg"
    writer = QImageWriter(destination, fmt)
    if fmt == b"jpeg":
        writer.setQuality(95)
    if not writer.write(image):
        destination.cancelWriting()
        raise OSError("Görüntü kaydedilemedi: " + writer.errorString())
    if not destination.commit():
        raise OSError("Görüntü kaydedilemedi: " + destination.errorString())


def validate_style(path):
    try:
        if ET.parse(path).getroot().tag != "qgis":
            raise ValueError("QGIS stil kökü bulunamadı.")
    except (ET.ParseError, ValueError) as exc:
        raise ValueError("Bu dosya geçerli bir QGIS .qml stili değil.") from exc


class GeoConsolePlugin:
    DEFAULT_CAPTION = DEFAULT_CAPTION

    def __init__(self, iface):
        self.iface = iface
        self.action = None
        self.dialog = None
        self.settings = QgsSettings()
        self.favorites = set(self._read_list("favorites", 500))
        self.recent = self._read_list("recent", 30)

    @property
    def theme_id(self):
        """Use the same profile-backed Qt settings store as existing preferences."""
        value = self.settings.value("GeoConsole/theme_id", DEFAULT_THEME)
        return "custom" if value == "custom" else get_theme(value).id

    @property
    def custom_base(self):
        return get_theme(self.settings.value("GeoConsole/custom_base", DEFAULT_THEME)).id

    @property
    def custom_accent(self):
        value = self.settings.value("GeoConsole/custom_accent", "#FFB52C")
        try:
            return custom_theme(self.custom_base, value).accent
        except (ValueError, TypeError):
            return "#FFB52C"

    def resolved_theme(self, theme_id=None):
        selected = self.theme_id if theme_id is None else theme_id
        return custom_theme(self.custom_base, self.custom_accent) if selected == "custom" else get_theme(selected)

    def set_custom_theme(self, base_id, accent):
        variant = custom_theme(base_id, accent)
        self.settings.setValue("GeoConsole/custom_base", base_id)
        self.settings.setValue("GeoConsole/custom_accent", variant.accent)
        self.settings.setValue("GeoConsole/custom_configured", True)
        return self.set_theme("custom")

    @property
    def custom_configured(self):
        return self.settings.value("GeoConsole/custom_configured", False, type=bool) or self.settings.contains("GeoConsole/custom_accent")

    @property
    def compact_position(self):
        try:
            value = json.loads(self.settings.value("GeoConsole/compact_position", "null"))
            if isinstance(value, list) and len(value) == 2 and all(type(n) is int and abs(n) <= 100000 for n in value):
                return tuple(value)
        except (ValueError, TypeError):
            pass
        return None

    def save_compact_position(self, x, y):
        self.settings.setValue("GeoConsole/compact_position", json.dumps([int(x), int(y)]))
        self.settings.sync()

    @property
    def compact_mode(self):
        return self.settings.value("GeoConsole/compact_mode", False, type=bool)

    def set_compact_mode(self, enabled):
        self.settings.setValue("GeoConsole/compact_mode", bool(enabled))
        self.settings.sync()

    def set_theme(self, theme_id):
        """Persist and apply immediately; caption Save/Cancel is independent."""
        if not isinstance(theme_id, str) or theme_id not in (*THEMES, "custom"):
            raise ValueError("Toprak, Neon, Modern veya Özel temalarından birini seç.")
        self.settings.setValue("GeoConsole/theme_id", theme_id)
        self.settings.sync()
        if self.action is not None and not sip.isdeleted(self.action):
            self.action.setIcon(theme_icon(self.resolved_theme(theme_id)))
        if self.dialog is not None and not sip.isdeleted(self.dialog):
            self.dialog.apply_theme(theme_id)
        return theme_id

    @property
    def caption(self):
        value = self.settings.value("GeoConsole/caption", DEFAULT_CAPTION)
        if not isinstance(value, str):
            return DEFAULT_CAPTION
        value = " ".join(value.split())
        return value if value and len(value) <= 80 else DEFAULT_CAPTION

    def set_caption(self, text):
        if not isinstance(text, str):
            raise ValueError("Görünen yazı bir metin olmalı.")
        value = " ".join(text.split()) or DEFAULT_CAPTION
        if len(value) > 80:
            raise ValueError("Görünen yazı en fazla 80 karakter olabilir.")
        self.settings.setValue("GeoConsole/caption", value)
        self.settings.sync()
        if self.dialog is not None:
            label = getattr(self.dialog, "caption_label", None)
            if label is not None:
                label.setText(value)
                label.setToolTip(value)
        return value

    def _read_list(self, name, limit):
        try:
            raw = self.settings.value("GeoConsole/" + name, "[]")
            if not isinstance(raw, str) or len(raw) > 256000:
                return []
            value = json.loads(raw)
            if not isinstance(value, list):
                return []
            # Old favorites referring to Processing menu aliases migrate to tool IDs.
            result = []
            for key in value:
                if not isinstance(key, str) or not key or len(key) > 2048:
                    continue
                for prefix in ("action:mProcessingUserMenu_", "action:mProcessingAlg_"):
                    if key.startswith(prefix):
                        key = "alg:" + key[len(prefix):]
                        break
                if key not in result:
                    result.append(key)
                if len(result) == limit:
                    break
            return result
        except (TypeError, ValueError):
            return []

    def save_preferences(self):
        self.settings.setValue("GeoConsole/favorites", json.dumps(sorted(self.favorites)[:500]))
        self.settings.setValue("GeoConsole/recent", json.dumps(self.recent[:30]))
        self.settings.sync()

    def initGui(self):
        if self.action is not None:
            return
        window = self.iface.mainWindow()
        self.action = QAction(theme_icon(self.resolved_theme()), "Geo Console", window)
        self.action.setObjectName("GeoConsole.TogglePalette")
        self.action.setToolTip("Geo Console — hızlı araç ve katman araması")
        self.action.triggered.connect(self.toggle)
        self.iface.addPluginToMenu("Geo Console", self.action)
        self.iface.addToolBarIcon(self.action)
        existing = [shortcut for other in window.findChildren(QAction) if other is not self.action for shortcut in other.shortcuts()]
        existing.extend(other.key() for other in window.findChildren(QShortcut))
        manager = QgsGui.shortcutsManager()
        shortcut = next((s for s in ("Ctrl+Space", "Ctrl+Alt+Space", "Ctrl+Shift+Space")
                         if QKeySequence(s) not in existing and manager.objectForSequence(QKeySequence(s)) is None), "")
        self.iface.registerMainWindowAction(self.action, shortcut)

    def unload(self):
        if self.dialog is not None:
            self.dialog.dispose()
            self.dialog.close()
            self.dialog.deleteLater()
            self.dialog = None
        if self.action is not None:
            self.iface.unregisterMainWindowAction(self.action)
            self.iface.removePluginMenu("Geo Console", self.action)
            self.iface.removeToolBarIcon(self.action)
            self.action.deleteLater()
            self.action = None

    def toggle(self):
        if self.dialog is None:
            from .palette import Palette
            self.dialog = Palette(self)
        if self.dialog.isVisible():
            self.dialog.hide()
        else:
            self.dialog.open_palette()

    def entries(self):
        results = []
        registered = set()
        for algorithm in QgsApplication.processingRegistry().algorithms():
            if algorithm.flags() & Qgis.ProcessingAlgorithmFlag.HideFromToolbox:
                continue
            registered.add(algorithm.id())
            provider = algorithm.provider()
            subtitle = " / ".join([provider.name() if provider else "Processing", algorithm.group()])
            results.append(Entry("alg:" + algorithm.id(), algorithm.displayName(), "processing", subtitle,
                                 " ".join(algorithm.tags()) + " " + algorithm.id() + " " +
                                 aliases_for(algorithm.id(), algorithm.displayName()) + " " +
                                 bilingual_keywords(algorithm.displayName(), algorithm.id()), algorithm.id(),
                                 aliases=bilingual_labels(algorithm.displayName(), algorithm.id())))
        seen_actions = set()
        used_keys = set()
        def visit(menu, trail, ancestors=()):
            if id(menu) in ancestors:
                return
            ancestors = ancestors + (id(menu),)
            for action in menu.actions():
                title = plain_title(action.text())
                if action.isSeparator() or not title or action is self.action or not action.isVisible():
                    continue
                if action.menu() is not None:
                    visit(action.menu(), trail + [title], ancestors)
                    continue
                identifier = action.objectName() or "/".join(trail + [title])
                identity = id(action)
                if identity in seen_actions:
                    continue
                seen_actions.add(identity)
                data = action.data()
                if isinstance(data, str) and data in registered:
                    continue
                if any(identifier.startswith(p) and identifier[len(p):] in registered
                       for p in ("mProcessingUserMenu_", "mProcessingAlg_")):
                    continue
                key = "action:" + identifier
                if key in used_keys:
                    key += "@" + "/".join(trail + [title])
                    base = key
                    suffix = 2
                    while key in used_keys:
                        key = base + "#" + str(suffix)
                        suffix += 1
                used_keys.add(key)
                shortcut = action.shortcut().toString(QKeySequence.SequenceFormat.NativeText)
                subtitle = " / ".join(trail) + ("  ·  " + shortcut if shortcut else "")
                results.append(Entry(key, title, "command", subtitle,
                                     identifier + " " + ACTION_ALIASES.get(identifier, "") + " " +
                                     bilingual_keywords(title, identifier), action,
                                     aliases=bilingual_labels(title, identifier)))
        for action in self.iface.mainWindow().menuBar().actions():
            if action.isVisible() and action.menu() is not None:
                visit(action.menu(), [plain_title(action.text())])
        for layer in QgsProject.instance().mapLayers().values():
            results.append(Entry("layer:" + layer.id(), layer.name(), "layer", "Aktif katman yap · " + layer.providerType(),
                                 "activate select switch to layer katman " + layer.name(), layer.id()))
        results.extend([
            Entry("custom:style_load", "Katman stilini yükle", "command", ".qml dosyasını aktif katmana uygula", "preset stil load named layer style yükle", "style_load"),
            Entry("custom:style_save", "Katman stilini kaydet", "command", "Aktif katmanın stilini .qml olarak sakla", "preset stil save named layer style kaydet", "style_save"),
            Entry("custom:snapshot", "Harita görüntüsünü kaydet", "snapshot", "Harita görünümünü PNG veya JPEG olarak kaydet", "snapshot ekran görüntüsü export save map as image png jpg", "snapshot"),
            Entry("custom:clipboard", "Harita görüntüsünü kopyala", "snapshot", "Harita görünümünü panoya kopyala", "snapshot clipboard pano copy map as image screenshot kopyala", "clipboard"),
        ])
        return results

    def entry_available(self, entry):
        if entry is None:
            return False, "Önce bir sonuç seç."
        if entry.category == "processing":
            if QgsApplication.processingRegistry().algorithmById(entry.payload) is None:
                return False, "Bu araç artık kullanılamıyor. Aramayı yeniden aç."
        elif entry.category == "layer":
            if QgsProject.instance().mapLayer(entry.payload) is None:
                return False, "Katman projeden kaldırılmış. Aramayı yeniden aç."
        elif entry.key.startswith("action:"):
            if sip.isdeleted(entry.payload):
                return False, "Bu komut kaldırılmış. Aramayı yeniden aç."
            if not entry.payload.isEnabled() or not entry.payload.isVisible():
                return False, "Bu komut şu an kullanılamıyor. Uygun katmanı veya aracı seç."
        elif entry.payload in ("style_load", "style_save"):
            layer = self.iface.activeLayer()
            if layer is None or sip.isdeleted(layer) or not layer.isValid():
                return False, "Önce geçerli bir katman seç."
        return True, ""

    def selection_support(self, entry):
        if entry is None or entry.category != "processing":
            return False, "Yalnız seçili objeler, destekleyen araçlarda kullanılabilir."
        layer = self.iface.activeLayer()
        if not isinstance(layer, QgsVectorLayer) or sip.isdeleted(layer) or not layer.isValid() or layer.selectedFeatureCount() == 0:
            return False, "Aktif vektör katmanında önce işlenecek objeleri seç."
        algorithm = QgsApplication.processingRegistry().algorithmById(entry.payload)
        if algorithm is None or not isinstance(primary_input(algorithm, layer), QgsProcessingParameterFeatureSource):
            return False, "Bu araç aktif katmanın seçili objelerini giriş olarak desteklemiyor."
        return True, str(layer.selectedFeatureCount()) + " seçili obje girişe hazır."

    def execute(self, entry, selected_only=False):
        if self.dialog:
            self.dialog.hide()
        try:
            available, reason = self.entry_available(entry)
            if not available:
                raise ValueError(reason)
            if entry.category == "processing":
                from qgis import processing
                algorithm = QgsApplication.processingRegistry().algorithmById(entry.payload)
                parameters = initial_parameters(algorithm, self.iface.activeLayer(), selected_only)
                processing.execAlgorithmDialog(entry.payload, parameters)
            elif entry.category == "layer":
                self.iface.setActiveLayer(QgsProject.instance().mapLayer(entry.payload))
            elif entry.key.startswith("custom:"):
                if not self._custom(entry.payload):
                    return False
            else:
                entry.payload.trigger()
            self.recent = ([entry.key] + [key for key in self.recent if key != entry.key])[:30]
            self.save_preferences()
            return True
        except Exception as exc:
            message = str(exc)
            if isinstance(exc, RuntimeError) and "deleted" in message.lower():
                message = "Katman veya komut kaldırılmış. Aramayı yeniden aç."
            QgsMessageLog.logMessage(message, "Geo Console", Qgis.MessageLevel.Warning)
            self.iface.messageBar().pushWarning("Geo Console", message)
            return False

    def _custom(self, name):
        parent = self.iface.mainWindow()
        if name == "clipboard":
            image = self.iface.mapCanvas().grab().toImage()
            if image.isNull():
                raise ValueError("Harita görüntüsü henüz hazır değil.")
            QApplication.clipboard().setImage(image)
            self.iface.messageBar().pushSuccess("Geo Console", "Harita görüntüsü panoya kopyalandı.")
        elif name == "snapshot":
            path, chosen = QFileDialog.getSaveFileName(parent, "Harita görüntüsünü kaydet", "harita", "PNG (*.png);;JPEG (*.jpg *.jpeg)")
            if not path:
                return False
            path = output_path(path, chosen)
            write_snapshot(path, self.iface.mapCanvas().grab().toImage())
            self.iface.messageBar().pushSuccess("Geo Console", "Harita görüntüsü kaydedildi.")
        elif name in ("style_load", "style_save"):
            layer = self.iface.activeLayer()
            if layer is None or sip.isdeleted(layer) or not layer.isValid():
                raise ValueError("Önce geçerli bir katman seç.")
            if name == "style_load":
                path, _ = QFileDialog.getOpenFileName(parent, "Katman stilini yükle", "", "QGIS stil (*.qml)")
                if not path:
                    return False
                validate_style(path)
                previous = QgsMapLayerStyle()
                previous.readFromLayer(layer)
                try:
                    message, success = layer.loadNamedStyle(path)
                    if not success:
                        raise ValueError(message or "Stil yüklenemedi.")
                except Exception:
                    previous.writeToLayer(layer)
                    layer.triggerRepaint()
                    raise
            else:
                path, chosen = QFileDialog.getSaveFileName(parent, "Katman stilini kaydet", "katman-stili.qml", "QGIS stil (*.qml)")
                if not path:
                    return False
                path = os.path.abspath(output_path(path, chosen, "style"))
                descriptor, temporary = tempfile.mkstemp(prefix=".geo_console_", suffix=".qml", dir=os.path.dirname(path))
                os.close(descriptor)
                try:
                    message, success = layer.saveNamedStyle(temporary)
                    if not success:
                        raise ValueError(message or "Stil kaydedilemedi.")
                    validate_style(temporary)
                    os.replace(temporary, path)
                finally:
                    if os.path.exists(temporary):
                        os.unlink(temporary)
            layer.triggerRepaint()
            self.iface.layerTreeView().refreshLayerSymbology(layer.id())
            self.iface.messageBar().pushSuccess("Geo Console", "Katman stili " + ("yüklendi." if name == "style_load" else "kaydedildi."))
        else:
            raise ValueError("Bu işlem tanınmıyor.")
        return True
