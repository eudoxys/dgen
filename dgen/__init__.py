"""County-level hourly distributed generation (small-scale solar) from EIA-861M and PVWatts

Syntax
------

    dgen COMMAND [-h] [--version] [-d] [-w] [-S STATE] [-C COUNTY]
         [-Y YEAR[,YEAR...]] [-s SECTOR] [-R REGION] [-o OUTPUT] [--refresh]

Positional arguments
--------------------

  - `COMMAND`: `print` the hourly DG of a county, print its monthly
    `scaling` (simulation compared with EIA), or `compile` the DG of every
    county in a region

Optional arguments
------------------

  - `-C|--county COUNTY`: county name (`print`, `scaling`)

  - `-d|--debug`: enable debug logging and traceback on exceptions

  - `-h|--help`: show this help message and exit

  - `-o|--output OUTPUT`: write CSV to a file instead of printing it

  - `-R|--region REGION`: NERC regional entity (`compile`, default `WECC`)

  - `--refresh`: regenerate cached results

  - `-S|--state STATE`: state abbreviation (`print`, `scaling`)

  - `-s|--sector SECTOR`: only this sector's column (`residential`,
    `commercial`, `industrial`, or `other`)

  - `--version`: show the package version and exit

  - `-w|--warning`: enable warning messages from python

  - `-Y|--year YEAR[,YEAR...]`: years (default 2018)

Description
-----------

`dgen` estimates the hourly behind-the-meter distributed generation (DG) of
a US county, by sector, as a negative load. It is the county version of the
REGROW DG solar time series, which was built for WECC240 busses: the monthly
EIA-861M state small-scale PV capacity and generation are allocated to the
county, the hourly output of that capacity is simulated with PVWatts using
the county's NSRDB weather, and each month of the simulation is rescaled to
the allocated EIA generation. The allocation and the roof orientation come
from the NREL PV Rooftop Database (OEDI) for the counties its lidar covers,
and from housing units, floor area and a 20° south-facing roof elsewhere. The sectors are kept apart so that a sector's
DG can replace the ResStock (residential) or ComStock (commercial) PV in the
`loads` sector models (see `dgen.dg.DG.merge`).

Given a state, a county, and a year, `dgen.dg.DG` returns a data frame that
is expected to satisfy:

  1. **Shape.** One row per UTC hour of each year (8760, or 8784 in leap
     years), indexed by the tz-aware hour-beginning `timestamp`, with the
     columns listed under Data.

  2. **Sign.** Every value is zero or negative (DG is a negative load), so
     `elec_net_MW = elec_total_MW + elec_dg_MW`.

  3. **Sum.** `elec_dg_MW` is the sum of the four sector columns.

  4. **Energy.** For each local standard time month and sector, the DG
     energy is $-w$ times the EIA-861M state generation, where $w$ is the
     county share of that sector (`dgen.allocation.shares`).

  5. **Shape in time.** Within a month, each sector's DG is proportional to
     the PVWatts output at the county centroid of the county's OEDI roof
     orientation mix, or of a fixed 20° south-facing array when OEDI has no
     data for the county.

  6. **Repeatability.** Results are cached per county and year; the same
     inputs give the same output.

What is not promised
--------------------

  - The county share follows developable roof area (or housing units and
    floor area); it does not reflect differences in DG adoption between
    counties unless `weights` are given.

  - All sectors of a county use the same panel orientation, and the roof
    stock is that of the lidar year (2004 to 2014). Weather without wind
    speed (older cached or archived files) uses 1 m/s for cell
    temperature.

  - Wind and other non-solar DG are not included.

  - Months EIA has not yet published give `NaN` hours.

  - Validated only on Alameda County CA in 2018 (see
    `dgen/_validate/README.md`).

Data
----

  - `elec_dg_residential_MW`: residential DG (MW, $\\leq 0$)

  - `elec_dg_commercial_MW`: commercial DG (MW, $\\leq 0$)

  - `elec_dg_industrial_MW`: industrial DG (MW, $\\leq 0$)

  - `elec_dg_other_MW`: EIA state total not reported in a sector (MW,
    $\\leq 0$; zero in most states)

  - `elec_dg_MW`: total DG (MW, $\\leq 0$)

```mermaid
flowchart LR
    EIA[("EIA-861M<br/>small-scale PV")] -->|state MW, MWh by month| SSS[SmallScaleSolar]
    OEDI[("OEDI PV Rooftop<br/>lidar roof planes")] --> ROOF[Rooftop]
    CEN[("Census housing units,<br/>OEDI floor area")] --> ALLOC[shares]
    ROOF -->|roof area| ALLOC
    ROOF -->|tilt and aspect mix| PVW[pvwatts_mix]
    NSRDB[("NSRDB weather")] --> PVW
    SSS --> DG
    ALLOC -->|county share| DG
    PVW -->|MW per MW| DG
    DG -->|monthly rescale| OUT["elec_dg_{sector}_MW"]
    OUT --> MERGE["DG.merge → loads frames"]
```

Citation
--------

To cite this dataset or package use the following:

  - Chassin, David P., "County-level hourly distributed generation
    (small-scale solar) from EIA-861M and PVWatts" (2026). URL:
    https://www.eudoxys.com/dgen.
"""

try:
    import importlib.metadata
    __version__ = importlib.metadata.version("dgen")
except Exception: # pylint: disable=broad-exception-caught
    __version__ = "dev"

# re-export the public API
from dgen.dg import DG, SECTORS
from dgen.smallscale import SmallScaleSolar
from dgen.population import Population
from dgen.rooftop import Rooftop
from dgen.allocation import shares, HousingUnits, FloorArea
from dgen.pvwatts import PVSystem, pvwatts, pvwatts_mix
from dgen.cli import main
