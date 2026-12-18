Review
------

Notebooks for looking at `dgen` results. They are not tests and are not
run by CI.

The notebooks need marimo and matplotlib, which the package does not
install:

	pip install marimo matplotlib

## review_dg_marimo.py

Review the DG of a state and its counties, year by year:

	marimo run dgen/_review/review_dg_marimo.py    # app view
	marimo edit dgen/_review/review_dg_marimo.py   # notebook view

Choose a state, a year and a county at the top (default California, 2018,
Alameda).

- **State**: EIA-861M monthly generation and capacity by sector; the
  number of counties covered by the OEDI PV Rooftop data and their share
  of the state DG; the largest counties (orange for OEDI roof area, gray
  for the housing units / floor area fallback); and a table of every
  county's shares, coverage, allocated annual energy, housing units,
  floor area and roof area. The *Build hourly DG for every county* button
  builds `DG` for every county of the state and shows the state total
  hourly DG, its average day by month, each county's annual energy and
  peak, and the difference between the sum of the counties and the EIA
  state total.
- **County**: annual energy and peak, the allocation method and shares,
  the OEDI coverage and roof orientations, the hourly DG (whole year or one
  month, by sector), the monthly PVWatts simulation compared with the
  allocated EIA generation and the residential scaling factor, the average
  day by month (local standard time), the monthly scaling table, and a CSV
  download of the hourly DG.
- **Year by year**: EIA-861M state generation and year-end capacity by
  sector for the selected years and, with the *Compare the county over
  these years* button, the county's DG by sector, peak, shares, scaling
  range and missing hours for each year.

What needs downloads (cached after the first use):

- EIA-861M for each year, and the Census and OEDI floor area data of the
  state (seconds).
- The OEDI PV Rooftop data of a state that has covered counties (about
  1 GB and 5 minutes for California the first time).
- Weather for each county and year: from the Eudoxys data archive for WECC
  counties, otherwise from the NSRDB, which needs credentials in
  `~/.nsrdb/credentials.json` (see `weather`). The state hourly build needs
  the weather of every county of the state, so its first run can be long.

Years run from 2018 to last year. Years whose weather or EIA data is not
available are listed as failures instead of stopping the notebook.
