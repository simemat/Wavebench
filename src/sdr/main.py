import functions

import numpy as np

from sdr.app import App

a = 0
b = 3000
n = 10


def F(theta):
    s = np.sin(theta)
    on_axis = np.abs(s) < 1e-9
    return np.where(
        on_axis, 0, np.cos(np.pi / 2 * np.cos(theta)) / np.where(on_axis, 1, s)
    )


app = App(a, b, n, scale=1.6)
app.add_pattern("F", F)
app.add_funcs(functions)

app.start(
    "RF Physics Sim", json_file="/home/simenmathiesen/Documents/fysikk/sdr/test.json"
)
