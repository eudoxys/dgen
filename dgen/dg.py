"""County distributed generation

The `DG` data frame holds the hourly small-scale (behind-the-meter) solar
generation of a county by sector, as a negative load. It allocates the
monthly EIA-861M state data (`dgen.smallscale`) to the county by its
developable roof area from the OEDI PV Rooftop Database, or by its housing
units or floor area where OEDI has no data (`dgen.allocation`), simulates
its hourly output with PVWatts (`dgen.pvwatts`) using the OEDI roof tilts
and aspects of the county when available (`dgen.rooftop`), and rescales
each month of the simulation to the allocated EIA generation, following the
REGROW DG solar time series method for busses.

Examples
--------

To get the 2018 hourly DG of Alameda County CA use

    import pandas as pd
    from dgen import DG
    pd.set_option("display.width",None)
    pd.set_option("display.max_columns",None)
    data = DG("CA","Alameda",2018)
    print(data.loc["2018-06-21 18:00:00+00:00":].head(3).round(3).T)

which outputs

    timestamp               2018-06-21 18:00:00+00:00  2018-06-21 19:00:00+00:00  \\
    elec_dg_residential_MW                   -130.264                   -137.438
    elec_dg_commercial_MW                     -57.599                    -60.771
    elec_dg_industrial_MW                     -33.985                    -35.857
    elec_dg_other_MW                            0.000                      0.000
    elec_dg_MW                               -221.848                   -234.065

    timestamp               2018-06-21 20:00:00+00:00
    elec_dg_residential_MW                   -137.452
    elec_dg_commercial_MW                     -60.778
    elec_dg_industrial_MW                     -35.860
    elec_dg_other_MW                            0.000
    elec_dg_MW                               -234.090

The monthly comparison of the PVWatts simulation with EIA is

    print(data.scaling.loc["2018-06"].round(3))

which outputs

                 share  capacity_MW  simulated_MWh  actual_MWh  scaling
    sector                                                             
    commercial   0.047       80.941      17774.673   15263.555    0.859
    industrial   0.047       46.625      10238.854    9005.927    0.880
    other        0.047        0.000          0.000       0.000      NaN
    residential  0.042      188.924      41487.525   34519.486    0.832

To put the residential DG into a `loads` residential frame in place of the
ResStock PV use

    from loads.residential import Residential
    data = DG.merge(Residential("CA","Alameda"),"CA","Alameda",sector="residential")

To get the total DG of several counties as one column per county use

    from dgen.dg import compile
    compile([("CA","Alameda"),("CA","Contra Costa")],years=[2018])

Caveats
-------

  - Months are local standard time months. The first few UTC hours of a
    year are local December of the previous year; they are counted in
    January. The last few local hours of December fall in the next UTC
    year and are not included, so December energy is short by the
    generation of those hours (usually none, since they are at night).

  - Hours in months that EIA has not published are `NaN`, and the year is
    then not cached.

  - Weather without wind speed (see `dgen.pvwatts`) gives a result that is
    not cached, so it is rebuilt once the weather has wind speed.

  - A month with EIA generation but no simulated output (the sun is always
    below the horizon) cannot be shaped; that energy is dropped with a
    warning.

  - The allocation and PV settings are assumptions; see `DESIGN.md`.

References
----------

  - https://github.com/slacgismo/regrow/tree/main/data/dg_solar_timeseries
"""

import os
import sys
import logging
import datetime as dt
from warnings import warn

import numpy as np
import pandas as pd

from cache import Cache
from fips import Counties
from weather import Weather

from dgen.smallscale import SmallScaleSolar
from dgen.allocation import shares
from dgen.rooftop import Rooftop
from dgen.pvwatts import PVSystem, pvwatts_mix

_logger = logging.getLogger(__file__)

SECTORS = {
    "residential":"res",
    "commercial":"com",
    "industrial":"ind",
    "other":None,
}
"""Sectors and their EIA-861M column prefixes (`other` is the total less the others)"""

CACHE_VERSION = 2
"""@private Cache schema version (1: wind speed from the weather; 2: OEDI roofs, share column)"""

