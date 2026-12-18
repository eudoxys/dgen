"""OEDI PV Rooftop county data

The `Rooftop` data frame summarizes, by county, the developable roof planes
of the NREL PV Rooftop Database (PVRDB, OEDI submission 4): the developable
roof area and its tilt in each aspect class, the share of the county
population that lives inside the lidar extent (`coverage`), and whether the
county counts as covered (`coverage >= Rooftop.COVERAGE`). `dgen.allocation`
uses the area of covered counties to allocate state DG, and `dgen.dg.DG`
uses their aspect mix and tilts as the PV orientation.

The PVRDB is organized by city and year of lidar collection
(`city_year` partitions, e.g., `sanfrancisco_ca_13`), not by county, and a
partition's state label does not always match where its buildings are
(e.g., `andrewsafb_dc_12` is in Maryland). So partitions are selected by
the bounding box of their lidar extent, each building is placed in the
county that holds the first vertex of its footprint, and the coverage is
the population of the 2020 Census block groups whose center of population
is inside the lidar extent of a partition that has developable planes. When
a city has several lidar years, only the one with the most developable
planes is used (later collections sometimes cover less area, e.g., San
Diego 2013 versus 2008).

Examples
--------

To get the OEDI summary of Alameda County CA use

    from dgen.rooftop import Rooftop
    print(Rooftop("CA").loc["06001",["coverage","covered","area_m2","total_area_m2"]])

which outputs

    coverage               0.824301
    covered                    True
    area_m2             47703657.79
    total_area_m2    57871617.70189
    Name: 06001, dtype: object

and to get its PV orientations (tilt, azimuth, weight) use

    for tilt,azimuth,weight in Rooftop.orientations("CA","Alameda"):
        print(f"{tilt:5.1f} {azimuth:5.0f} {weight:.3f}")

which outputs

     10.0   180 0.526
     26.1    90 0.072
     25.8   135 0.114
     26.3   180 0.094
     26.0   225 0.119
     26.0   270 0.075

The first line is the flat roofs (racked at `FLAT_TILT_DEG`).

Caveats
-------

  - The first build of a state downloads the plane attributes and building
    footprints of every partition whose extent touches the state (about
    1 GB for California) and takes several minutes; the county summary of
    each partition is cached. The partition index (`partitions`) reads every
    lidar extent once (about 1.6 GB, 5 minutes).

  - Some partitions have no developable planes (`losangeles_ca_07`,
    `washington_dc_09`), so their counties use the fallback allocation;
    `andrewsafb_dc_12` and `tampa_fl_13` have no extent table, so the convex
    hull of their buildings is used.

  - Lidar was collected from 2004 to 2014; the roof stock is assumed not to
    change since then.

  - Lidar extents of different cities can overlap; buildings in an overlap
    are then counted twice. Coverage is counted once per block group.

  - Aspect classes are 45-degree bins; the azimuth of a class is the center
    of its bin. Flat roofs (aspect 0) are modeled at `FLAT_TILT_DEG` facing
    south, as racked arrays.

References
----------

  - https://data.openei.org/submissions/4

  - https://github.com/openEDI/documentation/blob/main/PVROOFTOPS.md

  - https://www2.census.gov/geo/docs/reference/cenpop2020/blkgrp/
"""

import io
import re
import time
import logging
import urllib.error
import urllib.request
import urllib.parse
import zipfile

import pandas as pd
import pyarrow.parquet as pq

from cache import Cache
from fips import Counties

_logger = logging.getLogger(__file__)

BUCKET = "https://oedi-data-lake.s3.amazonaws.com"
"""OEDI data lake bucket URL"""

PREFIX = "pv-rooftop"
"""PVRDB prefix in the bucket"""

COUNTIES = "https://www2.census.gov/geo/tiger/GENZ2020/shp/cb_2020_us_county_500k.zip"
"""Census 2020 county boundaries"""

BLOCKGROUPS = "https://www2.census.gov/geo/docs/reference/cenpop2020/blkgrp/CenPop2020_Mean_BG.txt"
"""Census 2020 block group centers of population"""

ASPECTS = {0:None,1:0.0,2:45.0,3:90.0,4:135.0,5:180.0,6:225.0,7:270.0,8:315.0}
"""PVRDB aspect codes and their azimuth (degrees clockwise from north; 0 is flat)"""

