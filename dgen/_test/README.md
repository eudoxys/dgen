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
the weather, EIA, and population inputs of `dgen.dg` with the synthetic
ones in `synthetic.py` (clear-sky weather at the Alameda CA centroid, fixed
EIA values, a population share of 0.1), points the cache at a temporary
folder, and turns off the cache archives.

The network tests (marked `network`) download EIA-861M 2018 (about 1 MB),
the Census county population files (about 6 MB), and the 2018 NSRDB weather
of Alameda CA (from the Eudoxys data archive, or from the NSRDB, which
needs credentials in `~/.nsrdb/credentials.json`; see `weather`). They take
about a minute on an empty cache.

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

test_population.py
------------------

`dgen.population.Population` shares on a synthetic table, including the
Connecticut planning region change (fast), and from the Census files
(network).

test_cli.py
-----------

Package version and the `dgen` command line (fast).
