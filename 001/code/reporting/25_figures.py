
from matplotlib.figure import Figure


def variance_curve(table):
    figure = Figure(figsize=(PARAM_015, PARAM_013), layout="constrained")
    axes = figure.subplots()
    for name, rows in table.groupby("dataset"):
        axes.plot(rows.minutes, rows.variance_ratio, marker="o", label=name)
    axes.set(xlabel="Interval (min)", ylabel="Variance ratio", xscale="log")
    axes.legend()
    return figure