FLAT_TILT_DEG = 10.0
"""Tilt of PV on flat roofs (degrees, racked facing south)"""

CACHE_VERSION = 1
"""@private Cache schema version (1: partition selection by plane count)"""

RETRIES = 5
"""@private Attempts per HTTP request before a network error is raised"""

RETRY_DELAY = 2.0
"""@private Seconds before the first retry of an HTTP request, doubled on each retry"""

def _urlread(request,timeout:float=120) -> bytes:
    """@private Read a URL, retrying transient network errors (resets, timeouts)

    Building the partition index makes hundreds of bucket requests, so a
    single connection reset must not abort it. HTTP errors other than
    429 and 5xx are raised at once.
    """
    for retry in range(RETRIES):
        try:
            with urllib.request.urlopen(request,timeout=timeout) as reply:
                return reply.read()
        except urllib.error.HTTPError as err:
            if (err.code != 429 and err.code < 500) or retry == RETRIES - 1:
                raise
            _logger.debug(f"retry {retry+1} of {getattr(request,'full_url',request)}: {err}")
        except OSError as err: # URLError, ConnectionResetError, timeouts
            if retry == RETRIES - 1:
                raise
            _logger.debug(f"retry {retry+1} of {getattr(request,'full_url',request)}: {err}")
        time.sleep(RETRY_DELAY * 2**retry)
    raise RuntimeError("unreachable")

class _HttpFile(io.RawIOBase):
    """@private Seekable read-only HTTP file using range requests"""

    BLOCK = 4 * 2**20

    def __init__(self,url:str,size:int):
        super().__init__()
        self.url = url
        self.size = size
        self.pos = 0
        self.blocks = {}

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self,offset,whence=io.SEEK_SET):
        if whence == io.SEEK_SET:
            self.pos = offset
        elif whence == io.SEEK_CUR:
            self.pos += offset
        else:
            self.pos = self.size + offset
        return self.pos

    def _block(self,n:int) -> bytes:
        if n not in self.blocks:
            start = n * self.BLOCK
            stop = min(start + self.BLOCK,self.size) - 1
            request = urllib.request.Request(self.url,headers={"Range":f"bytes={start}-{stop}"})
            self.blocks[n] = _urlread(request)
            if len(self.blocks) > 64: # keep memory bounded
                self.blocks.pop(next(iter(self.blocks)))
        return self.blocks[n]

    def read(self,size=-1):
        if size is None or size < 0:
            size = self.size - self.pos
        size = max(0,min(size,self.size - self.pos))
        result = bytearray()
        while len(result) < size:
            n,offset = divmod(self.pos,self.BLOCK)
            block = self._block(n)[offset:offset + size - len(result)]
            result += block
            self.pos += len(block)
        return bytes(result)

    def readinto(self,buffer):
        data = self.read(len(buffer))
        buffer[:len(data)] = data
        return len(data)

def _list(prefix:str) -> list[tuple[str,int]]:
    """@private List the objects (key, size) under a bucket prefix"""
    result,token = [],None
    while True:
        url = f"{BUCKET}/?list-type=2&prefix={urllib.parse.quote(prefix)}"
        if token:
            url += f"&continuation-token={urllib.parse.quote(token)}"
        text = _urlread(url).decode()
        result += [(k,int(s)) for k,s in re.findall(r"<Key>([^<]+)</Key>.*?<Size>(\d+)</Size>",text)]
        token = re.search(r"<NextContinuationToken>([^<]+)</NextContinuationToken>",text)
        if not token:
            return result
        token = token.group(1)

def _read(table:str,city_year:str,columns:list[str]) -> pd.DataFrame:
    """@private Read columns of a PVRDB table partition"""
    files = [(k,s) for k,s in _list(f"{PREFIX}/{table}/city_year={city_year}/") if k.endswith(".parquet")]
    data = []
    for key,size in files:
        source = pq.ParquetFile(_HttpFile(f"{BUCKET}/{key}",size))
        if source.metadata.num_rows > 0:
            data.append(source.read(columns=columns).to_pandas())
    return pd.concat(data,ignore_index=True) if data else pd.DataFrame(columns=columns)

def _rows(table:str,city_year:str) -> int:
    """@private Number of rows of a PVRDB table partition (reads only the file footers)"""
    files = [(k,s) for k,s in _list(f"{PREFIX}/{table}/city_year={city_year}/") if k.endswith(".parquet")]
    return sum(pq.ParquetFile(_HttpFile(f"{BUCKET}/{k}",s)).metadata.num_rows for k,s in files)

