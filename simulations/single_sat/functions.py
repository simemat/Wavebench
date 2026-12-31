import numpy as np

from wavebench.node.funcs import *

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
Q = 4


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


def tx_antenna(signal, distance, angle, t, outputs):
    currents = through_antenna(signal, t)
    return {"field": np.real(E(currents, angle, distance, t))}


def V_oc(E, angle):
    return E * (wavelength / np.pi) * F(angle)


def rx_antenna(E, angle, t, outputs):
    v_oc = V_oc(E, angle)
    return {"voltage": Z0 * through_antenna(v_oc, t)}


def msg_len(message, t, outputs):
    return {"message_length": len(msg)}


def calc_angle_dist(gs_pos, sat_pos, t, outputs):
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
        "over_horizon": [a > 0 and a < np.pi for a in angle],
    }
