"""County allocation of state DG

The `shares` function gives the share of a state's small-scale solar that
`dgen.dg.DG` allocates to each county, by sector. Counties covered by the
OEDI PV Rooftop Database (`dgen.rooftop.Rooftop`) are weighted by their
estimated developable roof area. Other counties are weighted by their
housing units (`HousingUnits`, residential sector) or their commercial floor
area (`FloorArea`, commercial, industrial and other sectors), converted to
roof area with the ratio of roof area to housing units (or floor area) of
the state's covered counties.

Examples
--------

To get the 2018 shares of the counties of Delaware use

    import pandas as pd
    from dgen.allocation import shares
    pd.set_option("display.width",None)
    print(shares("DE",2018).round(4))

which outputs

           residential  commercial  industrial   other    method  housing_units  floor_area_sf  roof_area_m2
    FIPS                                                                                                    
    10001       0.1622      0.1573      0.1573  0.1573      oedi        73011.0     32171300.0  8.160135e+06
    10003       0.5199      0.7101      0.7101  0.7101  fallback       234027.0    145233500.0           NaN
    10005       0.3179      0.1326      0.1326  0.1326  fallback       143093.0     27108300.0           NaN

Kent County (Dover lidar) is covered; New Castle and Sussex use housing
units and floor area converted to roof area with Kent's ratios.

Method
------

For county $c$ in state $s$ and sector $k$, the weight is

$$
W_{ck} = \\begin{cases}
    R_c & \\text{if } c \\text{ is covered by OEDI} \\\\
    r_{sk} X_{ck} & \\text{otherwise}
\\end{cases}
$$

where $R_c$ is the estimated developable roof area of the county
(`Rooftop.total_area_m2`), $X_{ck}$ is the housing units ($k$ residential)
or the commercial floor area (other sectors) of the county, and
$r_{sk} = \\sum_{c\\,\\text{covered}} R_c / \\sum_{c\\,\\text{covered}} X_{ck}$
(1 when no county of the state is covered, since it then cancels). The share
is $w_{ck} = W_{ck} / \\sum_{c \\in s} W_{ck}$.

Caveats
-------

  - OEDI does not give building types, so covered counties use the same
    roof area for every sector.

  - Floor area is the 2019 commercial building inventory less apartments;
    there is no industrial floor area, so the industrial and other sectors
    use the commercial floor area.

  - Housing units are the Census estimates for 2020 to 2024 (other years
    use the nearest). Counties missing from the Census tables (Connecticut,
    which reports planning regions, and Valdez-Cordova AK, split in 2019)
    share the housing units of the rows that are not counties in proportion
    to their population (`dgen.population.Population`).

References
----------

  - https://data.openei.org/submissions/906

  - https://www2.census.gov/programs-surveys/popest/tables/2020-2024/housing/totals/
"""

import logging

import pandas as pd

from cache import Cache
from fips import Counties, State

from dgen.population import Population
from dgen.rooftop import Rooftop

_logger = logging.getLogger(__file__)

SECTORS = ["residential","commercial","industrial","other"]
"""Sectors (same as `dgen.dg.SECTORS`)"""

class HousingUnits(pd.DataFrame):
    """County housing units data frame

    The data frame is indexed by county `FIPS` and has one column per year
    (2020 to 2024).
    """
    SOURCE = "https://www2.census.gov/programs-surveys/popest/tables/2020-2024/housing/totals/CO-EST2024-HU-{fips}.xlsx"
    """Census county housing unit estimates (one workbook per state)"""

    NAMES = "https://www2.census.gov/geo/docs/reference/codes2020/national_county2020.txt"
    """Census 2020 county names and codes"""

    _data = {}

    def __init__(self,state:str,*,refresh:bool=False):
        """Construct the housing units of a state's counties

        Arguments
        ---------

          - `state`: state abbreviation

          - `refresh`: download the Census data again
        """
        if state not in self._data or refresh:
            cache = Cache(package="dgen",version=0,path=["housing",f"{state}.csv"])
            data = None
            if not refresh and cache.download():
                try:
                    data = pd.read_csv(cache.pathname,index_col=[0],dtype={"FIPS":str})
                except Exception as err: # pylint: disable=broad-exception-caught
                    cache.delete()
                    _logger.debug(f"{cache=} {err}")
            if data is None:
                data = self._download(state)
                data.to_csv(cache.pathname,index=True,header=True)
            data.columns = [int(x) for x in data.columns]
            self._data[state] = data
        super().__init__(self._data[state].copy())

    @classmethod
    def _download(cls,state:str) -> pd.DataFrame:
        """@private Read the Census workbook of a state"""
        fips = State(ST=state).FIPS
        data = pd.read_excel(cls.SOURCE.format(fips=fips),header=None,skiprows=4)
        data = data[data[0].astype(str).str.startswith(".")]
        data.index = data[0].str[1:].str.rsplit(",",n=1).str[0].str.strip()
        data = data[[2,3,4,5,6]]
        data.columns = list(range(2020,2025))
        names = pd.read_csv(cls.NAMES,sep="|",dtype=str)
        names = names[names["STATEFP"] == fips]
        names = dict(zip(names["COUNTYNAME"],names["STATEFP"] + names["COUNTYFP"]))
        # rows that are not 2020 counties (e.g., Connecticut planning regions) keep their name
        data.index = pd.Index([names.get(x,x) for x in data.index],name="FIPS")
        return data.astype(float)

    @classmethod
    def get(cls,state:str,year:int) -> pd.Series:
        """Get the housing units of every county of a state

        Arguments
        ---------

          - `state`: state abbreviation

          - `year`: year (the nearest available year is used)

        Returns
        -------

          - `pd.Series`: housing units indexed by the `fips.Counties` FIPS
            codes of the state; counties missing from the Census table share
            the housing units of the rows that are not counties (e.g.,
            Connecticut planning regions) in proportion to their population
        """
        data = cls(state)
        nearest = min(data.columns,key=lambda x:(abs(x-year),-x))
        counties = Counties(state)
        result = data[nearest].reindex(counties["FIPS"].values)
        missing = result.isna()
        if missing.any():
            remainder = data[nearest].sum() - result.sum()
            population = pd.Series([Population.share(state,x,year) for x in counties.loc[missing.values,"COUNTY"]],
                index=result.index[missing])
            result[missing] = remainder * population / population.sum()
            _logger.debug(f"HousingUnits.get({state=},{year=}) uses population for {list(population.index)}")
        return result.fillna(0.0)