def _first_vertex(wkt:pd.Series) -> pd.DataFrame:
    """@private Longitude and latitude of the first vertex of WKT geometries"""
    xy = wkt.str.extract(r"\(+\s*(-?[\d.]+)\s+(-?[\d.]+)").astype(float)
    xy.columns = ["lon","lat"]
    return xy

def _extent(city_year:str):
    """@private Lidar extent of a partition (shapely geometry)

    The extent is the union of the `rasd` polygons, or the convex hull of the
    building footprints' first vertices when the partition has no `rasd`
    data (e.g., `andrewsafb_dc_12`, `tampa_fl_13`).
    """
    import shapely # pylint: disable=import-outside-toplevel
    extent = _read("rasd",city_year,["the_geom_4326"])
    if not extent.empty:
        shapes = shapely.force_2d(shapely.from_wkt(extent["the_geom_4326"].values))
        return shapely.make_valid(shapely.union_all(shapes))
    _logger.warning(f"PVRDB {city_year} has no lidar extent, using the convex hull of its buildings")
    points = _first_vertex(_read("buildings",city_year,["the_geom_4326"])["the_geom_4326"]).dropna()
    return shapely.convex_hull(shapely.multipoints(points[["lon","lat"]].values))

def _cached(name:str,builder,refresh:bool=False,**kwargs) -> pd.DataFrame:
    """@private Read a cached CSV or build and cache it"""
    cache = Cache(package="dgen",version=CACHE_VERSION,path=["oedi",name])
    if not refresh and cache.download():
        try:
            return pd.read_csv(cache.pathname,dtype={"FIPS":str,"GEOID":str},**kwargs)
        except Exception as err: # pylint: disable=broad-exception-caught
            cache.delete()
            _logger.debug(f"{cache=} {err}")
    data = builder()
    data.to_csv(cache.pathname,index=False,header=True,
        compression="gzip" if name.endswith(".gz") else None)
    return pd.read_csv(cache.pathname,dtype={"FIPS":str,"GEOID":str},**kwargs)

def _counties():
    """@private Census county polygons (GeoDataFrame with FIPS)"""
    import geopandas # pylint: disable=import-outside-toplevel
    cache = Cache(package="dgen",version=CACHE_VERSION,path=["oedi","cb_2020_us_county_500k.zip"])
    if not cache.download():
        content = _urlread(COUNTIES,timeout=300)
        with open(cache.pathname,"wb") as fh:
            fh.write(content)
    with zipfile.ZipFile(cache.pathname) as archive:
        name = [x for x in archive.namelist() if x.endswith(".shp")][0]
    data = geopandas.read_file(f"zip://{cache.pathname}!{name}")
    data["FIPS"] = data["STATEFP"] + data["COUNTYFP"]
    return data[["FIPS","geometry"]].to_crs("EPSG:4326")

def _bounds(fips:list[str]) -> tuple[float,float,float,float]:
    """@private Bounds (west, south, east, north) of counties"""
    shapes = _counties()
    return tuple(shapes[shapes["FIPS"].isin(fips)].total_bounds)

def _blockgroups() -> pd.DataFrame:
    """@private Census 2020 block group centers of population"""
    def build():
        data = pd.read_csv(BLOCKGROUPS,dtype=str,encoding="utf-8-sig")
        data["GEOID"] = data["STATEFP"] + data["COUNTYFP"] + data["TRACTCE"] + data["BLKGRPCE"]
        data["FIPS"] = data["STATEFP"] + data["COUNTYFP"]
        return data[["GEOID","FIPS","POPULATION","LATITUDE","LONGITUDE"]]
    return _cached("blockgroups.csv.gz",build)

