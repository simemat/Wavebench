import numpy as np

from sdr.app import App
from sdr.node import Graph
from sdr.node import Node
from sdr.node.funcs import *
from sdr.storage import Vector

a = 0
b = 3000
n = 10
f_c = 0.435
symbol_rate = 1 / 20
p = np.pi
msg = "Hello, World!"

wavelength = 0.3 / f_c
L = wavelength * 0.47
d = 5e5
A = 1
angle = np.pi / 2
Z0 = 50
Q = 8


def Z(f):  # antenna impedance
    return 73 * (1 + Q * (f / f_c - f_c / f) * 1j)


def F(theta):
    s = np.sin(theta)
    on_axis = np.abs(s) < 1e-9
    return np.where(
        on_axis, 0, np.cos(np.pi / 2 * np.cos(theta)) / np.where(on_axis, 1, s)
    )


def E(currents, theta, distance, t):
    return ((60 * currents) / distance) * F(theta)


def through_antenna(signal, t):
    f = np.fft.rfftfreq(len(signal), t[1] - t[0])
    S = np.fft.rfft(signal)
    out = np.zeros_like(S)
    out[1:] = S[1:] / (Z0 + Z(f[1:]))
    return np.fft.irfft(out, len(signal))


def tx_antenna(signal, distance, angle, t, _):
    currents = through_antenna(signal, t)
    return {"field": np.real(E(currents, angle, distance, t))}


def V_oc(E, angle):
    return E * (wavelength / np.pi) * F(angle)


def rx_antenna(E, angle, t, _):
    v_oc = V_oc(E, angle)
    return {"voltage": Z0 * through_antenna(v_oc, t)}


def msg_len(msg, *args):
    return {"message_length": len(msg)}


def calc_angle_dist(gs_pos, sat_pos, t, _):
    bv = sat_pos.values
    av = np.broadcast_to(gs_pos.values, bv.shape)
    a = np.linalg.norm(av, axis=1)
    dist = np.linalg.norm(av - bv, axis=1)

    rel = bv - av
    sin_el = np.sum(rel * av, axis=1) / (dist * a)
    angle = np.arcsin(np.clip(sin_el, -1.0, 1.0))

    return {
        "distance": dist,
        "angle": angle,
    }


app = App(a, b, n, scale=1.6)
app.add_pattern("F", F)

app.add_func("const", lambda: const_value)
app.add_func("oscillating", lambda: signal_generator_cos)
app.add_func("lpf", lambda: lpf)
app.add_func("mixer", lambda: mixer)
app.add_func("shift", lambda: shift)
app.add_func("modulator", lambda: OOK_BASK)
app.add_func("demodulator", lambda: demodulate_BASK)
app.add_func("orbiting", lambda: orbiting)

app.add_func("transmitter", lambda: tx_antenna)
app.add_func("receiver", lambda: rx_antenna)
app.add_func("message_length", lambda: msg_len)
app.add_func("calc_angle_dist", lambda: calc_angle_dist)

app.start(
    "RF Physics Sim", json_file="/home/simenmathiesen/Documents/fysikk/sdr/test.json"
)
