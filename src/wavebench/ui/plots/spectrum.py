import dearpygui.dearpygui as dpg
import numpy as np
from scipy.signal import welch

from wavebench.ui.plots.base import Plot


class SpectrumPlot(Plot):
    COMPONENT_LABELS = ["Signal"]

    def create(self, sender=None, app_data=None, user_data=None):
        signal_key = dpg.get_value(self.components.get("Signal"))
        self._close_popup()

        if signal_key in self.entries.values():
            return

        signal = self.store.store.get(signal_key)
        t = signal.x.get()
        y = signal.y.get()
        n = len(y)
        fs = (n - 1) / (t[-1] - t[0])

        freqs, psd = welch(y, fs=fs, window="hann", nperseg=min(n, 4096))
        db = 10 * np.log10(np.maximum(psd, 1e-20))

        plot = dpg.add_plot(parent=self.container)
        self._register(plot, signal_key)

        dpg.add_plot_axis(
            dpg.mvXAxis, label="Frequency (GHz)", auto_fit=True, parent=plot
        )
        with dpg.plot_axis(
            dpg.mvYAxis, label="Amplitude (dB)", auto_fit=True, parent=plot
        ):
            dpg.add_line_series(freqs[1:].tolist(), db[1:].tolist(), label=signal_key)
