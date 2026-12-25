import os

import dearpygui.dearpygui as dpg

BASE_NODE_FONT_SIZE = 14

_FONT_PATHS = [
    "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/TTF/DejaVuSans.ttf",
]

NODE_PADDING = 8
PIN_RADIUS = 4

_font_cache: dict[int, int | str] = {}
_font_registry: int | str | None = None


def _add_node_style(scale):
    dpg.add_theme_style(
        dpg.mvNodeStyleVar_NodePadding,
        NODE_PADDING * scale,
        NODE_PADDING * scale,
        category=dpg.mvThemeCat_Nodes,
    )
    dpg.add_theme_style(
        dpg.mvNodeStyleVar_PinCircleRadius,
        PIN_RADIUS * scale,
        category=dpg.mvThemeCat_Nodes,
    )


def apply_scale(scale):
    dpg.set_global_font_scale(scale)
    with dpg.theme() as t, dpg.theme_component(dpg.mvAll):
        dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 4 * scale, 3 * scale)
        dpg.add_theme_style(dpg.mvStyleVar_ItemSpacing, 8 * scale, 4 * scale)
        _add_node_style(scale)
    dpg.bind_theme(t)


def node_zoom_theme(zoom):
    with dpg.theme() as t, dpg.theme_component(dpg.mvAll):
        _add_node_style(zoom)
    return t


def zoom_font(zoom):
    global _font_registry

    size = max(6, min(48, round(BASE_NODE_FONT_SIZE * zoom)))
    font = _font_cache.get(size)
    if font is not None:
        return font

    path = next((p for p in _FONT_PATHS if os.path.exists(p)), None)
    if path is None:
        return None

    if _font_registry is None:
        _font_registry = dpg.add_font_registry()

    font = dpg.add_font(path, size, parent=_font_registry)
    _font_cache[size] = font
    return font
