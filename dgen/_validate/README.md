Validation
----------

## Alameda County CA, 2018

Does `dgen` reproduce the allocated EIA-861M generation exactly, and how
does its residential DG compare with the ResStock PV that `loads` uses now?
Run from any folder:

	python3 dgen/_validate/validate_alameda.py [STATE COUNTY]

The first run downloads EIA-861M 2018, the Census housing unit and
population files, the OEDI floor area and PV Rooftop data for California
(about 1 GB), the county's 2018 NSRDB weather (through `weather`, from the Eudoxys data
archive when available), and the `loads` ResStock county file `R.csv.gz`
from the Eudoxys data archive.

### Inputs

| Input | File | Basis |
| ----- | ---- | ----- |
| dgen residential DG | `DG("CA","Alameda",2018)["elec_dg_residential_MW"]` | MW, $\leq 0$, UTC hour beginning |
| ResStock PV | `loads` cache `CA/Alameda/R.csv.gz`, `elec_dg_MW` | MW, $\leq 0$, UTC hour beginning, ResStock 2018 AMY scaled by Census housing units |
| EIA allocation | `SmallScaleSolar(2018,"CA")["res_mwh"]` × `shares("CA",2018).loc["06001","residential"]` | MWh |

### Procedure

1. Build `DG("CA","Alameda",2018)` (`dgen.dg.DG`).
2. Compare its annual residential energy with the allocated EIA
   residential generation (energy error).
3. Report the range of the monthly residential `scaling` factors (EIA
   generation over the PVWatts output of the EIA capacity).
4. Compare energy, peak, load factor (energy over 8760 × peak), and summer
   (June to August) share with the ResStock PV, and the hourly shapes after
   normalizing each to unit annual energy (correlation, CV(RMSE)).

### Results

Run 2026-12-17, OEDI PV Rooftop allocation and orientation, pvlib 0.16.1.
The Alameda 2018 weather came from the WECC archive, which has no wind
speed, so cell temperature used the 1 m/s fallback; rerun with NSRDB weather
(`weather` cache version 2) to include wind speed.

Alameda is covered by the San Francisco 2013 lidar (82% of its population).
Its estimated developable roof area is 57.9 million m², which gives a
residential share of 0.04202 of California (the population share was
0.04226) and a commercial share of 0.0471. Its orientation mix is 53% flat
roofs (modeled at 10° facing south) and 47% sloped roofs at about 26° facing
east to west (east 7%, southeast 11%, south 9%, southwest 12%, west 8%).

| Metric | dgen residential | ResStock PV |
| ------ | ---------------: | ----------: |
| energy (MWh) | 329,900 | 172,900 |
| peak (MW) | 176.0 | 91.2 |
| load factor | 0.214 | 0.216 |
| summer share | 0.313 | 0.333 |

| Check | Value |
| ----- | ----: |
| allocation method | OEDI |
| residential share | 0.04202 |
| energy error vs allocated EIA | < 1e-8 % |
| monthly scaling, min / mean / max | 0.83 / 0.98 / 1.33 |
| normalized hourly shape correlation | 0.956 |
| normalized hourly shape CV(RMSE) | 0.41 |

No pass/fail threshold has been set.

Compared with the population share and a single 20° south array (first
version), the OEDI method changes Alameda's residential energy by -0.6%,
its commercial and industrial energy by +11%, and the monthly scaling range
from 0.76–1.18 to 0.83–1.33: the flat and east/west roofs produce less in
winter, so EIA's winter generation needs more scaling.

### Known gaps

- ResStock PV is a model of the 2018 building stock, not of the installed
  PV; EIA-861M allocated by roof area gives about 1.9 times its energy in
  Alameda. Which is closer to the real county DG is not tested here; a
  county DG source independent of both (e.g., utility interconnection
  records) is needed.
- The monthly scaling (0.83 to 1.33) mixes the PVWatts DC/AC and loss
  assumptions (no losses or clipping are modeled), the assumed 10° racking
  of flat roofs, and differences between the county weather and the state
  average weather behind the EIA estimate.
- One county and one year only. In California, 10 of 58 counties are
  covered by OEDI; they hold 27% of the residential and 31% of the other
  sectors' DG.

## Comparison to existing methods

| Method | Spatial unit | Shape | Energy anchor |
| ------ | ------------ | ----- | ------------- |
| REGROW `dg_solar_timeseries` | WECC240 bus | PVWatts 20°/180°, NSRDB 30 min | EIA-861M × bus load fraction, monthly |
| `dgen` | county | PVWatts with OEDI roof tilt/aspect mix (20°/180° without OEDI), NSRDB 60 min | EIA-861M × OEDI roof area share (housing units/floor area without OEDI), monthly, by sector |
| `loads.dgen.DG` | county | NSRDB GHI or NLR dGen | EIA-861M total × county load share, monthly |
| ResStock/ComStock in `loads` | county | ResStock PV (no ComStock PV) | none |

## References

1. REGROW DG solar time series,
   https://github.com/slacgismo/regrow/tree/main/data/dg_solar_timeseries
2. EIA-861M small-scale solar, https://www.eia.gov/electricity/data/eia861m/
3. NREL PV Rooftop Database (OEDI submission 4), https://data.openei.org/submissions/4
