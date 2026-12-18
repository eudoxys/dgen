"""EIA-861M small-scale solar

The `SmallScaleSolar` data frame holds the monthly small-scale (behind the
meter) PV capacity and generation of US states by sector, as published by
EIA in the "Small scale PV estimate" workbooks of Form 861M. It automates
steps 1 to 4 of the REGROW procedure (download the yearly workbooks,
concatenate them, select the states, export them), which were manual.

Examples
--------

To get the 2018 California data use

    from dgen.smallscale import SmallScaleSolar
    print(SmallScaleSolar(2018,"CA")[["res_mw","tot_mw","res_mwh","tot_mwh"]].head(3))

which outputs

                       res_mw    tot_mw     res_mwh     tot_mwh
    month   state
    2018-01 CA       4162.804  6655.950  414336.817  685038.465
    2018-02 CA       4222.677  6748.276  460476.790  750579.748
    2018-03 CA       4301.335  6870.547  629467.197 1043844.638

To use a local copy of the data instead of downloading it, e.g., the REGROW
file `data/wecc_dg_solar.csv`, use

    SmallScaleSolar(2018,"CA",source="wecc_dg_solar.csv")

Caveats
-------

  - EIA estimates small-scale PV from utility reports and a model; values
    are revised, and the most recent months are preliminary.

  - In a few states (e.g., GA and VT) the total is larger than the sum of
    the residential, commercial and industrial values. `dgen.dg.DG` puts the
    difference in its `other` sector.

References
----------

  - https://www.eia.gov/electricity/data/eia861m/

  - https://github.com/slacgismo/regrow/blob/main/data/EIA861M_SmallScaleSolar.md
"""

import logging

import pandas as pd

from eia import Form861m

_logger = logging.getLogger(__file__)

class SmallScaleSolar(pd.DataFrame):
    """EIA-861M monthly small-scale solar data frame

    The data frame is indexed by `month` (a monthly `pd.Period`) and `state`
    (two-letter code), and has the capacity columns `res_mw`, `com_mw`,
    `ind_mw`, `tot_mw` (MW) and the generation columns `res_mwh`,
    `com_mwh`, `ind_mwh`, `tot_mwh` (MWh) of the residential, commercial,
    industrial and all sectors.
    """
    COLUMNS = ["res_mw","com_mw","ind_mw","tot_mw","res_mwh","com_mwh","ind_mwh","tot_mwh"]
    """Data columns"""

    FIRST_YEAR = 2017
    """First year of EIA-861M small-scale solar data"""

    _data = {}

    def __init__(self,
        year:int|list[int],
        state:str|list[str]|None=None,
        *,
        source:str|None=None,
        refresh:bool=False,
        ):
        """Construct an EIA-861M small-scale solar data frame

        Arguments
        ---------

          - `year`: year or list of years (2017 or later)

          - `state`: state or list of states (default all states)

          - `source`: local file (CSV or Excel) laid out as the EIA "Monthly
            Totals- States" sheet, i.e., the columns year, month, state, data
            status, the residential, commercial, industrial and total
            capacity (MW), then the same for generation (MWh). Numbers may
            contain thousands separators. The default `None` downloads the
            data from EIA with `eia.Form861m`.

          - `refresh`: download the EIA data again

        Raises
        ------

          - `ValueError`: a year is before 2017 or has no data
        """
        years = [year] if isinstance(year,int) else sorted(set(int(x) for x in year))
        for item in years:
            if item < self.FIRST_YEAR:
                raise ValueError(f"EIA-861M small-scale solar data starts in {self.FIRST_YEAR} ({item=})")
        if source is None:
            data = pd.concat([self._get_eia(x,refresh) for x in years])
        else:
            data = self._get_source(source,refresh)
            data = data[data.index.get_level_values("month").year.isin(years)]
        if state is not None:
            states = [state] if isinstance(state,str) else list(state)
            data = data[data.index.get_level_values("state").isin(states)]
        super().__init__(data.sort_index())

    @classmethod
    def _get_eia(cls,year:int,refresh:bool) -> pd.DataFrame:
        """@private Get a year of EIA-861M data from EIA"""
        if year not in cls._data or refresh:
            try:
                data = Form861m(year,refresh=refresh).reset_index()
            except (AssertionError,KeyError,ValueError) as err:
                raise ValueError(f"EIA-861M has no small-scale solar data for {year=} ({err})") from err
            data["month"] = pd.DatetimeIndex(data["timestamp"]).tz_localize(None).to_period("M")
            cls._data[year] = data.set_index(["month","state"])[cls.COLUMNS]
            _logger.debug(f"Form861m({year}) has {len(data)} rows")
        return cls._data[year]

    @classmethod
    def _get_source(cls,source:str,refresh:bool) -> pd.DataFrame:
        """@private Get EIA-861M data from a local file"""
        if source not in cls._data or refresh:
            if source.endswith((".xls",".xlsx")):
                data = pd.read_excel(source,sheet_name="Monthly Totals- States",
                    skiprows=3,header=None,dtype=str)
            else:
                data = pd.read_csv(source,encoding="utf-8-sig",dtype=str)
            data = data.iloc[:,:12]
            data.columns = ["year","month","state","status"] + cls.COLUMNS
            data = data.dropna(subset=["year","month","state"])
            data = data[pd.to_numeric(data["year"],errors="coerce").notna()].copy()
            for column in cls.COLUMNS:
                data[column] = pd.to_numeric(data[column].astype(str).str.replace(",",""),
                    errors="coerce").fillna(0.0)
            data["month"] = pd.PeriodIndex.from_fields(
                year=data["year"].astype(float).astype(int),
                month=data["month"].astype(float).astype(int),
                freq="M")
            data["state"] = data["state"].str.strip()
            cls._data[source] = data.set_index(["month","state"])[cls.COLUMNS]
        return cls._data[source]
