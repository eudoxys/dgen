Testing
-------

From the repository root:

	python3 -m venv .venv
	. .venv/bin/activate
	python3 -m pip install --upgrade pip
	pip install -e . pytest
	pytest                    # all tests
	pytest -m "not network"   # fast tests only (no network, a few seconds)

Coverage (settings in `pyproject.toml` under `[tool.coverage.*]`):

	pip install pytest-cov
	pytest --cov --cov-report=term --cov-report=html   # report in htmlcov/

CI runs the tests with coverage; the report for `main` is published at
https://www.eudoxys.com/dgen/coverage/. Coverage is informational.

The fast tests use the `offline` fixture (`conftest.py`), which replaces
the weather, EIA, allocation and roof inputs of `dgen.dg` with the
synthetic ones in `synthetic.py` (clear-sky weather at the Alameda CA
centroid, fixed EIA values, a share of 0.1, no OEDI roofs), points the cache
at a temporary
folder, and turns off the cache archives.

The network tests (marked `network`) download EIA-861M 2018 (about 1 MB),
the Census county population and housing unit files (about 7 MB), the OEDI
floor area of the West region (20 MB), the PVRDB partition index (reads
about 1.6 GB of lidar extents), the Dover DE and California PVRDB partitions
(about 1 GB, several minutes), and the 2018 NSRDB weather
of Alameda CA (from the Eudoxys data archive, or from the NSRDB, which
needs credentials in `~/.nsrdb/credentials.json`; see `weather`). They take
10 to 15 minutes on an empty cache and seconds once cached.

Environment variables:

  - `DGEN_CACHEDIR`: cache folder (default: the `cache` package default)

test_dg.py
----------

`dgen.dg.DG`, `DG.merge`, and `compile`: shape, UTC index, leap years, sign,
sector sum, monthly energy equal to the share times EIA, scaling table,
weights, PV settings, weather wind speed, weather without wind speed,
missing EIA months, cache round trip, and invalid
arguments (fast); Alameda CA 2018 against EIA (network).

	pytest dgen/_test/test_dg.py

test_pvwatts.py
---------------

`dgen.pvwatts.pvwatts` on clear-sky weather: range, night, noon, effect of
orientation, temperature, weather and fixed wind speed, missing wind
speed, missing data (fast).

test_smallscale.py
------------------

`dgen.smallscale.SmallScaleSolar` from a local file in the REGROW
`wecc_dg_solar.csv` layout (fast) and from EIA (network).

test_rooftop.py
---------------

`dgen.rooftop.Rooftop` coverage, areas, tilts and orientations from
synthetic partition summaries, the WKT vertex parser and the HTTP range
reader (fast); the Dover DE partition (network).

test_allocation.py
------------------

`dgen.allocation.shares` ratio-to-OEDI rule and fallback on synthetic
tables (fast); housing units (Connecticut, Alaska), floor area and the
California shares (network).

test_population.py
------------------

`dgen.population.Population` shares on a synthetic table, including the
Connecticut planning region change (fast), and from the Census files
(network).

test_cli.py
-----------

Package version and the `dgen` command line (fast).
