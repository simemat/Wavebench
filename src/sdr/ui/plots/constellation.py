import dearpygui.dearpygui as dpg
import numpy as np
from numpy import float64

from sdr.ui.plots.base import Plot


class ConstellationPlot(Plot):
    COMPONENT_LABELS = ["First", "Second"]
    MAX_POINTS = 5000

    def create(self, sender=None, app_data=None, user_data=None):
        a = dpg.get_value(self.components.get("First"))
        b = dpg.get_value(self.components.get("Second"))
        self._close_popup()

        x = np.asarray(self.store.store.get(a).y.get(), dtype=float64)
        y = np.asarray(self.store.store.get(b).y.get(), dtype=float64)
        n = min(len(x), len(y))
        if n == 0:
            return

        if n > self.MAX_POINTS:
            idx = np.random.default_rng(0).choice(n, self.MAX_POINTS, replace=False)
            x, y = x[idx], y[idx]

        key = f"constellation_{a}_{b}"
        plot = dpg.add_plot(parent=self.container)
        self.entries[key] = (a, b)
        self._register(key, plot)

        dpg.add_plot_axis(dpg.mvXAxis, label=a, auto_fit=True, parent=plot)
        with dpg.plot_axis(dpg.mvYAxis, label=b, auto_fit=True, parent=plot):
            dpg.add_scatter_series(x.tolist(), y.tolist())
