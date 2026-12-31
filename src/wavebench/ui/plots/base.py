import dearpygui.dearpygui as dpg

from wavebench.storage import DataStorage


class Plot:
    COMPONENT_LABELS: list[str] = []

    def __init__(self, store: DataStorage, view, container):
        self.store = store
        self.view = view
        self.container = container
        self.component_search = dict()
        self.components: dict[str, int | str] = dict()
        # keyed by the dpg plot's own id, never by a derived string
        self.entries: dict[int, object] = dict()

    def create(self, sender=None, app_data=None, user_data=None):
        raise NotImplementedError()

    def update(self):
        """Refresh already-created plots of this type. No-op unless overridden."""

    def destroy(self, plot_id):
        """Remove one plot instance. Subclasses override to free extra resources."""
        self.entries.pop(plot_id, None)
        if dpg.does_item_exist(plot_id):
            dpg.delete_item(plot_id)

    def _close_popup(self):
        if self.view.popup is not None:
            dpg.delete_item(self.view.popup)
            self.view.popup = None

    def _register(self, plot_id, params):
        self.entries[plot_id] = params
        self.view.plot_series[plot_id] = self
        dpg.configure_item(self.container, rows=len(self.view.plot_series))
        with dpg.popup(plot_id, mousebutton=dpg.mvMouseButton_Right):
            dpg.add_button(
                label="Remove", callback=lambda: self.view.remove_plot(plot_id)
            )

    def _component_select_popup(self, popup, keys=None):
        components = self.COMPONENT_LABELS
        res: dict[str, int | str | None] = {k: None for k in components}

        if keys is None:
            keys = list(self.store.store.keys())
            keys.sort(key=lambda x: int(x.split("_")[0]))

        for c in components:
            res[c] = dpg.add_listbox(items=keys, num_items=8, parent=popup)
            dpg.add_input_text(
                hint="Search...",
                user_data=res[c],
                callback=lambda _, text, combo: dpg.configure_item(
                    combo, items=[k for k in keys if text.lower() in k.lower()]
                ),
                parent=popup,
            )
            dpg.add_text(f"{c} component", parent=popup)
        dpg.add_button(
            label="Create",
            callback=self.create,
            parent=popup,
            user_data=self.store.pattern_registry,
        )

        self.components = res
