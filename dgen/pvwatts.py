"""PVWatts simulation

The `pvwatts` function gives the hourly DC output of 1 MW of fixed rooftop
PV from a `weather.Weather` data frame, using the same pvlib model steps and
settings as the REGROW `run_pvwatts_dg.py` script. `PVSystem` holds the
settings. `pvwatts_mix` splits the capacity among several orientations,
e.g., the roof aspect classes of `dgen.rooftop.Rooftop`.

Examples
--------

To get the output of 1 MW of PV in Alameda County CA in 2018 use

    from fips import County
    from weather import Weather
    from dgen.pvwatts import pvwatts
    county = County(ST="CA",COUNTY="Alameda")
    output = pvwatts(Weather("CA","Alameda",year=2018),county.LAT,county.LON)
    print(f"capacity factor {output.mean():.3f}, peak {output.max():.3f} MW")

which outputs

    capacity factor 0.223, peak 0.941 MW

Model
-----

For each hour, with solar position computed at the middle of the hour:

  1. Plane-of-array irradiance from GHI, DNI and DHI with the Perez model
     (`pvlib.irradiance.get_total_irradiance`), with missing diffuse and
     global values set to zero.

  2. Incidence angle modifier `pvlib.iam.physical` applied to the direct
     component only.

  3. SAPM cell temperature from the plane-of-array global irradiance, air
     temperature and wind speed (`pvlib.temperature.sapm_cell`). The wind
     speed is the weather `wind_mps` column, unless
     `PVSystem.wind_speed_mps` sets a constant.

  4. PVWatts DC power (`pvlib.pvsystem.pvwatts_dc`) of 1 MW, with no
     inverter clipping.

Caveats
-------

  - Weather without a `wind_mps` column (e.g., cached before `weather`
    added wind speed) uses `DEFAULT_WIND_MPS` with a warning, and missing
    hourly wind values are set to `DEFAULT_WIND_MPS`.

  - Night-time values are zero; the result is clipped at zero.

References
----------

  - https://github.com/slacgismo/regrow/blob/main/data/dg_solar_timeseries/run_pvwatts_dg.py

  - Dobos, A. P., *PVWatts Version 5 Manual*, NREL/TP-6A20-62641 (2014).
"""

from typing import NamedTuple
import datetime as dt
from warnings import warn

import pandas as pd
import pvlib
from pvlib.temperature import TEMPERATURE_MODEL_PARAMETERS

DEFAULT_WIND_MPS = 1.0
"""Wind speed used when the weather has none (m/s, assumption)"""

class PVSystem(NamedTuple):
    """PV system settings (defaults are the REGROW DG settings)"""

    tilt_deg:float = 20.0
    """Panel tilt from horizontal (degrees)"""

    azimuth_deg:float = 180.0
    """Panel azimuth clockwise from north (degrees)"""

    albedo:float = 0.2
    """Ground reflectance"""

    irradiance_model:str = "perez"
    """Diffuse transposition model (see `pvlib.irradiance.get_total_irradiance`)"""

    iam_n:float = 1.5
    """Refractive index of the physical incidence angle modifier"""

    temperature_model:tuple[str,str] = ("sapm","open_rack_glass_glass")
    """Cell temperature model family and parameter set"""

    gamma_pdc:float = -0.0047
    """Power temperature coefficient (1/degC)"""

    wind_speed_mps:float|None = None
    """Constant wind speed for cell temperature (m/s); `None` uses the
    weather `wind_mps` column"""

