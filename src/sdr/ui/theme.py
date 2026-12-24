import dearpygui.dearpygui as dpg


def apply_scale(scale):
    dpg.set_global_font_scale(scale)
    with dpg.theme() as t, dpg.theme_component(dpg.mvAll):
        dpg.add_theme_style(dpg.mvStyleVar_FramePadding, 4 * scale, 3 * scale)
        dpg.add_theme_style(dpg.mvStyleVar_ItemSpacing, 8 * scale, 4 * scale)
        dpg.add_theme_style(
            dpg.mvNodeStyleVar_NodePadding,
            8 * scale,
            8 * scale,
            category=dpg.mvThemeCat_Nodes,
        )
        dpg.add_theme_style(
            dpg.mvNodeStyleVar_PinCircleRadius,
            4 * scale,
            category=dpg.mvThemeCat_Nodes,
        )
    dpg.bind_theme(t)