def partitions(refresh:bool=False) -> pd.DataFrame:
    """Get the PVRDB partitions and the bounding boxes of their lidar extents

    Arguments
    ---------

      - `refresh`: rebuild the cached index (reads the `rasd` extents of
        every partition, about 1.6 GB, and the footers of the
        developable-planes files)

    Returns
    -------

      - `pd.DataFrame`: indexed by `city_year`, with the columns `city`,
        `state` (partition label), `year` (four digits), `planes` (number
        of developable planes), `selected` (whether it is the partition of
        its city with the most planes, latest year on ties, and has any),
        and the extent bounds `west`, `south`, `east`, `north` (degrees)
    """
    def build():
        prefixes = sorted({k.split("/")[2].split("=")[1]
            for k,_ in _list(f"{PREFIX}/developable-planes/") if "city_year=" in k})
        rows = []
        for city_year in prefixes:
            planes = _rows("developable-planes",city_year)
            west,south,east,north = _extent(city_year).bounds if planes else [float("nan")]*4
            city,state,year = city_year.rsplit("_",2)
            rows.append({"city_year":city_year,"city":city,"state":state.upper(),"year":2000+int(year),
                "planes":planes,"west":west,"south":south,"east":east,"north":north})
            _logger.debug(f"PVRDB {city_year} extent ok")
        data = pd.DataFrame(rows).sort_values(["planes","year"])
        best = data.groupby(["city","state"]).tail(1).index
        data["selected"] = data.index.isin(best) & (data["planes"] > 0)
        return data.sort_values("city_year")
    return _cached("partitions.csv",build,refresh=refresh,index_col=["city_year"])

def _summarize(city_year:str,refresh:bool=False) -> tuple[pd.DataFrame,pd.DataFrame]:
    """@private County summary and covered block groups of a partition (cached)"""
    def build_planes():
        import geopandas # pylint: disable=import-outside-toplevel
        planes = _read("developable-planes",city_year,["bldg_fid","slope","aspect","slopearea_m2"])
        buildings = _read("buildings",city_year,["bldg_fid","the_geom_4326"])
        points = _first_vertex(buildings["the_geom_4326"])
        points = geopandas.GeoDataFrame({"bldg_fid":buildings["bldg_fid"].values},
            geometry=geopandas.points_from_xy(points["lon"],points["lat"]),crs="EPSG:4326")
        located = geopandas.sjoin(points,_counties(),how="inner",predicate="within")
        located = located.drop_duplicates("bldg_fid").set_index("bldg_fid")["FIPS"]
        planes["FIPS"] = planes["bldg_fid"].map(located)
        unplaced = planes["FIPS"].isna().mean()
        if unplaced > 0.01:
            _logger.warning(f"PVRDB {city_year}: {unplaced:.1%} of planes are not in a county")
        planes = planes.dropna(subset=["FIPS"])
        planes["tilt_area"] = planes["slope"] * planes["slopearea_m2"]
        result = planes.groupby(["FIPS","aspect"]).agg(
            area_m2=("slopearea_m2","sum"),
            tilt_area=("tilt_area","sum"),
            planes=("slope","size"),
            ).reset_index()
        _logger.debug(f"PVRDB {city_year}: {len(planes)} planes in {result['FIPS'].nunique()} counties")
        return result
    def build_coverage():
        import shapely # pylint: disable=import-outside-toplevel
        shapes = _extent(city_year)
        west,south,east,north = shapes.bounds
        groups = _blockgroups()
        groups = groups[(groups["LONGITUDE"].between(west,east)) & (groups["LATITUDE"].between(south,north))]
        inside = shapely.contains_xy(shapes,groups["LONGITUDE"].values,groups["LATITUDE"].values)
        return groups.loc[inside,["GEOID"]]
    planes = _cached(f"{city_year}.csv.gz",build_planes,refresh=refresh)
    covered = _cached(f"{city_year}_blockgroups.csv.gz",build_coverage,refresh=refresh)
    return planes,covered

