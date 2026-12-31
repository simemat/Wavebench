import itertools

import dearpygui.dearpygui as dpg
import numpy as np

from wavebench.node import Graph
from wavebench.storage import DataStorage
from wavebench.ui.plots.base import Plot
from wavebench.ui.plots.constellation import ConstellationPlot
from wavebench.ui.plots.orbit import OrbitPlot
from wavebench.ui.plots.polar import PolarPlot
from wavebench.ui.plots.spectrum import SpectrumPlot
from wavebench.ui.plots.waterfall import WaterfallPlot

CHART_TYPES: dict[str, type[Plot]] = {
    "waterfall": WaterfallPlot,
    "constellation": ConstellationPlot,
    "spectrum": SpectrumPlot,
    "polar": PolarPlot,
    "orbit": OrbitPlot,
}


class GraphView:
    def __init__(self, graph: Graph, graph_data: DataStorage, window):
        self.graph = graph
        self.plots = None
        self.store = graph_data
        # raw series: data key -> dpg plot id. chart plots: dpg plot id -> owning Plot.
        self.plot_series: dict[str | int, str | int | Plot] = dict()
        # data key -> generated dpg tag for its line series. Generated once,
        # never parsed back apart - decoupled from the data key's format.
        self.series_tag: dict[str | int, str] = dict()
        self._tag_counter = itertools.count()
        # data key -> "{node.label}_{output}", rebuilt in build()/_build_display_map()
        self._display: dict[str | int, str] = dict()
        # data key -> originating node id, for sort/grouping (no string parsing)
        self._node_of: dict[str | int, int | str] = dict()
        self.group = None
        self.window = window
        self.popup = None
        self.cbar = None
        self.chart_plots: dict[str, Plot] = dict()

    def _build_display_map(self):
        """Walk the graph once to resolve data key -> (node id, label) without
        parsing the key string apart. Mirrors how simulator.py built the key."""
        self._display.clear()
        self._node_of.clear()
        for n_id, node in self.graph.all_nodes_with_ids():
            for v in node.outputs:
                key = f"{n_id}_{v}"
                if key in self.store.store:
                    self._display[key] = f"{node.label}_{v}"
                    self._node_of[key] = n_id

    def _tag_for(self, key: str | int) -> str:
        tag = self.series_tag.get(key)
        if tag is None:
            tag = f"series_{next(self._tag_counter)}"
            self.series_tag[key] = tag
        return tag

    def update_data(self):
        if self.store is None:
            return

        waterfall = self.chart_plots.get("waterfall")
        if waterfall is not None:
            waterfall.update()

        orbit = self.chart_plots.get("orbit")
        if orbit is not None:
            orbit.update()

        polar = self.chart_plots.get("polar")
        if polar is not None:
            polar.update()

        const = self.chart_plots.get("constellation")
        if const is not None:
            const.update()

        spectrum = self.chart_plots.get("spectrum")
        if spectrum is not None:
            spectrum.update()

        for key in self.plot_series:
            if waterfall is not None and key in waterfall.entries:
                continue

            series = self.store.store.get(key)
            if series is None:
                continue
            y = np.asarray(series.y.get())
            if y.ndim > 1:
                y = y[:, -1]
            dpg.set_value(self.series_tag[key], [series.x.get(), y])

    def build(self, parent):
        self.group = dpg.add_child_window(
            width=-1, height=-1, menubar=True, parent=parent
        )

        if self.store is None:
            dpg.add_text(label="Run simulator first to plot data", parent=self.group)
            return

        self._build_display_map()
        keys = list(self.store.store.keys())
        keys.sort(key=lambda k: self._node_of.get(k, 0))

        with dpg.menu_bar(parent=self.group):
            with dpg.menu(label="Series", tag="series_menu"):
                for key in keys:
                    dpg.add_menu_item(
                        label=self._display.get(key, str(key)),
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

    def remove_plot(self, plot_id):
        """Delete one chart plot instance, wherever it came from."""
        owner = self.plot_series.pop(plot_id, None)
        if not isinstance(owner, Plot):
            return
        owner.destroy(plot_id)
        dpg.configure_item(self.plots, rows=len(self.plot_series))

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
                dpg.delete_item(self.series_tag.pop(key))
                dpg.delete_item(plot)
                dpg.configure_item(self.plots, rows=len(self.plot_series))
                return

            series = self.store.store.get(key)
            plot = dpg.add_plot(parent=self.plots)
            self.plot_series[key] = plot
            dpg.configure_item(self.plots, rows=len(self.plot_series))
            dpg.add_plot_legend(parent=plot)
            x = series.x.vector.values
            y = np.asarray(series.y.vector.values)
            if np.ndim(y) > 1:
                y = y[:, -1]
            dpg.add_plot_axis(
                dpg.mvXAxis, auto_fit=True, label=series.x.label, parent=plot
            )
            with dpg.plot_axis(
                dpg.mvYAxis, auto_fit=True, label=series.y.label, parent=plot
            ):
                dpg.add_line_series(
                    x,
                    y,
                    label=self._display.get(key, str(key)),
                    tag=self._tag_for(key),
                )

            return

        dpg.set_value("", [[], []])
