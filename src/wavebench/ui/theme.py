import os

import dearpygui.dearpygui as dpg

BASE_NODE_FONT_SIZE = 14

_current_zoom = 1.0

_FONT_PATHS = {
    "regular": [
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/TTF/DejaVuSans.ttf",
    ],
    "bold": [
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
    ],
    "extralight": [
        "/usr/share/fonts/dejavu-sans-fonts/DejaVuSans-ExtraLight.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-ExtraLight.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-ExtraLight.ttf",
    ],
}

NODE_PADDING = 8
PIN_RADIUS = 4

_font_cache: dict[str, dict[int, int | str]] = {}
_font_registry: int | str | None = None


def set_zoom(zoom):
    _current_zoom = zoom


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


def zoom_font(zoom, weight="regular"):
    global _font_registry

    size = max(6, min(48, round(BASE_NODE_FONT_SIZE * zoom)))
    font_cache = _font_cache.setdefault(weight, {})

    font = font_cache.get(size)
    if font is not None:
        return font

    path = next((p for p in _FONT_PATHS[weight] if os.path.exists(p)), None)
    if path is None:
        return None

    if _font_registry is None:
        _font_registry = dpg.add_font_registry()

    font = dpg.add_font(path, size, parent=_font_registry)

    font_cache[size] = font
    return font


def get_font(zoom=None, weight="regular"):
    return zoom_font(_current_zoom if zoom is None else zoom, weight)
