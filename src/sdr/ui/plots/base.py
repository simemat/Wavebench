import dearpygui.dearpygui as dpg

from sdr.storage import DataStorage


class Plot:
    COMPONENT_LABELS: list[str] = []

    def __init__(self, store: DataStorage, view, container):
        self.store = store
        self.view = view
        self.container = container
        self.components: dict[str, int | str] = dict()
        self.entries: dict[str, tuple] = dict()

    def create(self, sender=None, app_data=None, user_data=None):
        raise NotImplementedError()

    def update(self):
        """Refresh already-created plots of this type. No-op unless overridden."""

    def _close_popup(self):
        if self.view.popup is not None:
            dpg.delete_item(self.view.popup)
            self.view.popup = None

    def _register(self, key, plot_id):
        self.view.plot_series[key] = plot_id
        dpg.configure_item(self.container, rows=len(self.view.plot_series))

    def _component_select_popup(self, popup, keys=None):
        components = self.COMPONENT_LABELS
        res: dict[str, int | str | None] = {k: None for k in components}

        if keys is None:
            keys = list(self.store.store.keys())
            keys.sort(key=lambda x: int(x.split("_")[0]))

        for c in components:
            dpg.add_text(f"{c} component", parent=popup)

            res[c] = dpg.add_listbox(items=keys, num_items=5, parent=popup)
        dpg.add_button(label="Create", callback=self.create, parent=popup)
        print(res)

        self.components = res