class DG(pd.DataFrame):
    """County distributed generation data frame

    The data frame is indexed by the UTC hour-beginning `timestamp` and has
    the columns `elec_dg_{sector}_MW` for each sector in `SECTORS` and
    their sum `elec_dg_MW`. All values are zero or negative.

    The `scaling` property holds the monthly comparison of the simulation
    with EIA.
    """
    CACHEDIR = None
    """Folder in which results are cached (default is the `cache` package default)"""

    COLUMNS = [f"elec_dg_{x}_MW" for x in SECTORS] + ["elec_dg_MW"]
    """Data columns"""

    _metadata = ["_scaling"]

    def __init__(self,
        state:str,
        county:str,
        year:int|list[int]=2018,
        *,
        weights:float|dict[str,float]|None=None,
        system:PVSystem=PVSystem(),
        source:str|None=None,
        rooftop:bool=True,
        refresh:bool=False,
        ):
        """Construct a county distributed generation data frame

        Arguments
        ---------

          - `state`: state abbreviation

          - `county`: county name (as in `fips.Counties`)

          - `year`: year or list of years (default 2018, the `loads`
            reference year)

          - `weights`: share of the state DG allocated to the county, either
            one value for all sectors or a dictionary of values by sector
            (missing sectors use the default); the default is
            `dgen.allocation.shares`

          - `system`: PV system settings (`dgen.pvwatts.PVSystem`); its tilt
            and azimuth are used only when the county has no OEDI roof data
            or `rooftop` is `False`

          - `source`: local EIA-861M data file (see `SmallScaleSolar`)

          - `rooftop`: use the OEDI PV Rooftop data (`dgen.rooftop`) for the
            default share and the PV orientations of covered counties; when
            `False`, the share uses housing units or floor area and the
            orientation is that of `system`

          - `refresh`: regenerate the cached results

        Returns
        -------

        The data frame has 8760 rows per year (8784 in leap years). Results
        with non-default `weights`, `system`, `source` or `rooftop` are not
        cached.

        Raises
        ------

          - `ValueError`: an argument is not valid
        """
        counties = Counties().set_index(["ST","COUNTY"])
        if (state,county) not in counties.index:
            raise ValueError(f"{state=} {county=} is not a valid county")
        years = [int(year)] if isinstance(year,(int,np.integer)) else sorted(set(int(x) for x in year))
        if not years:
            raise ValueError("no year given")
        if isinstance(weights,dict):
            bad = [x for x in weights if x not in SECTORS]
            if bad:
                raise ValueError(f"weights has invalid sector(s) {bad}")
        if not isinstance(system,PVSystem):
            raise ValueError(f"{system=} is not a PVSystem")
        info = counties.loc[(state,county)]
        cacheable = weights is None and system == PVSystem() and source is None and rooftop

        if self.CACHEDIR:
            Cache.CACHEDIR = self.CACHEDIR

        data,scaling = [],[]
        for item in years:
            result = self._get_year(state,county,info,item,weights,system,source,
                rooftop,refresh,cacheable)
            data.append(result[0])
            scaling.append(result[1])

        super().__init__(pd.concat(data))
        self._scaling = pd.concat(scaling)

    @property
    def scaling(self) -> pd.DataFrame:
        """Monthly comparison of the simulation with EIA

        The data frame is indexed by local `month` and `sector`, and has the
        columns `share` (county share of the state), `capacity_MW`
        (allocated EIA capacity), `simulated_MWh`
        (PVWatts output of that capacity), `actual_MWh` (allocated EIA
        generation), and `scaling`, the factor applied to the simulation
        (`actual_MWh / simulated_MWh`, `NaN` when either is zero or missing).
        """
        return self._scaling

    @classmethod
    def merge(cls, # pylint: disable=arguments-differ
        data:pd.DataFrame,
        state:str,
        county:str,
        sector:str|None=None,
        **kwargs,
        ) -> pd.DataFrame:
        """Put the county DG into a load data frame

        Arguments
        ---------

          - `data`: hourly data frame indexed by UTC timestamp, e.g., a
            `loads.residential.Residential`, `loads.commercial.Commercial`,
            `loads.total.Total` or `loads.estimator.Estimator` result

          - `state`: state abbreviation

          - `county`: county name

          - `sector`: sector whose DG is used (default `None` uses all
            sectors, i.e., `elec_dg_MW`)

          - `**kwargs`: other `DG` arguments (`weights`, `system`, `source`,
            `rooftop`, `refresh`)

        Returns
        -------

          - `pd.DataFrame`: a copy of `data` in which `elec_dg_MW` is
            replaced (or added) and, when `elec_total_MW` is present,
            `elec_net_MW` is set to `elec_total_MW + elec_dg_MW`
        """
        if sector is not None and sector not in SECTORS:
            raise ValueError(f"{sector=} is not valid")
        index = pd.DatetimeIndex(data.index)
        index = index.tz_localize("UTC") if index.tz is None else index.tz_convert("UTC")
        dg = cls(state,county,sorted(set(index.year)),**kwargs)
        column = "elec_dg_MW" if sector is None else f"elec_dg_{sector}_MW"
        result = data.copy()
        result["elec_dg_MW"] = dg[column].reindex(index).values
        if "elec_total_MW" in result.columns:
            result["elec_net_MW"] = result["elec_total_MW"] + result["elec_dg_MW"]
        return result

    @staticmethod
    def _year_range(year:int) -> pd.DatetimeIndex:
        """@private Hourly UTC index of a year"""
        return pd.date_range(f"{year}-01-01 00:00:00+00:00",
            f"{year}-12-31 23:00:00+00:00",freq="1h",name="timestamp")

    @classmethod
    def _get_year( # pylint: disable=too-many-arguments,too-many-positional-arguments
        cls,
        state:str,
        county:str,
        info:pd.Series,
        year:int,
        weights:float|dict|None,
        system:PVSystem,
        source:str|None,
        rooftop:bool,
        refresh:bool,
        cacheable:bool,
        ) -> tuple[pd.DataFrame,pd.DataFrame]:
        """@private Get a year of county DG and its scaling (cached)"""
        cache = Cache(package="dgen",version=CACHE_VERSION,path=[state,county,f"DG_{year}.csv.gz"])
        scache = Cache(package="dgen",version=CACHE_VERSION,path=[state,county,f"DG_{year}_scaling.csv"])
        if cacheable and not refresh and cache.download() and scache.download():
            try:
                data = pd.read_csv(cache.pathname,index_col=[0],parse_dates=[0])
                data.index = pd.DatetimeIndex(data.index).tz_convert("UTC")
                data.index.name = "timestamp"
                scaling = pd.read_csv(scache.pathname,index_col=[0,1])
                scaling.index = scaling.index.set_levels(
                    pd.PeriodIndex(scaling.index.levels[0],freq="M"),level=0)
                _logger.debug(f"{cache=} ok")
                return data[cls.COLUMNS],scaling
            except Exception as err: # pylint: disable=broad-exception-caught
                cache.delete()
                scache.delete()
                _logger.debug(f"{cache=} {err}")

        data,scaling,complete = cls._build(state,county,info,year,weights,system,source,rooftop)

        # incomplete years (missing EIA months or weather without wind
        # speed) are not cached so they are rebuilt later
        if cacheable and complete and data.notna().all().all():
            data.to_csv(cache.pathname,index=True,header=True,compression="gzip")
            scaling.to_csv(scache.pathname,index=True,header=True)
        return data,scaling

    @classmethod
    def _build( # pylint: disable=too-many-arguments,too-many-positional-arguments,too-many-locals
        cls,
        state:str,
        county:str,
        info:pd.Series,
        year:int,
        weights:float|dict|None,
        system:PVSystem,
        source:str|None,
        rooftop:bool,
        ) -> tuple[pd.DataFrame,pd.DataFrame,bool]:
        """@private Build a year of county DG, its scaling, and whether the weather has wind speed"""
        index = cls._year_range(year)

        # local standard time month of each hour, clipped to the year
        local = (index + dt.timedelta(hours=float(info["TZOFFSET"]))).tz_localize(None)
        local = local.where(local.year == year,pd.Timestamp(year=year,month=1,day=1))
        month = local.to_period("M")
        months = pd.period_range(f"{year}-01",f"{year}-12",freq="M")

        # per-unit PV output of the county
        weather = Weather(state,county,year=year)
        weather.index = pd.DatetimeIndex(weather.index).tz_convert("UTC")
        weather = weather[~weather.index.duplicated()].reindex(index).interpolate(limit=3)
        irradiance = ["global_Wpms","direct_Wpms","diffuse_Wpms"]
        weather[irradiance] = weather[irradiance].fillna(0.0)
        weather["temperature_degF"] = weather["temperature_degF"].interpolate(limit_direction="both")
        complete = "wind_mps" in weather.columns or system.wind_speed_mps is not None
        orientations = Rooftop.orientations(state,county) if rooftop else None
        if orientations is None:
            orientations = [(system.tilt_deg,system.azimuth_deg,1.0)]
        output = pvwatts_mix(weather,float(info["LAT"]),float(info["LON"]),orientations,system)
        simulated = output.groupby(month).sum().reindex(months).fillna(0.0) # MWh per MW

        # monthly state data
        eia = SmallScaleSolar(year,state,source=source)
        eia = eia.droplevel("state").reindex(months) if len(eia) else \
            pd.DataFrame(np.nan,index=months,columns=SmallScaleSolar.COLUMNS)
        missing = eia.index[eia["tot_mwh"].isna()]
        if len(missing):
            warn(f"EIA-861M has no {state} data for {', '.join(str(x) for x in missing)}")

        defaults = None
        data,scaling = {},[]
        for sector,prefix in SECTORS.items():
            if weights is None or (isinstance(weights,dict) and sector not in weights):
                if defaults is None:
                    defaults = shares(state,year,rooftop=rooftop).loc[info["FIPS"]]
                share = cls._check(sector,defaults[sector])
            else:
                share = cls._check(sector,weights[sector] if isinstance(weights,dict) else weights)
            if prefix is None:
                capacity = eia["tot_mw"] - eia[[f"{x}_mw" for x in SECTORS.values() if x]].sum(axis=1)
                energy = eia["tot_mwh"] - eia[[f"{x}_mwh" for x in SECTORS.values() if x]].sum(axis=1)
                if (energy < -1.0).any():
                    _logger.warning(f"{state} EIA-861M sector generation exceeds total, other set to zero")
                capacity = capacity.where(eia["tot_mw"].isna(),capacity.clip(lower=0.0))
                energy = energy.where(eia["tot_mwh"].isna(),energy.clip(lower=0.0))
            else:
                capacity = eia[f"{prefix}_mw"]
                energy = eia[f"{prefix}_mwh"]
            capacity = share * capacity
            energy = share * energy
            sim_mwh = capacity * simulated
            factor = (energy / sim_mwh).where((sim_mwh > 0) & (energy > 0))
            dropped = (energy > 0) & (simulated <= 0)
            if dropped.any():
                warn(f"{state} {county} {sector} has EIA generation but no simulated "
                    f"output in {', '.join(str(x) for x in months[dropped.values])}")
            # hourly shape: allocated EIA energy spread over the month by the PV output
            total = simulated.reindex(month).values
            per_unit = np.divide(output.values,total,out=np.zeros(len(total)),where=total > 0)
            hourly = per_unit * energy.reindex(month).values
            data[f"elec_dg_{sector}_MW"] = 0.0 - hourly
            scaling.append(pd.DataFrame({
                "month":months,
                "sector":sector,
                "share":share,
                "capacity_MW":capacity.values,
                "simulated_MWh":sim_mwh.values,
                "actual_MWh":energy.values,
                "scaling":factor.values,
                }))

        data = pd.DataFrame(data,index=index)
        data["elec_dg_MW"] = data[[f"elec_dg_{x}_MW" for x in SECTORS]].sum(axis=1,min_count=len(SECTORS))
        data = data.round(6).clip(upper=0.0)
        scaling = pd.concat(scaling).set_index(["month","sector"]).sort_index()
        return data[cls.COLUMNS],scaling,complete

    @staticmethod
    def _check(sector:str,value:float) -> float:
        """@private Check a county share"""
        value = float(value)
        if not 0.0 <= value <= 1.0:
            raise ValueError(f"{sector} weight {value=} is not between 0 and 1")
        return value

