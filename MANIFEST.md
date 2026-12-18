# MANIFEST

Map of the `eudoxys/dgen` repository. Every tracked file is covered by
one row or glob below; check with `python .github/check_manifest.py`.
Update this file in the same PR that adds, moves, or deletes a file.

## Start here

1. `CLAUDE.md` — conventions and working rules
2. `DESIGN.md` — agreed design, decisions, planned modules
3. `dgen/__init__.py` — package docs and public API
4. `dgen/dg.py` — the county DG model

## Task index

- Change the method or an output column: `dgen/dg.py`; module docstring example, `dgen/__init__.py` Description and Data, `README.md`, `DESIGN.md`; test in `dgen/_test/test_dg.py`
- Change the PV model or its defaults: `dgen/pvwatts.py` (`PVSystem`); `DESIGN.md` decision 4; test in `dgen/_test/test_pvwatts.py`
- Change the county allocation: `dgen/allocation.py` (`shares`); `DESIGN.md` decision 3; test in `dgen/_test/test_allocation.py`
- Change how OEDI roof data is read or summarized: `dgen/rooftop.py`; `DESIGN.md` decisions 13, 13b; test in `dgen/_test/test_rooftop.py`
- Change how EIA data is read: `dgen/smallscale.py`; test in `dgen/_test/test_smallscale.py`
- Add a CLI option: `dgen/cli.py`, `dgen/__init__.py` Syntax section; test in `dgen/_test/test_cli.py`
- Fix a fast test: synthetic inputs are in `dgen/_test/synthetic.py`, wired by the `offline` fixture in `dgen/_test/conftest.py`
- Rerun validation: `dgen/_validate/validate_alameda.py`; update `dgen/_validate/README.md`
- Review state and county DG year by year: `marimo run dgen/_review/review_dg_marimo.py` (see `dgen/_review/README.md`); update it when columns, `DG.scaling`, or `shares` change
- Release: `pyproject.toml` version; see the eudoxys-package skill checklist

## Package

| Path | Purpose | Notes |
|---|---|---|
| `dgen/__init__.py` | package docs, re-exports | pdoc landing page |
| `dgen/cli.py` | CLI `main()` | entry point `dgen`; tested by `_test/test_cli.py` |
| `dgen/dg.py` | `DG`, `DG.merge`, `compile` | `__main__` rebuilds the WECC cache; tested by `_test/test_dg.py` |
| `dgen/smallscale.py` | `SmallScaleSolar` (EIA-861M) | tested by `_test/test_smallscale.py` |
| `dgen/population.py` | `Population` (Census) and population shares | tested by `_test/test_population.py` |
| `dgen/rooftop.py` | `Rooftop` OEDI PV Rooftop county summary, `partitions` | `__main__` builds states; tested by `_test/test_rooftop.py` |
| `dgen/allocation.py` | `HousingUnits`, `FloorArea`, `shares` | tested by `_test/test_allocation.py` |
| `dgen/pvwatts.py` | `PVSystem`, `pvwatts`, `pvwatts_mix` | tested by `_test/test_pvwatts.py` |

## Tests and validation

| Path | Purpose | Notes |
|---|---|---|
| `dgen/_test/README.md` | how to run tests | |
| `dgen/_test/conftest.py` | cache location from env; `offline` fixture | |
| `dgen/_test/synthetic.py` | synthetic weather and EIA data | imported by fast tests from the test folder |
| `dgen/_test/test_*.py` | tests | fast unless marked `network` |
| `dgen/_validate/README.md` | validation question, inputs, procedure, results | |
| `dgen/_validate/validate_alameda.py` | Alameda CA 2018 vs EIA and ResStock | slow on an empty cache; run by hand |
| `dgen/_review/README.md` | what the review notebooks show and how to run them | |
| `dgen/_review/review_dg_marimo.py` | review state and county DG year by year | marimo; needs `marimo`, `matplotlib`; not run by CI |

## Data

None. Inputs are downloaded and cached (see `README.md`, Cache build).

## Repository

| Path | Purpose | Notes |
|---|---|---|
| `README.md` | user overview | |
| `CLAUDE.md` | assistant guidance | |
| `DESIGN.md` | package design | |
| `MANIFEST.md` | this file | |
| `CONTRIBUTING.md` | contributor guide | approved-issue rule |
| `TODO.md` | roadmap | |
| `RELEASE.md` | release notes | |
| `pyproject.toml` | packaging | version here |
| `requirements.txt` | dependencies | |
| `Makefile` | `make docs` | |
| `LICENSE` | MIT | |
| `COPYRIGHT.md` | copyright notice | |
| `.gitignore` | | |
| `.gitattributes` | | |
| `dgen/.gitignore` | generated-output ignores | |
| `.github/workflows/*.yaml` | CI: tests, docs, approved-issue check, issue assignment | |
| `.github/check_manifest.py` | checks this file | |

## Don't read

`docs/` (generated), `.venv/`, caches, `htmlcov/`, `**/__marimo__/` session files.
