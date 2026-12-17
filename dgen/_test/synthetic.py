"""Synthetic inputs for the fast tests (no network)"""

import pandas as pd
import pvlib

from dgen.smallscale import SmallScaleSolar

LAT,LON = 37.647139,-121.912488 # Alameda CA centroid (fips)

def weather(state:str,county:str,year:int) -> pd.DataFrame: # pylint: disable=unused-argument
    """Clear-sky weather in the `weather.Weather` layout (hour-beginning UTC)"""
    index = pd.date_range(f"{year}-01-01",f"{year}-12-31 23:00",freq="1h",tz="UTC",name="timestamp")
    location = pvlib.location.Location(LAT,LON)
    sky = location.get_clearsky(index + pd.Timedelta(minutes=30))
    sky.index = index
    return pd.DataFrame({
        "temperature_degF":60.0,
        "humidity_pc":50.0,
        "global_Wpms":sky["ghi"],
        "direct_Wpms":sky["dni"],
        "diffuse_Wpms":sky["dhi"],
        "wind_mps":3.0,
        },index=index)

def smallscale(year:int|list[int],state:str|None=None,*,source=None,refresh=False,
        months:int=12) -> pd.DataFrame: # pylint: disable=unused-argument
    """Synthetic EIA-861M data: sector values 100/40/20 MW and a total 10% above their sum"""
    years = [year] if isinstance(year,int) else list(year)
    rows = []
    for item in years:
        for month in range(1,months+1):
            mwh = 1000.0 * (1 + month)
            rows.append({"month":pd.Period(year=item,month=month,freq="M"),"state":state or "CA",
                "res_mw":100.0,"com_mw":40.0,"ind_mw":20.0,"tot_mw":176.0,
                "res_mwh":mwh,"com_mwh":0.4*mwh,"ind_mwh":0.2*mwh,"tot_mwh":1.76*mwh})
    if not rows:
        return pd.DataFrame(columns=SmallScaleSolar.COLUMNS)
    return pd.DataFrame(rows).set_index(["month","state"])[SmallScaleSolar.COLUMNS]

def shares(state:str,year:int,*,rooftop:bool=True) -> pd.DataFrame: # pylint: disable=unused-argument
    """Synthetic county shares: 0.1 for every county and sector"""
    from fips import Counties # pylint: disable=import-outside-toplevel
    fips = Counties(state)["FIPS"]
    data = pd.DataFrame({x:0.1 for x in ["residential","commercial","industrial","other"]},
        index=pd.Index(fips.values,name="FIPS"))
    data["method"] = "oedi" if rooftop else "fallback"
    return data
