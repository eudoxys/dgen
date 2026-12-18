# CLAUDE.md

Guidance for Claude when working in the `eudoxys/dgen` repository.
General Eudoxys package conventions are in the `eudoxys-package` skill; this
file records only what is specific to this package.

## What this is

`dgen` is a Python 3.12 package (alpha) that estimates the hourly
behind-the-meter solar distributed generation (DG) of a US county by sector,
as a negative load in MW. It is the county version of the REGROW DG solar
time series (`slacgismo/regrow`, `data/dg_solar_timeseries/`): EIA-861M
monthly state capacity and generation, allocated to the county by its
developable roof area from the OEDI PV Rooftop Database (housing units or
floor area where OEDI has no data), shaped hourly by PVWatts on the county's
NSRDB weather with the OEDI roof tilt and aspect mix (20° south otherwise),
and rescaled monthly to the allocated EIA generation. Its output is meant to
replace the ResStock/ComStock PV in the `loads` sector models.

- Docs site: https://www.eudoxys.com/dgen (pdoc from docstrings)
- Maintainer: David P. Chassin
- CLI entry point: `dgen` -> `dgen.cli:main`

## Where things are

- `MANIFEST.md`: map of every file, a task index, and what not to read.
  Read it first instead of listing folders.
- `DESIGN.md`: agreed design, numbered decisions, and planned modules. Follow
  its decisions; ask before departing from one.

Sibling Eudoxys dependencies: `eia` (`Form861m`, EIA-861M small-scale
solar), `fips` (`Counties`: validation, centroid, `TZOFFSET`, `FIPS`),
`weather` (`Weather`: NSRDB hourly weather), `cache` (local cache and the
Eudoxys data archives). `dgen` must not import `loads` (`loads` will import
`dgen`; DESIGN decision 12), so housing units and floor area readers are
duplicated in `dgen.allocation`.

External data: OEDI PV Rooftop (`s3://oedi-data-lake/pv-rooftop/`, read
with HTTP range requests in `dgen.rooftop`), OEDI 906 floor area, Census
housing units, population, block-group centers and county boundaries.

## Core conventions

- Data classes subclass `pd.DataFrame` and do their work in `__init__`
  (`SmallScaleSolar`, `Population`, `Rooftop`, `HousingUnits`,
  `FloorArea`, `DG`), as in `loads`.
- Cache-first: `Cache(package="dgen",version=CACHE_VERSION,path=[ST,COUNTY,...])`,
  read only after `cache.download()`, delete and rebuild on read errors,
  `CACHEDIR` class attribute and `refresh` argument. Results with
  non-default `weights`, `system` or `source`, and years with missing EIA
  months, are not cached.
- Columns: `elec_dg_{residential,commercial,industrial,other}_MW` and
  `elec_dg_MW` (their sum); every value $\leq 0$ (DG is a negative load,
  as in `loads`).
- Index: hourly, tz-aware UTC, hour-beginning, named `timestamp`.
- Months for the EIA rescaling are local standard time months (`fips`
  `TZOFFSET`); the leading UTC hours of a year that are local December of
  the previous year are counted in January.
- Location arguments are `state` (two letters) and `county` (as in
  `fips.Counties`, without "County"); `compile` columns are `"County ST"`.

## Style

- 4-space indent, no spaces after commas in calls (`f(a,b,c=1)`), as in
  `loads`.
- pdoc docstrings with dashed-underline sections; `@private` hides helpers.
- Module-level `_logger = logging.getLogger(__file__)`; DEBUG for cache
  hits/misses.

## Build, test, docs

```bash
python3.12 -m venv .venv && . .venv/bin/activate
pip install --upgrade pip && pip install -e . pytest
pytest -m "not network"   # fast, offline (synthetic inputs, a few seconds)
pytest                    # also EIA, Census and weather downloads
pytest --cov      # with coverage (pip install pytest-cov; config in pyproject.toml)
make docs
```

- The network tests download EIA-861M 2018, the Census county population
  and housing files, floor area, the Dover DE PVRDB partition, and Alameda
  CA 2018 weather; `test_dg.py::test_alameda_2018` also builds the
  California OEDI summary (about 1 GB and 5 minutes on an empty cache). Weather not in the Eudoxys data
  archive needs NSRDB credentials in `~/.nsrdb/credentials.json`.
- CI: `validate.yaml` (non-editable install, pylint, pytest with coverage);
  `deploy-pages.yaml` publishes the docs and coverage report.

## Known rough edges (don't "fix" silently; mention or ask)

- Cell temperature uses the weather `wind_mps`; weather files without it
  (WECC archive files, weather cached before eudoxys/weather#27) fall back
  to 1 m/s with a warning, and those results are not cached.
- Covered counties use one OEDI roof area and orientation mix for all
  sectors (OEDI has no building types).
- `Rooftop.COVERAGE` is 25% population coverage, confirmed by the
  maintainer (DESIGN decision 13); ask before changing it.
- Some PVRDB partitions are empty (`losangeles_ca_07`) or lack an extent
  table (`andrewsafb_dc_12`, `tampa_fl_13`); see DESIGN known issues.
- The monthly scaling factors are reported but not bounded; values far
  from 1 point at weather or capacity differences, not errors in the code.
- `loads` does not use `dgen` yet; `DG.merge` is the intended entry point.

## Working rules

- Never commit cache files or downloads (`dgen/.gitignore`).
- When a public signature or column changes, update the module docstring
  example (with real output), `dgen/__init__.py`, `README.md`, and
  `DESIGN.md` in the same PR.
- Update `MANIFEST.md` when adding, moving, or deleting files; run
  `python .github/check_manifest.py`.
- The conventional small case is Alameda CA 2018 (the smallest OEDI
  partition is `dover_de_09`). Don't run `compile`, `python3 -m dgen.dg`,
  or `python3 -m dgen.rooftop` for many states unprompted (hours of weather
  and lidar downloads).
