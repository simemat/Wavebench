import dearpygui.dearpygui as dpg
import numpy as np
from numpy import float64
from numpy.typing import NDArray

from wavebench.storage import DataStorage
from wavebench.ui.plots.base import Plot

MAX_ROWS = 2048


class WaterfallPlot(Plot):
    COMPONENT_LABELS = ["Real", "Imaginary"]
    N = 256

    def __init__(self, store: DataStorage, view, container):
        super().__init__(store, view, container)
        self._viridis_lut: NDArray[float64] | None = None
        self._tex_buffers: dict[str, np.ndarray] = dict()

    def _get_viridis_lut(self) -> NDArray[float64]:
        if self._viridis_lut is None:
            self._viridis_lut = np.asarray(
                [
                    dpg.sample_colormap(dpg.mvPlotColormap_Viridis, t)
                    for t in np.linspace(0, 1, 256)
                ]
            )
        return self._viridis_lut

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

    def create(self, sender=None, app_data=None, user_data=None):
        real_key = dpg.get_value(self.components.get("Real"))
        imag_key = dpg.get_value(self.components.get("Imaginary"))
        self._close_popup()

        N = self.N
        if (real_key, imag_key, N) in self.entries.values():
            return

        heats = self._compute_waterfall(real_key, imag_key, N)
        if heats is None:
            return

        dpg.configure_item(
            self.view.cbar,
            min_scale=float(np.median(heats)),
            max_scale=float(np.max(heats)),
            show=True,
        )

        plot = dpg.add_plot(parent=self.container)
        self._create_waterfall_texture(plot, heats)

        t = np.asarray(self.store.store.get(real_key).x.get())
        fs = 1 / (t[1] - t[0])
        t0 = t[0]
        t1 = t0 + (len(t) // N) * N / fs

        freqs = np.fft.fftshift(np.fft.fftfreq(N, d=1 / fs))
        df = fs / N
        bounds_min = [freqs[0] - df / 2, t0]
        bounds_max = [freqs[-1] + df / 2, t1]

        self._register(plot, (real_key, imag_key, N))

        dpg.add_plot_axis(
            dpg.mvXAxis, label="Frequency (Hz)", auto_fit=True, parent=plot
        )
        with dpg.plot_axis(dpg.mvYAxis, label="Time (s)", auto_fit=True, parent=plot):
            dpg.add_image_series(
                f"waterfall_{plot}",
                bounds_min=bounds_min,
                bounds_max=bounds_max,
                uv_min=[0, 1],
                uv_max=[1, 0],
            )

    def destroy(self, plot_id):
        super().destroy(plot_id)
        self._tex_buffers.pop(plot_id, None)
        if dpg.does_item_exist(f"waterfall_{plot_id}"):
            dpg.delete_item(f"waterfall_{plot_id}")

    def update(self):
        for key, (real_key, imag_key, N) in self.entries.items():
            heats = self._compute_waterfall(real_key, imag_key, N)
            if heats is None:
                continue

            buf = self._colorize_heats(heats).flatten()
            if buf.size != self._tex_buffers[key].size:
                continue  # row count changed; texture can't be resized
            self._tex_buffers[key] = buf
            dpg.set_value(f"waterfall_{key}", buf)

            dpg.configure_item(
                self.view.cbar,
                min_scale=float(np.median(heats)),
                max_scale=float(np.max(heats)),
            )
