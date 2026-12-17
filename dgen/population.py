"""County population

The `Population` data frame holds the Census resident population estimates
of US counties from 2010 to 2024. `Population.share` gives the fraction of
the state population that lives in a county; `dgen.allocation.HousingUnits`
uses it for counties missing from the Census housing unit tables.

Examples
--------

To get the share of California's 2018 population in Alameda County use

    from dgen.population import Population
    print(round(Population.share("CA","Alameda",2018),5))

which outputs

    0.04226

Caveats
-------

  - Years before 2010 use 2010 and years after 2024 use 2024.

  - Connecticut reports planning regions instead of counties from 2022 on;
    for those years Connecticut shares come from 2021, the latest year that
    reports the counties listed by `fips`. Valdez-Cordova AK, split in 2019,
    is the sum of its successors (`SUCCESSORS`).

References
----------

  - https://www2.census.gov/programs-surveys/popest/datasets/2010-2020/counties/totals/

  - https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/counties/totals/
"""

import logging

import pandas as pd

from cache import Cache
from fips import Counties

_logger = logging.getLogger(__file__)

class Population(pd.DataFrame):
    """County population data frame

    The data frame is indexed by the five-digit county `FIPS` code and has
    one integer column per year (residents, July 1 estimates).
    """
    CACHEDIR = None
    """Folder in which the data is cached (default is the `cache` package default)"""

    SOURCES = {
        "https://www2.census.gov/programs-surveys/popest/datasets/2010-2020/counties/totals/co-est2020-alldata.csv":
            range(2010,2020),
        "https://www2.census.gov/programs-surveys/popest/datasets/2020-2024/counties/totals/co-est2024-alldata.csv":
            range(2020,2025),
    }
    """Census county population files and the years taken from each"""

    SUCCESSORS = {
        "02261":["02063","02066"], # Valdez-Cordova AK, split in 2019
    }
    """Counties listed by `fips` but replaced in the Census files, and the
    counties that replaced them (their population is summed)"""

    _data = None

    def __init__(self,
        state:str|None=None,
        *,
        refresh:bool=False,
        ):
        """Construct a county population data frame

        Arguments
        ---------

          - `state`: state abbreviation (default all states)

          - `refresh`: download the Census data again
        """
        data = self._get_data(refresh)
        if state is not None:
            fips = Counties(state)["FIPS"]
            data = data[data.index.str[:2] == fips.iloc[0][:2]]
        super().__init__(data)

    @classmethod
    def share(cls,
        state:str,
        county:str,
        year:int,
        ) -> float:
        """Get the share of a state's population that lives in a county

        Arguments
        ---------

          - `state`: state abbreviation

          - `county`: county name (as in `fips.Counties`)

          - `year`: year

        Returns
        -------

          - `float`: county population divided by the state population
            (sum of its Census counties) in the same year, or in the
            nearest year that reports the county
        """
        counties = Counties(state).set_index("COUNTY")["FIPS"]
        if county not in counties.index:
            raise ValueError(f"{county=} is not valid in {state=}")
        data = cls(state)
        fips = counties[county]
        if fips not in data.index and fips in cls.SUCCESSORS:
            data.loc[fips] = data.loc[cls.SUCCESSORS[fips]].sum(min_count=1)
            data = data.drop(cls.SUCCESSORS[fips])
        if fips not in data.index:
            raise ValueError(f"Census population estimates have no {state=} {county=} ({fips=})")
        # years in which the county is reported
        reported = [int(x) for x in data.columns if pd.notna(data.loc[fips,x])]
        nearest = min(reported,key=lambda x:(abs(x-year),-x))
        if nearest != year:
            _logger.debug(f"Population.share({state=},{county=},{year=}) uses {nearest}")
        return float(data.loc[fips,nearest] / data[nearest].sum())

    @classmethod
    def _get_data(cls,refresh:bool) -> pd.DataFrame:
        """@private Get the population table (cached)"""
        if cls._data is not None and not refresh:
            return cls._data
        if cls.CACHEDIR:
            Cache.CACHEDIR = cls.CACHEDIR
        cache = Cache(package="dgen",version=0,path=["population.csv.gz"])
        data = None
        if not refresh and cache.download():
            try:
                data = pd.read_csv(cache.pathname,index_col=[0],dtype={"FIPS":str})
                data.columns = [int(x) for x in data.columns]
                _logger.debug(f"{cache=} ok")
            except Exception as err: # pylint: disable=broad-exception-caught
                data = None
                cache.delete()
                _logger.debug(f"{cache=} {err}")
        if data is None:
            data = pd.concat([cls._read_source(url,years) for url,years in cls.SOURCES.items()],
                axis=1).sort_index()
            data.to_csv(cache.pathname,index=True,header=True,compression="gzip")
        cls._data = data
        return data

    @staticmethod
    def _read_source(url:str,years:range) -> pd.DataFrame:
        """@private Read a Census county population file"""
        data = pd.read_csv(url,encoding="latin-1",dtype={"SUMLEV":str,"STATE":str,"COUNTY":str})
        data = data[data["SUMLEV"] == "050"]
        data.index = pd.Index(data["STATE"] + data["COUNTY"],name="FIPS")
        data = data[[f"POPESTIMATE{x}" for x in years]]
        data.columns = list(years)
        return data.astype("Int64")
