import threading
import time
from collections import deque

import dearpygui.dearpygui as dpg
import numpy as np

from wavebench.ui.plots.base import Plot

GM = 6.674e-11 * 5.9722e24
R_EARTH = 6.371e6
FPS = 30
MAX_STEP = 5.0  # largest physics step, in simulated seconds
STORED_STEP = 0.1  # seconds between two stored positions (the dt in orbiting())


def _earth_grid():
    t = np.linspace(0, 2 * np.pi, 60)
    gap = np.full((1, 3), np.nan)  # breaks the line between circles
    parts = []
    for lat in np.radians(np.arange(-60, 61, 30)):
        circle = np.column_stack(
            (
                np.cos(lat) * np.cos(t),
                np.cos(lat) * np.sin(t),
                np.full_like(t, np.sin(lat)),
            )
        )
        parts += [circle, gap]
    for lon in np.radians(np.arange(0, 180, 30)):
        circle = np.column_stack(
            (np.cos(t) * np.cos(lon), np.cos(t) * np.sin(lon), np.sin(t))
        )
        parts += [circle, gap]
    return R_EARTH * np.vstack(parts)


EARTH_GRID = _earth_grid()


def _accel(pos):
    return -GM * pos / np.linalg.norm(pos) ** 3


def _style_line(item, color, weight):
    with dpg.theme() as theme, dpg.theme_component(dpg.mvLineSeries):
        dpg.add_theme_color(dpg.mvPlotCol_Line, color, category=dpg.mvThemeCat_Plots)
        dpg.add_theme_style(
            dpg.mvPlotStyleVar_LineWeight, weight, category=dpg.mvThemeCat_Plots
        )
    dpg.bind_item_theme(item, theme)


def _style_marker(item, color, size):
    with dpg.theme() as theme, dpg.theme_component(dpg.mvScatterSeries):
        dpg.add_theme_color(
            dpg.mvPlotCol_MarkerFill, color, category=dpg.mvThemeCat_Plots
        )
        dpg.add_theme_style(
            dpg.mvPlotStyleVar_MarkerSize, size, category=dpg.mvThemeCat_Plots
        )
    dpg.bind_item_theme(item, theme)


