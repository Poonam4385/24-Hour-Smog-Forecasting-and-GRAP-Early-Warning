import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns
 
 
def plot_diurnal_curves(df: pd.DataFrame, out_path: str, cities: list[str]) -> None:
    """df: cleaned hourly telemetry with columns City, Datetime, PM2.5, NO2, CO."""
    d = df[df["City"].isin(cities)].copy()
    d["hour"] = d["Datetime"].dt.hour
    month = d["Datetime"].dt.month
    d["season"] = pd.Series(pd.NA, index=d.index, dtype="string")
    d.loc[month.isin([12, 1, 2]), "season"] = "Winter"
    d.loc[month.isin([6, 7, 8, 9]), "season"] = "Monsoon"
    d = d.dropna(subset=["season"])
    long = d.melt(id_vars=["City", "season", "hour"], value_vars=["PM2.5", "NO2", "CO"],
                  var_name="pollutant", value_name="value")
    sns.set_theme(style="whitegrid", context="talk")
    g = sns.relplot(data=long, x="hour", y="value", hue="City", col="pollutant", row="season",
                    kind="line", estimator="median", errorbar=None,
                    facet_kws={"sharey": False}, height=4, aspect=1.3)
    for ax in g.axes.flat:
        ax.axvspan(8, 10, color="grey", alpha=0.12)
        ax.axvspan(18, 21, color="grey", alpha=0.12)
        ax.set_xticks(range(0, 24, 3))
    g.figure.suptitle("Diurnal pollution cycles: rush hours (shaded) and night-time build-up", y=1.02)
    g.savefig(out_path, dpi=200)
    plt.close(g.figure)
