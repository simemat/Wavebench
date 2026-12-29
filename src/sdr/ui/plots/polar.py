import dearpygui.dearpygui as dpg
import numpy as np

from fractions import Fraction
from sdr.ui.plots.base import Plot


class PolarPlot(Plot):
    COMPONENT_LABELS = ["Function"]

    def _component_select_popup(self, popup, keys=None):
        super()._component_select_popup(
            popup, keys=list(self.store.pattern_registry.keys())
        )

    @staticmethod
    def _pi_label(k, denominator=4):
        frac = Fraction(k, denominator)
        if frac == 0:
            return "0"
        sign = "-" if frac < 0 else ""
        num = abs(frac.numerator)
        top = "π" if num == 1 else f"{num}π"
        return (
            f"{sign}{top}"
            if frac.denominator == 1
            else f"{sign}{top}/{frac.denominator}"
        )

    def create(self, sender=None, app_data=None, user_data=None):
        self.pattern_registry = user_data
        func_key = dpg.get_value(self.components.get("Function"))
        self._close_popup()

        if func_key in self.entries.values():
            return

        func = self.pattern_registry[func_key]
        if func is None:
            return

        a = 0
        b = 2 * np.pi
        theta = np.linspace(a, b, 100)

        r = np.abs(func(theta))
        x = r * np.sin(theta)
        y = r * np.cos(theta)

        plot = dpg.add_plot(parent=self.container, equal_aspects=True)
        self._register(plot, func_key)

        outer_r = r.max()
        dpg.add_plot_axis(dpg.mvXAxis, label="x", auto_fit=True, parent=plot)
        with dpg.plot_axis(dpg.mvYAxis, label="y", auto_fit=True, parent=plot):
            dpg.add_line_series(x.tolist(), y.tolist(), label=func_key)

        step = np.pi / 4
        angles = {
            self._pi_label(k): k * step for k in range(round(a / step), round(b / step))
        }

        dpg.draw_circle((0, 0), outer_r, parent=plot, color=(31, 95, 168))
        for name, angle in angles.items():
            f = np.abs(func(angle))
            print(angle, f)
            dpg.draw_text(
                (outer_r * np.sin(angle), outer_r * np.cos(angle)),
                name,
                parent=plot,
                size=r.max() * 0.09,
            )