class OrbitPlot(Plot):
    COMPONENT_LABELS = ["Position"]

    def _component_select_popup(self, popup, keys=None):
        super()._component_select_popup(
            popup, keys=list(self.store.vector_store.keys())
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.yaw, self.pitch = 0.6, 0.4
        self.last_mouse = None

    def create(self, sender=None, app_data=None, user_data=None):
        p = dpg.get_value(self.components.get(self.COMPONENT_LABELS[0]))
        if p is None:
            return
        self._close_popup()

        for orbit in self.entries.values():
            if orbit["key"] == p and dpg.does_item_exist(orbit["plot"]):
                return

        plot = dpg.add_plot(parent=self.container, pan_button=dpg.mvMouseButton_Middle)

        x_axis = dpg.add_plot_axis(dpg.mvXAxis, no_tick_labels=True, parent=plot)
        y_axis = dpg.add_plot_axis(dpg.mvYAxis, no_tick_labels=True, parent=plot)

        # series draw in the order they are added: Earth first, then the orbit
        ex = R_EARTH * np.cos(np.linspace(np.pi, 0, 200))
        ey = np.sqrt(np.maximum(R_EARTH**2 - ex**2, 0))
        dpg.add_shade_series(
            ex.tolist(),
            ey.tolist(),
            y2=(-ey).tolist(),
            label="Earth",
            parent=y_axis,
        )
        grid = dpg.add_line_series([], [], parent=y_axis)
        back = dpg.add_line_series([], [], parent=y_axis)
        line = dpg.add_line_series([], [], label="orbit", parent=y_axis)
        sat = dpg.add_scatter_series([], [], label="satellite", parent=y_axis)

        _style_line(grid, (120, 160, 210), 1)
        _style_line(back, (150, 130, 60), 3)
        _style_line(line, (255, 220, 60), 3)
        _style_marker(sat, (255, 60, 60), 7)

        orbit = {
            "plot": plot,
            "yaw": self.yaw,
            "pitch": self.pitch,
            "axes": (x_axis, y_axis),
            "grid": grid,
            "back": back,
            "line": line,
            "sat": sat,
            "key": p,
            "pos": None,
            "vel": None,
            "time": 0.0,
            "trail": deque(maxlen=5000),
            "playing": False,
            "reset": True,  # load the start values on the first frame
        }

        # a real window, not a child of the axis/plot: widgets nested inside
        # BeginPlot/EndPlot break dpg's hover tracking for the plot itself,
        # which _rotate() needs. Pinned over the plot each frame in _draw().
        with dpg.window(
            label="Orbit controls",
            no_title_bar=True,
            no_resize=True,
            no_move=True,
            no_collapse=True,
            no_scrollbar=True,
            no_background=True,
            autosize=True,
        ) as controls:
            with dpg.group(horizontal=True):
                orbit["button"] = dpg.add_button(
                    label="Play", width=80, callback=self._on_play, user_data=orbit
                )
                dpg.add_button(
                    label="Reset", width=80, callback=self._on_reset, user_data=orbit
                )
            orbit["speed"] = dpg.add_slider_int(
                label="x real time",
                default_value=300,
                min_value=1,
                max_value=2000,
                width=170,
            )
            orbit["status"] = dpg.add_text("")
        orbit["controls"] = controls

        self._register(plot, orbit)
        threading.Thread(target=self._run, args=(orbit,), daemon=True).start()

    def update(self):
        """Nothing to do: each orbit runs in its own thread."""

    # --- controls -----------------------------------------------------------

    def _on_play(self, sender, app_data, orbit):
        self._set_playing(orbit, not orbit["playing"])

    def _on_reset(self, sender, app_data, orbit):
        orbit["reset"] = True

    def _set_playing(self, orbit, playing):
        orbit["playing"] = playing
        dpg.set_item_label(orbit["button"], "Pause" if playing else "Play")

    # --- simulation ---------------------------------------------------------

    def _load_start(self, orbit):
        orbit["pos"] = None
        orbit["time"] = 0.0
        orbit["trail"].clear()
        p = orbit["key"]

        series = self.store.vector_store.get(p)
        if series is None or series.length < 2:
            return

        rows = np.asarray(series.get(), dtype=float)
        # each position is repeated for a whole block, so find the first change
        changes = np.flatnonzero(np.any(np.diff(rows, axis=0) != 0, axis=1))
        if len(changes) == 0:
            return
        first, second = rows[changes[0]], rows[changes[0] + 1]

        orbit["vel"] = (second - first) / STORED_STEP
        orbit["pos"] = second.copy()
        orbit["trail"].append(orbit["pos"].copy())

    def _step(self, orbit, seconds):
        """Move the satellite forward by this many simulated seconds."""
        steps = max(1, int(np.ceil(seconds / MAX_STEP)))
        dt = seconds / steps
        pos, vel = orbit["pos"], orbit["vel"]
        for _ in range(steps):
            vel = vel + 0.5 * dt * _accel(pos)
            pos = pos + dt * vel
            vel = vel + 0.5 * dt * _accel(pos)
            orbit["time"] += dt
            orbit["trail"].append(pos)
            if np.linalg.norm(pos) < R_EARTH:
                self._set_playing(orbit, False)
                break
        orbit["pos"], orbit["vel"] = pos, vel

    def _run(self, orbit):
        last = time.monotonic()
        while dpg.is_dearpygui_running() and dpg.does_item_exist(orbit["plot"]):
            now = time.monotonic()
            elapsed = min(now - last, 0.1)  # don't jump after a hiccup
            last = now
            try:
                if orbit["reset"]:
                    orbit["reset"] = False
                    self._set_playing(orbit, False)
                    self._load_start(orbit)
                if orbit["playing"] and orbit["pos"] is not None:
                    if np.linalg.norm(orbit["pos"]) < R_EARTH:
                        self._set_playing(orbit, False)
                    else:
                        self._step(orbit, elapsed * dpg.get_value(orbit["speed"]))
                self._rotate(orbit["plot"])
                self._draw(orbit)
            except Exception:
                # the chart can be removed in the middle of a frame
                if dpg.does_item_exist(orbit["plot"]):
                    raise
                break
            time.sleep(1 / FPS)

        if dpg.is_dearpygui_running() and dpg.does_item_exist(orbit["controls"]):
            dpg.delete_item(orbit["controls"])

    # --- drawing ------------------------------------------------------------

    def _rotate(self, plot):
        orbit = [o for o in self.entries.values() if o["plot"] == plot]

        if orbit is None:
            return

        orbit = orbit[0]

        if not dpg.is_mouse_button_down(dpg.mvMouseButton_Left):
            self.last_mouse = None
            return
        if not dpg.is_item_hovered(plot):
            return
        pos = dpg.get_mouse_pos(local=False)
        if self.last_mouse is not None:
            orbit["yaw"] -= (pos[0] - self.last_mouse[0]) * 0.01
            orbit["pitch"] += (pos[1] - self.last_mouse[1]) * 0.01
            orbit["pitch"] = float(np.clip(orbit["pitch"], -1.5, 1.5))
        self.last_mouse = pos

    def _project(self, points, orbit):
        cy, sy = np.cos(orbit["yaw"]), np.sin(orbit["yaw"])
        cp, sp = np.cos(orbit["pitch"]), np.sin(orbit["pitch"])
        right = points @ np.array([-sy, cy, 0.0])
        up = points @ np.array([-sp * cy, -sp * sy, cp])
        depth = points @ np.array([cp * cy, cp * sy, sp])  # positive = toward you
        return right, up, depth

    def _draw(self, orbit):
        # Earth grid, near side only
        right, up, depth = self._project(EARTH_GRID, orbit)
        right[depth < 0] = np.nan
        up[depth < 0] = np.nan
        dpg.set_value(orbit["grid"], [right.tolist(), up.tolist()])

        limit = 1.2 * R_EARTH
        if orbit["pos"] is None:
            dpg.set_value(orbit["status"], "Need at least 1 position, then Reset")
        else:
            points = np.array(orbit["trail"])
            limit = 1.2 * max(R_EARTH, np.linalg.norm(points, axis=1).max())

            # orbit trail: bright in view, dim behind Earth
            right, up, depth = self._project(points, orbit)
            hidden = (depth < 0) & (np.hypot(right, up) < R_EARTH)
            for name, mask in (("line", ~hidden), ("back", hidden)):
                dpg.set_value(
                    orbit[name],
                    [
                        np.where(mask, right, np.nan).tolist(),
                        np.where(mask, up, np.nan).tolist(),
                    ],
                )
            dpg.set_value(orbit["sat"], [[float(right[-1])], [float(up[-1])]])

            altitude = np.linalg.norm(orbit["pos"]) - R_EARTH
            speed = np.linalg.norm(orbit["vel"])
            text = (
                f"time      {orbit['time'] / 60:.1f} min\n"
                f"altitude  {altitude / 1000:.0f} km\n"
                f"speed     {speed / 1000:.2f} km/s"
            )
            if altitude < 0:
                text += "\nHit Earth: check the start velocity"
            dpg.set_value(orbit["status"], text)

        # scale the axes to the plot's shape so Earth stays round
        w, h = dpg.get_item_rect_size(orbit["plot"])
        if w > 0 and h > 0:
            small = min(w, h)
            x_axis, y_axis = orbit["axes"]
            dpg.set_axis_limits(x_axis, -limit * w / small, limit * w / small)
            dpg.set_axis_limits(y_axis, -limit * h / small, limit * h / small)

            # pin the controls window to the plot's current screen position
            x0, y0 = dpg.get_item_rect_min(orbit["plot"])
            dpg.set_item_pos(orbit["controls"], (x0 + 4, y0 + 4))