def pvwatts(
    weather:pd.DataFrame,
    lat:float,
    lon:float,
    system:PVSystem=PVSystem(),
    ) -> pd.Series:
    """Simulate the DC output of 1 MW of PV

    Arguments
    ---------

      - `weather`: hourly weather indexed by UTC hour-beginning timestamp,
        with the `weather.Weather` columns `temperature_degF`,
        `global_Wpms`, `direct_Wpms`, `diffuse_Wpms`, and `wind_mps`
        (optional, see `PVSystem.wind_speed_mps`)

      - `lat`: latitude (degrees north)

      - `lon`: longitude (degrees east)

      - `system`: PV system settings

    Returns
    -------

      - `pd.Series`: DC output (MW per MW of capacity, nonnegative) on the
        index of `weather`
    """
    for column in ["temperature_degF","global_Wpms","direct_Wpms","diffuse_Wpms"]:
        if column not in weather.columns:
            raise ValueError(f"weather has no {column=}")
    index = pd.DatetimeIndex(weather.index)
    middle = index + dt.timedelta(minutes=30)

    solpos = pvlib.solarposition.get_solarposition(middle,lat,lon)
    zenith = solpos["zenith"].values
    azimuth = solpos["azimuth"].values
    dni_extra = pvlib.irradiance.get_extra_radiation(middle).values
    airmass = pvlib.atmosphere.get_relative_airmass(zenith)

    poa = pvlib.irradiance.get_total_irradiance(
        system.tilt_deg,system.azimuth_deg,
        zenith,azimuth,
        weather["direct_Wpms"].values,weather["global_Wpms"].values,weather["diffuse_Wpms"].values,
        dni_extra=dni_extra,
        airmass=airmass,
        albedo=system.albedo,
        model=system.irradiance_model,
        )
    poa = pd.DataFrame(poa,index=index)
    poa["poa_diffuse"] = poa["poa_diffuse"].fillna(0.0)
    poa["poa_global"] = poa["poa_global"].fillna(0.0)
    poa["poa_direct"] = poa["poa_direct"].fillna(0.0)

    aoi = pvlib.irradiance.aoi(system.tilt_deg,system.azimuth_deg,zenith,azimuth)
    iam = pd.Series(pvlib.iam.physical(aoi,n=system.iam_n),index=index).fillna(0.0)
    transmitted = poa["poa_direct"] * iam + poa["poa_diffuse"]

    temperature_degC = (weather["temperature_degF"] - 32) / 1.8
    if system.wind_speed_mps is not None:
        wind_mps = system.wind_speed_mps
    elif "wind_mps" in weather.columns:
        wind_mps = weather["wind_mps"].fillna(DEFAULT_WIND_MPS)
    else:
        warn(f"weather has no wind speed, using {DEFAULT_WIND_MPS} m/s")
        wind_mps = DEFAULT_WIND_MPS
    family,key = system.temperature_model
    temp_cell = pvlib.temperature.sapm_cell(
        poa["poa_global"],
        temperature_degC,
        wind_mps,
        **TEMPERATURE_MODEL_PARAMETERS[family][key],
        )

    pdc = pvlib.pvsystem.pvwatts_dc(transmitted,temp_cell,1.0,system.gamma_pdc)
    return pd.Series(pdc,index=index,name="pdc_MWpMW").fillna(0.0).clip(lower=0.0)

def pvwatts_mix(
    weather:pd.DataFrame,
    lat:float,
    lon:float,
    orientations:list[tuple[float,float,float]],
    system:PVSystem=PVSystem(),
    ) -> pd.Series:
    """Simulate the DC output of 1 MW of PV split among orientations

    Arguments
    ---------

      - `weather`: hourly weather (see `pvwatts`)

      - `lat`: latitude (degrees north)

      - `lon`: longitude (degrees east)

      - `orientations`: `(tilt_deg,azimuth_deg,weight)` of each part of the
        capacity (e.g., `dgen.rooftop.Rooftop.orientations`); weights are
        normalized to sum to 1

      - `system`: other PV system settings (its tilt and azimuth are not
        used)

    Returns
    -------

      - `pd.Series`: DC output (MW per MW of capacity) on the index of
        `weather`
    """
    total = sum(x[2] for x in orientations)
    if not orientations or total <= 0:
        raise ValueError("orientations have no weight")
    result = None
    for tilt,azimuth,weight in orientations:
        output = pvwatts(weather,lat,lon,system._replace(tilt_deg=tilt,azimuth_deg=azimuth)) * (weight / total)
        result = output if result is None else result + output
    return result.rename("pdc_MWpMW")
