"""仅消费汇总表，不重新拟合指标或写入磁盘。"""
from matplotlib.figure import Figure


def variance_curve(table):
    figure = Figure(figsize=(8, 4), layout="constrained")
    axes = figure.subplots()
    for name, rows in table.groupby("dataset"):
        axes.plot(rows.minutes, rows.variance_ratio, marker="o", label=name)
    axes.set(xlabel="Interval (min)", ylabel="Variance ratio", xscale="log")
    axes.legend()
    return figure
