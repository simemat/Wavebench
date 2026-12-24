import dearpygui.dearpygui as dpg
import numpy as np
from numpy import float64
from numpy.typing import NDArray

from sdr.storage import DataStorage

MAX_ROWS = 2048


class GraphView:
    def __init__(self, graph_data: DataStorage, window):
        self.plots = None
        self.store = graph_data
        self.plot_series: dict[str, str | int] = dict()
        self.group = None
        self.chart_types = ["waterfall", "constellation", "spectrum", "histogram"]
        self.window = window
        self.wf_components = dict()
        self.const_components = dict()
        self.spectrum_components = dict()
        self.popup = None
        self.waterfalls: dict[str, tuple[str, str, int]] = dict()
        self.constellations: dict[str, tuple[str, str]] = dict()
        self.spectrums: dict[str, str] = dict()
        self._viridis_lut = None
        self._tex_buffers: dict[str, np.ndarray] = dict()

    def update_data(self):
        if self.store is None:
            return
        for key in self.plot_series:
            if key in self.waterfalls:
                real_key, imag_key, N = self.waterfalls[key]
                heats = self._compute_waterfall(real_key, imag_key, N)
                if heats is None:
                    continue

                buf = self._colorize_heats(heats).flatten()
                if buf.size != self._tex_buffers[key].size:
                    continue  # row count changed; texture can't be resized
                self._tex_buffers[key] = buf
                dpg.set_value(f"waterfall_{key}", buf)

                dpg.configure_item(
                    self.cbar,
                    min_scale=float(np.median(heats)),
                    max_scale=float(np.max(heats)),
                )
                continue

            series = self.store.store.get(key)
            if series is None:
                continue
            dpg.set_value(f"series_{key}", [series.x.get(), series.y.get()])

    def _get_viridis_lut(self) -> NDArray[float64]:
        if self._viridis_lut is None:
            self._viridis_lut = np.asarray(
                [
                    dpg.sample_colormap(dpg.mvPlotColormap_Viridis, t)
                    for t in np.linspace(0, 1, 256)
                ]
            )
        return self._viridis_lut

    def build(self, parent):
        self.group = dpg.add_child_window(
            width=-1, height=-1, menubar=True, parent=parent
        )

        if self.store is None:
            dpg.add_text(label="Run simulator first to plot data", parent=self.group)
            return

        with dpg.menu_bar(parent=self.group):
            with dpg.menu(label="Series", tag="series_menu"):
                for key in list(self.store.store.keys()):
                    dpg.add_menu_item(
                        label=str(key),
                        check=True,
                        default_value=key in list(self.plot_series.keys()),
                        user_data=key,
                        callback=self.on_plot_data_select,
                    )
            with dpg.menu(label="Chart", tag="chart_menu"):
                for key in self.chart_types:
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

    def teardown(self):
        dpg.delete_item(self.group)
        self.group = None
        self.plots = None
        self.plot_series = dict()
        self.waterfalls = dict()
        self.wf_components = dict()
        self.const_components = dict()

    def _component_select_popup(self, components: list[str], callback):
        res: dict[str, int | str | None] = {k: None for k in components}

        keys = list(self.store.store.keys())
        keys.sort(key=lambda x: int(x.split("_")[0]))

        self.popup = dpg.add_window(
            label="Choose chart components",
            popup=True,
            autosize=True,
            pos=dpg.get_mouse_pos(local=False),
        )
        for c in components:
            dpg.add_text(f"{c} component", parent=self.popup)

            res[c] = dpg.add_listbox(items=keys, num_items=5, parent=self.popup)
        dpg.add_button(label="Create", callback=callback, parent=self.popup)
        return res

    def on_chart_type_select(self, sender, app_data, user_data):
        if user_data == "waterfall":
            components = ["Real", "Imaginary"]

            self.wf_components = self._component_select_popup(
                components, self.create_waterfall
            )

        elif user_data == "constellation":
            components = ["First", "Second"]

            self.const_components = self._component_select_popup(
                components, self.create_constellation
            )
        elif user_data == "spectrum":
            components = ["Signal"]

            self.spectrum_components = self._component_select_popup(
                components, self.create_spectrum
            )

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

    def _colorize_heats(self, heats: NDArray[float64]) -> NDArray[float64]:
        scale_min = np.median(heats)
        scale_max = heats.max()
        span = max(scale_max - scale_min, 1e-12)
        heats_norm = np.clip((heats - scale_min) / span, 0, 1)

        lut = self._get_viridis_lut()
        idx = (heats_norm * (len(lut) - 1)).astype(int)
        return lut[idx].astype(np.float32)

    def _compute_waterfall(self, real_key, imag_key, N):
        real, imag = (
            np.asarray(self.store.store.get(real_key).y.get(), dtype=float64),
            np.asarray(self.store.store.get(imag_key).y.get(), dtype=float64),
        )
        m = min(len(real), len(imag))
        z = real[:m] + imag[:m] * 1j
        n_rows = len(z) // N
        if n_rows == 0:
            return None
        frames = z[: n_rows * N].reshape(n_rows, N) * np.hanning(N)
        spec = np.fft.fftshift(np.fft.fft(frames, axis=1), axes=1)
        power = np.abs(spec) ** 2

        if n_rows > MAX_ROWS:
            g = int(np.ceil(n_rows / MAX_ROWS))
            n_trim = (n_rows // g) * g
            power = power[:n_trim].reshape(-1, g, N).mean(axis=1)

        return 10 * np.log10(power + 1e-30)

    def _create_waterfall_texture(self, key: str | int, heats: NDArray[float64]):
        heats_cmapped = self._colorize_heats(heats)
        n_rows_hi, N_hi, _ = heats_cmapped.shape
        self._tex_buffers[key] = heats_cmapped.flatten()

        with dpg.texture_registry():
            dpg.add_raw_texture(
                width=N_hi,
                height=n_rows_hi,
                default_value=self._tex_buffers[key],
                format=dpg.mvFormat_Float_rgba,
                tag=f"waterfall_{key}",
            )

    def create_waterfall(
        self,
        *args,
        N=256,
        xlabel="Frequency (Hz)",
        ylabel="Time (s)",
    ):
        if len(self.wf_components) != 2 or self.popup is None:
            return

        real_key, imag_key = (
            dpg.get_value(self.wf_components.get("Real")),
            dpg.get_value(self.wf_components.get("Imaginary")),
        )

        dpg.delete_item(self.popup)
        self.popup = None
        key = f"wf_{real_key}_{imag_key}"
        heats = self._compute_waterfall(real_key, imag_key, N)
        if heats is None:
            return

        dpg.configure_item(
            self.cbar,
            min_scale=float(np.median(heats)),
            max_scale=float(np.max(heats)),
            show=True,
        )

        self._create_waterfall_texture(key, heats)

        t = np.asarray(self.store.store.get(real_key).x.get())
        fs = 1 / (t[1] - t[0])
        t0 = t[0]
        t1 = t0 + (len(t) // N) * N / fs

        freqs = np.fft.fftshift(np.fft.fftfreq(N, d=1 / fs))
        df = fs / N
        bounds_min = [freqs[0] - df / 2, t0]
        bounds_max = [freqs[-1] + df / 2, t1]

        plot = dpg.add_plot(parent=self.plots)
        self.plot_series[key] = plot
        self.waterfalls[key] = (real_key, imag_key, N)
        dpg.configure_item(self.plots, rows=len(self.plot_series))
        dpg.add_plot_axis(dpg.mvXAxis, label=xlabel, auto_fit=True, parent=plot)
        with dpg.plot_axis(dpg.mvYAxis, label=ylabel, auto_fit=True, parent=plot):
            dpg.add_image_series(
                f"waterfall_{key}",
                bounds_min=bounds_min,
                bounds_max=bounds_max,
                uv_min=[0, 1],
                uv_max=[1, 0],
            )

    def create_constellation(
        self, N=50, sender=None, app_data=None, user_data=None, *, max_points=5000
    ):
        a = dpg.get_value(self.const_components.get("First"))
        b = dpg.get_value(self.const_components.get("Second"))
        first, second = (
            self.store.store.get(a),
            self.store.store.get(b),
        )

        key = f"constellation_{first}_{second}"
        plot = dpg.add_plot(parent=self.plots)
        self.plot_series[key] = plot
        self.constellations[key] = (first, second)
        dpg.configure_item(self.plots, rows=len(self.plot_series))

        x = np.asarray(first.y.values, dtype=np.float64)
        y = np.asarray(second.y.values, dtype=np.float64)
        n = min(len(x), len(y))

        if n == 0:
            return

        if n > max_points:
            idx = np.random.default_rng(0).choice(n, max_points, replace=False)
        else:
            idx = np.arange(n)
        x, y = x[idx], y[idx]

        dpg.add_plot_axis(dpg.mvXAxis, label=a, auto_fit=True, parent=plot)
        with dpg.plot_axis(dpg.mvYAxis, label=b, auto_fit=True, parent=plot):
            dpg.add_scatter_series(x, y)

    def create_spectrum(self):
        signal_key = dpg.get_value(self.spectrum_components.get("Signal"))
        signal = self.store.store.get(signal_key)

        t = signal.x.values
        y = signal.y.values
        n = len(y)
        fs = (n - 1) / (t[-1] - t[0])

        window = np.hanning(n)
        spectrum = np.fft.rfft((y - y.mean()) * window)
        freqs = np.fft.rfftfreq(n, d=1 / fs)

        magnitude = 2 * np.abs(spectrum) / window.sum()
        db = 20 * np.log10(np.maximum(magnitude, 1e-20))

        key = f"spectrum_{signal_key}"
        plot = dpg.add_plot(parent=self.plots)
        self.plot_series[key] = plot
        self.spectrums[key] = signal_key
        dpg.configure_item(self.plots, rows=len(self.plot_series))

        dpg.add_plot_axis(dpg.mvXAxis, label=signal_key, auto_fit=True, parent=plot)
        with dpg.plot_axis(dpg.mvYAxis, label="Power (dB)", auto_fit=True, parent=plot):
            dpg.add_line_series(freqs.tolist(), db.tolist())
