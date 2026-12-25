import dearpygui.dearpygui as dpg

from sdr.storage import DataStorage
from sdr.ui.plots.base import Plot
from sdr.ui.plots.constellation import ConstellationPlot
from sdr.ui.plots.polar import PolarPlot
from sdr.ui.plots.spectrum import SpectrumPlot
from sdr.ui.plots.waterfall import WaterfallPlot

CHART_TYPES: dict[str, type[Plot]] = {
    "waterfall": WaterfallPlot,
    "constellation": ConstellationPlot,
    "spectrum": SpectrumPlot,
    "polar": PolarPlot,
}


class GraphView:
    def __init__(self, graph_data: DataStorage, window):
        self.plots = None
        self.store = graph_data
        self.plot_series: dict[str, str | int] = dict()
        self.group = None
        self.window = window
        self.popup = None
        self.cbar = None
        self.chart_plots: dict[str, Plot] = dict()

    def update_data(self):
        if self.store is None:
            return

        waterfall = self.chart_plots.get("waterfall")
        if waterfall is not None:
            waterfall.update()

        for key in self.plot_series:
            if waterfall is not None and key in waterfall.entries:
                continue

            series = self.store.store.get(key)
            if series is None:
                continue
            dpg.set_value(f"series_{key}", [series.x.get(), series.y.get()])

    def build(self, parent):
        self.group = dpg.add_child_window(
            width=-1, height=-1, menubar=True, parent=parent
        )

        if self.store is None:
            dpg.add_text(label="Run simulator first to plot data", parent=self.group)
            return

        keys = list(self.store.store.keys())
        keys.sort(key=lambda x: int(x.split("_")[0]))

        with dpg.menu_bar(parent=self.group):
            with dpg.menu(label="Series", tag="series_menu"):
                for key in keys:
                    dpg.add_menu_item(
                        label=str(key),
                        check=True,
                        default_value=key in list(self.plot_series.keys()),
                        user_data=key,
                        callback=self.on_plot_data_select,
                    )
            with dpg.menu(label="Chart", tag="chart_menu"):
                for key in CHART_TYPES:
                    dpg.add_menu_item(
                        label=str(key),
                        default_value=False,
                        user_data=key,
                        callback=self.on_chart_type_select,
                    )

        with dpg.group(horizontal=True, parent=self.group):
            self.cbar = dpg.add_colormap_scale(
                colormap=dpg.mvPlotColormap_Viridis,
                min_scale=0,
                max_scale=1,
                height=-1,
                width=70,
                label="dB",
                show=False,
            )
            self.plots = dpg.add_subplots(0, 1, height=-1, width=-1, link_all_x=False)

        self.chart_plots = {
            name: cls(self.store, self, self.plots) for name, cls in CHART_TYPES.items()
        }

    def teardown(self):
        dpg.delete_item(self.group)
        self.group = None
        self.plots = None
        self.plot_series = dict()
        self.chart_plots = dict()

    def on_chart_type_select(self, sender, app_data, user_data):
        self.popup = dpg.add_window(
            label="Choose chart components",
            popup=True,
            autosize=True,
            pos=dpg.get_mouse_pos(local=False),
        )
        plot = self.chart_plots[user_data]
        plot._component_select_popup(self.popup)

    def on_plot_data_select(self, sender, checked, key):
        if key != "":
            if key in list(self.plot_series.keys()):
                plot = self.plot_series.pop(key)
                dpg.delete_item(f"series_{key}")
                dpg.delete_item(plot)
                dpg.configure_item(self.plots, rows=len(self.plot_series))
                return

            series = self.store.store.get(key)
            plot = dpg.add_plot(parent=self.plots)
            self.plot_series[key] = plot
            dpg.configure_item(self.plots, rows=len(self.plot_series))
            dpg.add_plot_legend(parent=plot)
            dpg.add_plot_axis(
                dpg.mvXAxis, auto_fit=True, label=series.x.label, parent=plot
            )
            with dpg.plot_axis(
                dpg.mvYAxis, auto_fit=True, label=series.y.label, parent=plot
            ):
                dpg.add_line_series(
                    series.x.values,
                    series.y.values,
                    label=key,
                    tag=f"series_{key}",
                )

            return

        dpg.set_value("", [[], []])
