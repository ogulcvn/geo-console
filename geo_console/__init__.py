"""Geo Console: a local QGIS command palette."""


def classFactory(iface):
    from .plugin import GeoConsolePlugin
    return GeoConsolePlugin(iface)
