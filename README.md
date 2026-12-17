[![Validation](https://github.com/eudoxys/dgen/actions/workflows/validate.yaml/badge.svg)](https://github.com/eudoxys/dgen/actions/workflows/validate.yaml)
[![Documentation](https://github.com/eudoxys/dgen/actions/workflows/deploy-pages.yaml/badge.svg)](https://github.com/eudoxys/dgen/actions/workflows/deploy-pages.yaml)
[![Coverage](https://img.shields.io/endpoint?url=https%3A%2F%2Fwww.eudoxys.com%2Fdgen%2Fcoverage%2Fbadge.json)](https://www.eudoxys.com/dgen/coverage/)

County-level hourly distributed generation (small-scale solar) from EIA-861M and PVWatts

`dgen` estimates the hourly behind-the-meter solar generation of a US
county by sector (residential, commercial, industrial), as a negative load
in MW. It allocates the monthly EIA-861M state small-scale PV capacity and
generation to the county, simulates its hourly output with PVWatts using the
county's NSRDB weather, and rescales each month to the allocated EIA
generation. This is the county version of the REGROW DG solar time series
for WECC240 busses (`slacgismo/regrow`, `data/dg_solar_timeseries`). It is
meant to supply the DG of the `loads` sector models in place of the ResStock
and ComStock PV.

# Documentation

See https://www.eudoxys.com/dgen

# Installation

Install using Eudoxys Package Manager:

    pip install --upgrade eudoxys
    epm install dgen

Install using `pip`:

    pip install git+https://github.com/eudoxys/dgen

Actual weather comes from the NSRDB through the `weather` package. Counties
whose weather is not in the Eudoxys data archive need NSRDB credentials in
`~/.nsrdb/credentials.json` (see https://www.eudoxys.com/weather).

# Maintenance

## Update docs

    make docs

## Run tests

    pip install -e . pytest
    pytest -m "not network"   # fast, offline
    pytest                    # also downloads EIA, Census and weather data

See [`dgen/_test/README.md`](dgen/_test/README.md).

## Test coverage

    pip install pytest-cov
    pytest --cov --cov-report=html   # report in htmlcov/

CI measures coverage on every push and pull request to `main` (job summary
and `coverage-report` artifact of the Validation workflow). The report for
`main` is published at https://www.eudoxys.com/dgen/coverage/ and feeds
the Coverage badge above.

## Cache build

Results are cached per county and year in
`CACHEDIR/dgen/0/ST/COUNTY/DG_YEAR.csv.gz`. To build the cache for every
WECC county from 2018 to last year (slow: one weather year per county and
year) run

    python3 -m dgen.dg [--refresh] [--debug]

Use `cache clear` to delete the cache.

# Examples

## Command line

    dgen scaling -S CA -C Alameda -Y 2018 -s residential

outputs the monthly comparison of the PVWatts simulation with EIA

                         capacity_MW  simulated_MWh    actual_MWh   scaling
    month   sector                                                         
    2018-01 residential   175.916805   14802.323321  17509.546237  1.182892
    2018-02 residential   178.446991   25656.017296  19459.385009  0.758473
    ...
    2018-12 residential   207.889151   19772.802030  19823.797285  1.002579

and

    dgen print -S CA -C Alameda -Y 2018 -o alameda_dg.csv

writes the hourly DG of all sectors to `alameda_dg.csv`.

## Python

    from dgen import DG
    print(DG("CA","Alameda",2018).sum().round(0))

outputs the annual energy (MWh, negative) of each sector

    elec_dg_residential_MW   -331792.0
    elec_dg_commercial_MW    -134716.0
    elec_dg_industrial_MW     -79424.0
    elec_dg_other_MW               0.0
    elec_dg_MW               -545932.0
    dtype: float64

To replace the ResStock PV in a `loads` residential frame use

    from loads.residential import Residential
    data = DG.merge(Residential("CA","Alameda"),"CA","Alameda",sector="residential")