class Rooftop(pd.DataFrame):
    """OEDI PV Rooftop county summary data frame

    The data frame is indexed by county `FIPS` (every county of the state)
    and has the columns:

      - `population`: 2020 Census population (sum of block groups)

      - `covered_population`: population of the block groups inside a
        lidar extent

      - `coverage`: `covered_population / population`

      - `covered`: `coverage >= Rooftop.COVERAGE` and the county has
        developable planes

      - `area_m2`: developable roof area inside the lidar extents (sloped
        area, m²)

      - `total_area_m2`: estimated developable roof area of the whole
        county, `area_m2 / coverage` (`NaN` when not covered)

      - `area_{a}_m2`, `tilt_{a}_deg`: area and area-weighted mean slope of
        the planes in aspect class `a` (`ASPECTS`)
    """
    COVERAGE = 0.25
    """Minimum population coverage for a county to count as covered"""

    CACHEDIR = None
    """Folder in which data is cached (default is the `cache` package default)"""

    _data = {}

    def __init__(self,
        state:str,
        *,
        refresh:bool=False,
        ):
        """Construct the OEDI PV Rooftop summary of a state's counties

        Arguments
        ---------

          - `state`: state abbreviation

          - `refresh`: rebuild the cached partition summaries
        """
        if self.CACHEDIR:
            Cache.CACHEDIR = self.CACHEDIR
        if state not in self._data or refresh:
            self._data[state] = self._build(state,refresh)
        super().__init__(self._data[state].copy())

    @classmethod
    def _build(cls,state:str,refresh:bool) -> pd.DataFrame:
        """@private Build the state summary"""
        counties = Counties(state)
        fips = counties["FIPS"].tolist()
        groups = _blockgroups()
        groups = groups[groups["FIPS"].str[:2] == fips[0][:2]]
        west,south,east,north = _bounds(fips)
        index = partitions()
        index = index[index["selected"]
            & (index["west"] <= east) & (index["east"] >= west)
            & (index["south"] <= north) & (index["north"] >= south)]

        planes,covered = [],set()
        for city_year in index.index:
            summary,blocks = _summarize(city_year,refresh)
            summary = summary[summary["FIPS"].isin(fips)]
            if not summary.empty:
                planes.append(summary)
            covered |= set(blocks["GEOID"]) & set(groups["GEOID"])
        planes = pd.concat(planes) if planes else \
            pd.DataFrame(columns=["FIPS","aspect","area_m2","tilt_area","planes"])

        result = pd.DataFrame(index=pd.Index(fips,name="FIPS"))
        result["population"] = groups.groupby("FIPS")["POPULATION"].sum().astype(float)
        result["covered_population"] = groups[groups["GEOID"].isin(covered)]\
            .groupby("FIPS")["POPULATION"].sum().astype(float)
        result = result.fillna({"population":0.0,"covered_population":0.0})
        result["coverage"] = (result["covered_population"] / result["population"]).fillna(0.0).clip(upper=1.0)
        by_aspect = planes.groupby(["FIPS","aspect"])[["area_m2","tilt_area"]].sum()
        result["area_m2"] = by_aspect["area_m2"].groupby("FIPS").sum()
        result["area_m2"] = result["area_m2"].fillna(0.0)
        result["covered"] = (result["coverage"] >= cls.COVERAGE) & (result["area_m2"] > 0)
        result["total_area_m2"] = (result["area_m2"] / result["coverage"]).where(result["covered"])
        for aspect in ASPECTS:
            try:
                values = by_aspect.xs(aspect,level="aspect")
            except KeyError:
                values = pd.DataFrame(columns=["area_m2","tilt_area"],dtype=float)
            result[f"area_{aspect}_m2"] = values["area_m2"].reindex(result.index).fillna(0.0)
            result[f"tilt_{aspect}_deg"] = (values["tilt_area"] / values["area_m2"]).reindex(result.index)
        return result

    @classmethod
    def orientations(cls,
        state:str,
        county:str,
        ) -> list[tuple[float,float,float]]|None:
        """Get the PV orientations of a covered county

        Arguments
        ---------

          - `state`: state abbreviation

          - `county`: county name

        Returns
        -------

          - `list[tuple[float,float,float]]`: `(tilt_deg,azimuth_deg,weight)`
            for each aspect class with developable area, with weights that
            sum to 1; flat roofs are at `FLAT_TILT_DEG` facing south

          - `None`: the county is not covered
        """
        fips = Counties(state).set_index("COUNTY")["FIPS"].get(county)
        if fips is None:
            raise ValueError(f"{county=} is not valid in {state=}")
        data = cls(state).loc[fips]
        if not data["covered"] or data["area_m2"] <= 0:
            return None
        result = []
        for aspect,azimuth in ASPECTS.items():
            area = data[f"area_{aspect}_m2"]
            if area > 0:
                if azimuth is None:
                    result.append((FLAT_TILT_DEG,180.0,area / data["area_m2"]))
                else:
                    result.append((float(data[f"tilt_{aspect}_deg"]),azimuth,area / data["area_m2"]))
        return result

if __name__ == "__main__":

    import sys
    logging.basicConfig(level=logging.DEBUG if "--debug" in sys.argv else logging.INFO)
    for item in [x for x in sys.argv[1:] if not x.startswith("-")] or ["CA"]:
        print(Rooftop(item,refresh="--refresh" in sys.argv))
