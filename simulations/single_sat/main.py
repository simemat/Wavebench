import functions

from sdr.app import App

app = App(0, 3000, 10, scale=1.6)
app.add_pattern("F", functions.F)
app.add_funcs(functions)

app.start(
    "RF Physics Sim", json_file="/home/simenmathiesen/Documents/fysikk/sdr/test.json"
)
