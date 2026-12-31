import dearpygui.dearpygui as dpg

from wavebench.node import ParamType
from wavebench.ui.theme import get_font


class EditNodePopup:
    def __init__(self, editor):
        self.editor = editor
        self.popups: dict[int | str, tuple[int | str, int | str]] = {}

    @property
    def zoom(self):
        return self.editor.zoom

    def _fill_edit_node_popup(self, content, node, ui):
        dpg.delete_item(content, children_only=True)
        with dpg.group(parent=content):
            with dpg.group(horizontal=True):
                t = dpg.add_text("Parameters")
                dpg.bind_item_font(t, get_font(zoom=self.zoom, weight="bold"))
                dpg.add_button(
                    label="+",
                    width=max(1, int(24 * self.zoom)),
                    user_data=(node, ui, "param"),
                    callback=self.on_node_param,
                )
            dpg.add_listbox(items=list(node.params.keys()), indent=5)

            with dpg.group(horizontal=True):
                t = dpg.add_text("Inputs")
                dpg.bind_item_font(t, get_font(zoom=self.zoom, weight="bold"))
                dpg.add_button(
                    label="+",
                    width=max(1, int(24 * self.zoom)),
                    user_data=(node, ui, "in"),
                    callback=self.on_node_param,
                )
            dpg.add_listbox(items=node.inputs, indent=5)

            with dpg.group(horizontal=True):
                t = dpg.add_text("Outputs")
                dpg.bind_item_font(t, get_font(zoom=self.zoom, weight="bold"))
                dpg.add_button(
                    label="+",
                    width=max(1, int(24 * self.zoom)),
                    user_data=(node, ui, "out"),
                    callback=self.on_node_param,
                )

            dpg.add_listbox(items=node.outputs, indent=5)

            if self.editor.func_registry is not None:
                with dpg.group(horizontal=True):
                    dpg.add_text("Func")
                    dpg.add_combo(
                        default_value=node.func_id if node.func_id else "",
                        items=list(self.editor.func_registry.keys()),
                        width=200,
                        user_data=(node, self.editor.func_registry),
                        callback=lambda s, a, u: u[0].update_func(a, u[1]),
                    )

            dpg.add_text("Settings")
            dpg.add_checkbox(
                label="Stateful",
                default_value=node.stateful,
                user_data=node,
                callback=lambda s, a, n: n.set_stateful(a),
            )

    def from_callback(self, sender, app_data, user_data):
        node, ui = user_data

        existing = self.popups.get(ui)
        if existing is not None:
            popup, _content = existing
            if dpg.does_item_exist(popup):
                dpg.delete_item(popup)
            self.popups.pop(ui)
            return

        with dpg.window(label="Edit Node", width=400) as popup:
            content = dpg.add_group()

        self._fill_edit_node_popup(content, node, ui)
        self.popups[ui] = (popup, content)

    def on_node_param(self, sender, app_data, user_data):
        node, ui, kind = user_data

        def add_param(sender, app_data, user_data):
            if kind == "param":
                name_id, param_type_id = user_data
                name, param_type = dpg.get_values([name_id, param_type_id])
                ptype = ParamType[param_type]
                default = {"Float": 0.0, "String": "", "Vector": (0.0, 0.0, 0.0)}[
                    param_type
                ]
                attrs = {
                    "value": default,
                    "type": ptype,
                    "width": 150,
                }
                node.params[name] = attrs
            else:
                (name_id,) = user_data
                name = dpg.get_value(name_id)
                (node.inputs if kind == "in" else node.outputs).append(name)
                self.editor._add_pin(node, ui, name, kind)

            existing = self.popups.get(ui)
            if existing is not None:
                edit_popup, content = existing
                self._fill_edit_node_popup(content, node, ui)

            dpg.delete_item(popup)

        pos = dpg.get_item_pos(sender)
        with dpg.window(
            label="Node Parameter", popup=True, autosize=True, pos=pos
        ) as popup:
            with dpg.group(horizontal=True):
                name = dpg.add_input_text(hint="Node Name", width=150)

            if kind == "param":
                with dpg.group(horizontal=True):
                    dpg.add_text("Node Type")
                    param_type = dpg.add_combo(
                        items=list(ParamType.__members__.keys()), width=120
                    )
                dpg.add_button(
                    label="Add", user_data=(name, param_type), callback=add_param
                )
            else:
                dpg.add_button(label="Add", user_data=(name,), callback=add_param)