class FloorArea(pd.DataFrame):
    """County commercial floor area data frame

    The data frame is indexed by county `FIPS` and has the column
    `floor_area_sf`, the 2019 commercial floor area other than apartments
    (square feet).
    """
    SOURCE = "https://data.openei.org/files/906/2019%20Commercial%20Building%20Inventory%20-%20{region}.xlsb"
    """OEDI commercial building inventory (one workbook per region)"""

    REGIONS = {
        "West":["AK","AZ","CA","CO","HI","ID","MT","NM","NV","OR","UT","WA","WY"],
        "Midwest":["IA","IL","IN","KS","MI","MN","MO","ND","NE","OH","SD","WI"],
        "Northeast":["CT","MA","ME","NH","NJ","NY","PA","RI","VT"],
        "South Atlantic":["DC","DE","FL","GA","MD","NC","SC","VA","WV"],
        "South Central":["AL","AR","KY","LA","MS","OK","TN","TX"],
    }
    """Workbook regions and their states"""

    _data = {}

    def __init__(self,state:str,*,refresh:bool=False):
        """Construct the commercial floor area of a state's counties

        Arguments
        ---------

          - `state`: state abbreviation

          - `refresh`: download the OEDI data again
        """
        region = [x for x,y in self.REGIONS.items() if state in y]
        if not region:
            raise ValueError(f"{state=} has no floor area data")
        region = region[0]
        if region not in self._data or refresh:
            cache = Cache(package="dgen",version=0,path=["floorarea",f"{region.replace(' ','_')}.csv.gz"])
            data = None
            if not refresh and cache.download():
                try:
                    data = pd.read_csv(cache.pathname,dtype={"FIPS":str})
                except Exception as err: # pylint: disable=broad-exception-caught
                    cache.delete()
                    _logger.debug(f"{cache=} {err}")
            if data is None:
                data = pd.read_excel(self.SOURCE.format(region=region.replace(" ","%20")),
                    sheet_name="County",engine="calamine",
                    usecols=["statecode","countyid","doe_prototype","area_sum"]).dropna()
                data = data[data["doe_prototype"] != "apartment"]
                data["FIPS"] = [f"{int(x):05d}" for x in data["countyid"]]
                data = data.groupby(["statecode","FIPS"])["area_sum"].sum().reset_index()
                data.columns = ["ST","FIPS","floor_area_sf"]
                data.to_csv(cache.pathname,index=False,header=True,compression="gzip")
            self._data[region] = data
        data = self._data[region]
        super().__init__(data[data["ST"] == state].set_index("FIPS")[["floor_area_sf"]])

    @classmethod
    def get(cls,state:str) -> pd.Series:
        """Get the commercial floor area (sf) of every county of a state (0 when missing)"""
        fips = Counties(state)["FIPS"]
        return cls(state)["floor_area_sf"].reindex(fips.values).fillna(0.0).astype(float)

def shares(
    state:str,
    year:int,
    *,
    rooftop:bool=True,
    ) -> pd.DataFrame:
    """Get the county shares of a state's DG by sector

    Arguments
    ---------

      - `state`: state abbreviation

      - `year`: year (for housing units)

      - `rooftop`: use the OEDI PV Rooftop data for covered counties (when
        `False` every county is weighted by housing units or floor area)

    Returns
    -------

      - `pd.DataFrame`: indexed by county `FIPS`, with one share column per
        sector (each sums to 1 over the state), `method` (`"oedi"` or
        `"fallback"`), `housing_units`, `floor_area_sf`, and `roof_area_m2`
        (estimated developable roof area of covered counties)
    """
    units = HousingUnits.get(state,year)
    floor = FloorArea.get(state)
    result = pd.DataFrame({"housing_units":units,"floor_area_sf":floor})
    result.index.name = "FIPS"
    if rooftop:
        roofs = Rooftop(state)
        covered = roofs["covered"].reindex(result.index).fillna(False).astype(bool)
        result["roof_area_m2"] = roofs["total_area_m2"].reindex(result.index).where(covered)
    else:
        covered = pd.Series(False,index=result.index)
        result["roof_area_m2"] = float("nan")
    result["method"] = covered.map({True:"oedi",False:"fallback"})
    for sector in SECTORS:
        basis = result["housing_units"] if sector == "residential" else result["floor_area_sf"]
        if covered.any() and basis[covered].sum() > 0:
            ratio = result.loc[covered,"roof_area_m2"].sum() / basis[covered].sum()
        else:
            ratio = 1.0
        weight = (ratio * basis).where(~covered,result["roof_area_m2"])
        total = weight.sum()
        if total <= 0:
            raise ValueError(f"{state} has no {sector} allocation basis")
        result[sector] = weight / total
    return result[SECTORS + ["method","housing_units","floor_area_sf","roof_area_m2"]]
