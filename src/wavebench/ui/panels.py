import dearpygui.dearpygui as dpg

DIVIDER_WIDTH = 6
MIN_FRACTION = 0.1


class PanelManager:
    def __init__(self, window, base_item):
        self.window = window
        self.base_item = base_item
        self.panels = []
        self.horizontal_container = None
        self.column_slots = []
        self.dividers = []
        self.fractions = []
        self.row_dividers = []

        self._drag_divider = None
        self._drag_last_x = None
        self._drag_row = None
        self._drag_last_y = None

        with dpg.theme() as self._divider_theme:
            with dpg.theme_component(dpg.mvButton):
                dpg.add_theme_color(dpg.mvThemeCol_Button, (90, 90, 90))
                dpg.add_theme_color(dpg.mvThemeCol_ButtonHovered, (120, 120, 120))
                dpg.add_theme_color(dpg.mvThemeCol_ButtonActive, (150, 150, 150))

        with dpg.handler_registry():
            dpg.add_mouse_drag_handler(
                button=dpg.mvMouseButton_Left, threshold=0, callback=self._on_drag
            )

    def toggle(self, panel):
        if panel in self.panels:
            self.panels.remove(panel)
            panel.teardown()
        else:
            self.panels.append(panel)
        self._rebuild()

    def resize(self):
        self._apply_layout()

    def _rebuild(self):
        if self.horizontal_container is not None:
            dpg.move_item(self.base_item, parent=self.window)
            dpg.delete_item(self.horizontal_container)
            self.horizontal_container = None
            self.column_slots = []
            self.dividers = []
            self.row_dividers = []

        if not self.panels:
            return

        num_panel_columns = -(-len(self.panels) // 2)  # ceil(n / 2)
        n = num_panel_columns + 1
        self.fractions = [1 / n] * n

        self.horizontal_container = dpg.add_group(
            horizontal=True, horizontal_spacing=0, parent=self.window
        )

        base_slot = dpg.add_child_window(parent=self.horizontal_container)
        dpg.move_item(self.base_item, parent=base_slot)
        self.column_slots.append(base_slot)

        for col in range(num_panel_columns):
            self.dividers.append(self._add_divider(self.horizontal_container))
            column = dpg.add_child_window(parent=self.horizontal_container)
            self.column_slots.append(column)

            pair = self.panels[col * 2 : col * 2 + 2]
            if len(pair) == 1:
                pair[0].build(column)
            else:
                top_slot = dpg.add_child_window(parent=column, pos=[0, 0])
                row_divider = self._add_divider(column, vertical=True, pos=[0, 0])
                bottom_slot = dpg.add_child_window(parent=column, pos=[0, 0])
                pair[0].build(top_slot)
                pair[1].build(bottom_slot)
                self.row_dividers.append(
                    {
                        "handle": row_divider,
                        "column": column,
                        "slots": [top_slot, bottom_slot],
                        "fractions": [0.5, 0.5],
                    }
                )

        self._apply_layout()
        dpg.set_frame_callback(dpg.get_frame_count() + 2, callback=self._apply_layout)

    def _apply_layout(self):
        self._apply_widths()
        for row in self.row_dividers:
            self._apply_row_heights(row)

    def _add_divider(self, parent, vertical=False, pos=None):
        kwargs = {} if pos is None else {"pos": pos}
        handle = dpg.add_button(
            width=-1 if vertical else DIVIDER_WIDTH,
            height=DIVIDER_WIDTH if vertical else -1,
            parent=parent,
            **kwargs,
        )
        dpg.bind_item_theme(handle, self._divider_theme)
        return handle

    def _apply_widths(self):
        if not self.column_slots:
            return

        total = dpg.get_item_rect_size(self.window)[0]
        available = max(total - len(self.dividers) * DIVIDER_WIDTH, 0)
        for slot, frac in zip(self.column_slots, self.fractions):
            dpg.configure_item(slot, width=int(available * frac))

    def _apply_row_heights(self, row):
        total = dpg.get_item_rect_size(row["column"])[1]
        available = max(total - DIVIDER_WIDTH, 0)
        top_slot, bottom_slot = row["slots"]
        top_h = int(available * row["fractions"][0])
        bottom_h = available - top_h

        dpg.configure_item(top_slot, height=top_h)
        dpg.set_item_pos(top_slot, [0, 0])
        dpg.set_item_pos(row["handle"], [0, top_h])
        dpg.configure_item(bottom_slot, height=bottom_h)
        dpg.set_item_pos(bottom_slot, [0, top_h + DIVIDER_WIDTH])

    def _on_drag(self, sender, app_data):
        col_idx = next(
            (i for i, h in enumerate(self.dividers) if dpg.is_item_active(h)), None
        )
        if col_idx is not None:
            self._drag_row = None
            self._on_column_drag(col_idx)
            return

        row = next(
            (r for r in self.row_dividers if dpg.is_item_active(r["handle"])), None
        )
        if row is not None:
            self._drag_divider = None
            self._on_row_drag(row)
            return

        self._drag_divider = None
        self._drag_row = None

    def _on_column_drag(self, idx):
        x, _ = dpg.get_mouse_pos(local=False)

        if self._drag_divider != idx:
            self._drag_divider = idx
            self._drag_last_x = x
            return

        dx = x - self._drag_last_x
        self._drag_last_x = x

        total = dpg.get_item_rect_size(self.window)[0]
        if total <= 0 or dx == 0:
            return

        frac_delta = dx / total
        left, right = idx, idx + 1
        new_left = self.fractions[left] + frac_delta
        new_right = self.fractions[right] - frac_delta
        if new_left < MIN_FRACTION or new_right < MIN_FRACTION:
            return

        self.fractions[left] = new_left
        self.fractions[right] = new_right
        self._apply_widths()

    def _on_row_drag(self, row):
        _, y = dpg.get_mouse_pos(local=False)

        if self._drag_row is not row:
            self._drag_row = row
            self._drag_last_y = y
            return

        dy = y - self._drag_last_y
        self._drag_last_y = y

        total = dpg.get_item_rect_size(row["column"])[1]
        if total <= 0 or dy == 0:
            return

        frac_delta = dy / total
        top, bottom = row["fractions"]
        new_top = top + frac_delta
        new_bottom = bottom - frac_delta
        if new_top < MIN_FRACTION or new_bottom < MIN_FRACTION:
            return

        row["fractions"][0] = new_top
        row["fractions"][1] = new_bottom
        self._apply_row_heights(row)