def compile( # pylint: disable=redefined-builtin
    counties:list[tuple[str,str]]|str="WECC",
    years:list[int]|tuple[int,...]=(2018,),
    sector:str|None=None,
    target:str|None=None,
    refresh:bool=False,
    ) -> pd.DataFrame|None:
    """Compile the hourly DG of many counties

    Arguments
    ---------

      - `counties`: list of `(state,county)` tuples, or a NERC regional
        entity name (`fips.Counties` `RO` column, e.g., `"WECC"`)

      - `years`: years to compile

      - `sector`: sector to compile (default `None` compiles `elec_dg_MW`)

      - `target`: output CSV file name (`None` returns the data frame)

      - `refresh`: regenerate the cached county results

    Returns
    -------

      - `pd.DataFrame`: one `County ST` column per county (MW, zero or
        negative), when `target` is `None`; counties that fail are skipped
        with a warning. Note that `loads.calibrate.Calibrate` expects
        nonnegative DG, so pass it the negative of this result.
    """
    if isinstance(counties,str):
        selected = Counties()
        selected = selected[selected["RO"] == counties]
        if selected.empty:
            raise ValueError(f"{counties=} is not a valid regional entity")
        counties = list(zip(selected["ST"],selected["COUNTY"]))
    column = "elec_dg_MW" if sector is None else f"elec_dg_{sector}_MW"
    if column not in DG.COLUMNS:
        raise ValueError(f"{sector=} is not valid")
    result = {}
    for state,county in counties:
        try:
            result[f"{county} {state}"] = DG(state,county,list(years),refresh=refresh)[column]
            _logger.info(f"{state} {county} ok")
        except Exception as err: # pylint: disable=broad-exception-caught
            warn(f"{state} {county} failed ({err})")
    if not result:
        raise ValueError("no county DG could be compiled")
    result = pd.DataFrame(result)
    result.index.name = "timestamp"
    if target is None:
        return result
    result.to_csv(target,index=True,header=True,
        compression="gzip" if target.endswith(".gz") else None)
    return None

if __name__ == "__main__":

    # rebuild the cache of every WECC county for 2018 through last year
    logging.basicConfig(level=logging.DEBUG if "--debug" in sys.argv else logging.INFO)
    compile("WECC",years=range(2018,dt.datetime.now().year),
        refresh="--refresh" in sys.argv,
        target=os.devnull)
