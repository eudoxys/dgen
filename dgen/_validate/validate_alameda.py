"""Compare `dgen` residential DG with ResStock PV for Alameda County CA, 2018

Usage

    python3 validate_alameda.py [STATE COUNTY]

Prints the metrics reported in `README.md`. Downloads EIA-861M, Census
population, NSRDB weather (through `weather`), and the `loads` ResStock
county file (from the Eudoxys data archive) on first run.
"""

import sys
import warnings

import numpy as np
import pandas as pd

from cache import Cache
from fips import County
from dgen import DG, SmallScaleSolar, shares, Rooftop

def main(state:str="CA",county:str="Alameda",year:int=2018) -> pd.DataFrame:
    """Compute the validation metrics"""
    warnings.simplefilter("ignore")

    dg = DG(state,county,year)
    allocation = shares(state,year).loc[County(ST=state,COUNTY=county).FIPS]
    share = allocation["residential"]
    eia = SmallScaleSolar(year,state).droplevel("state")

    # ResStock residential PV (loads cache file, negative MW)
    cache = Cache(package="loads",version=0,path=[state,county,"R.csv.gz"])
    if not cache.download():
        raise RuntimeError(f"{cache.pathname} is not available")
    resstock = pd.read_csv(cache.pathname,index_col=0,parse_dates=[0])["elec_dg_MW"]
    resstock.index = pd.DatetimeIndex(resstock.index).tz_convert("UTC")
    resstock = resstock.reindex(dg.index).fillna(0.0)

    model = dg["elec_dg_residential_MW"]
    rows = {}
    for name,series in [("dgen residential",model),("ResStock PV",resstock)]:
        energy = -series.sum()
        rows[name] = {
            "energy_MWh":energy,
            "peak_MW":-series.min(),
            "load_factor":energy / (8760 * -series.min()),
            "summer_share":-series[series.index.month.isin([6,7,8])].sum() / energy,
            }
    metrics = pd.DataFrame(rows).T

    # hourly shape agreement (each normalized to unit annual energy)
    a = model / model.sum()
    b = resstock / resstock.sum()
    shape = {
        "correlation":np.corrcoef(a,b)[0,1],
        "cv_rmse":np.sqrt(((a-b)**2).mean()) / b.mean(),
        }

    # EIA energy reproduction and scaling statistics
    expected = share * eia["res_mwh"].sum()
    scaling = dg.scaling.xs("residential",level="sector")["scaling"]
    check = {
        "method":allocation["method"],
        "residential_share":share,
        "allocated_EIA_MWh":expected,
        "energy_error_pc":100 * (rows["dgen residential"]["energy_MWh"] - expected) / expected,
        "scaling_min":scaling.min(),
        "scaling_mean":scaling.mean(),
        "scaling_max":scaling.max(),
        }

    orientations = Rooftop.orientations(state,county) if allocation["method"] == "oedi" else None
    with pd.option_context("display.width",None,"display.float_format","{:.4g}".format):
        print(f"{county} {state} {year}\n")
        print(metrics,"\n")
        print(pd.Series(shape,name="normalized hourly shape"),"\n")
        print(pd.Series(check,name="EIA allocation"),"\n")
        print("orientations (tilt, azimuth, weight):",
            [(round(t,1),a,round(w,3)) for t,a,w in orientations] if orientations else "20/180 (no OEDI data)")
    return metrics

if __name__ == "__main__":
    main(*sys.argv[1:3])
