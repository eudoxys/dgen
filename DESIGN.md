# eudoxys/dgen — package design (draft 1)

Status: draft, 2026-12-17. Proposed with the initial implementation; the
decisions below describe what that implementation does and need the
maintainer's confirmation.

## Purpose

`dgen` estimates the hourly behind-the-meter distributed generation (DG) of a
US county, by sector, for a requested year. It is the county-level version of
the REGROW distributed solar time series (`slacgismo/regrow`,
`data/dg_solar_timeseries/` and `data/EIA861M_SmallScaleSolar.md`), which
built the same series for WECC240 busses:

  1. EIA-861M monthly state small-scale PV capacity and generation, allocated
     to busses by load fraction (`WECC_DG_solar_analysis.py`);
  2. a PVWatts simulation of that capacity with NSRDB weather at each bus
     (`run_pvwatts_dg.py`);
  3. a monthly rescaling of the simulation so its energy equals the allocated
     EIA generation (`dg_month_energy_rescale.py`).

`dgen` makes the same three steps for counties instead of busses, automates
the manual EIA download and filtering steps, and keeps the EIA sectors apart
so a sector's DG can replace the ResStock (residential) and ComStock
(commercial) DG used by `eudoxys/loads`.

- **Provides:** hourly `elec_dg_{sector}_MW` and `elec_dg_MW` (DG as a
  negative load) for one county and year; monthly diagnostics comparing the
  PVWatts simulation with EIA; a helper that puts DG into a `loads` frame;
  a compiler for many counties.
- **Excluded:** utility-scale PV (EIA-860/923; not DG); wind and other
  non-solar DG; DG growth projections; load data (lives in `eudoxys/loads`);
  weather (lives in `eudoxys/weather`); EIA form access (lives in
  `eudoxys/eia`).
- **Coverage:** any US county in `fips.Counties()` for years with both
  EIA-861M data (2017 onward) and NSRDB weather. Exercised on Alameda CA
  2018.

## Decisions settled

Numbers are permanent: add `Nb` rows for related later decisions; edit a
reversed decision in place and note the date.

| # | Decision |
|---|---|
| 1 | The county is the modeling unit (as in `loads`, decision 1). Busses or nodes are built by aggregating counties downstream, never modeled here. |
| 2 | Monthly state DG capacity and generation come from EIA-861M ("Monthly Totals- States" sheet), read through `eia.Form861m`; a local file in the same layout (e.g., REGROW `data/wecc_dg_solar.csv`) can be used instead with `source=`. |
| 3 | State values are allocated to a county by a share $w_{ck}$ per sector. Revised 2026-12-17 (was: population share): counties covered by the OEDI PV Rooftop Database (decision 13) are weighted by their estimated developable roof area, the same for every sector; other counties by Census housing units (residential) or the OEDI 906 commercial floor area other than apartments (commercial, industrial, other), times the state's ratio of roof area to housing units (or floor area) over its covered counties (`dgen.allocation.shares`). Callers can pass their own share (one value, or one per sector). |
| 4 | The hourly shape is a PVWatts DC simulation with the REGROW settings: fixed tilt 20°, azimuth 180° (revised 2026-12-17: only for counties without OEDI data; covered counties use decision 13b), albedo 0.2, Perez transposition, physical IAM ($n=1.5$) on the direct component, SAPM open-rack glass/glass cell temperature with the weather wind speed, $\gamma_{pdc}=-0.0047$/°C, no inverter clipping. Settings are a `PVSystem` tuple and can be overridden. |
| 5 | Weather is `weather.Weather(state,county,year)` (NSRDB GOES aggregated v4, hourly, hour-beginning UTC) at the county centroid, including `wind_mps` for cell temperature. Weather without `wind_mps` (cached before `weather` added it) uses 1 m/s with a warning, and the result is not cached. Solar position is computed at the middle of each hour. |
| 6 | Each month's simulated energy is rescaled to the allocated EIA generation of that month and sector (REGROW step 3), so monthly county DG energy equals $w_c$ times EIA exactly. The scaling factor is reported, not forced to a range. |
| 7 | Months are local standard time months (county `TZOFFSET` from `fips`, no DST), as EIA reports calendar months. The output is the UTC calendar year; the few leading UTC hours that fall in the previous local year are counted in local January. |
| 8 | Sectors are EIA's: `residential`, `commercial`, `industrial`, plus `other`, the part of the EIA state total not reported in any sector (nonzero in a few states, e.g., GA, VT). `elec_dg_MW` is their sum and equals the EIA total. |
| 9 | DG is a negative load: every `elec_dg_*_MW` value is $\leq 0$ (same as `loads`, decision 10). Columns encode units. |
| 10 | Time index is hourly, tz-aware UTC, named `timestamp`, hour-beginning, 8760 or 8784 rows per year (same as `loads`, decision 9). |
| 11 | Results are cache-first through `eudoxys/cache`, `package="dgen"`, per county and year, with a cache `version` bumped when the format or method changes (1: weather wind speed; 2: OEDI roofs and the `share` column). Years with missing EIA months are returned with `NaN` hours and are not cached. |
| 13 | Roof data come from the NREL PV Rooftop Database (OEDI submission 4, `s3://oedi-data-lake/pv-rooftop/`), read column by column with HTTP range requests (planes: `bldg_fid`, `slope`, `aspect`, `slopearea_m2`; buildings: `bldg_fid`, `the_geom_4326`). Buildings are placed in the 2020 Census county that holds the first vertex of their footprint. Per city, only the lidar partition with the most developable planes is used. A county is covered when the lidar extents of the used partitions hold at least 25% of its 2020 population (block-group centers of population) and it has developable planes; its total roof area is the area inside the extents divided by that coverage. Each partition's county summary is cached. |
| 13b | Covered counties are simulated as a mix of the OEDI aspect classes, each at its area-weighted mean slope and the center azimuth of its 45° bin, weighted by area; flat roofs (aspect 0) at 10° facing south (racked). |
| 12 | `dgen` does not import `loads`. `loads` imports `dgen` (planned), so the dependency runs one way. `DG.merge` works on any frame with a `timestamp` index and, when present, `elec_total_MW`. |

## Conventions inherited

From the `eudoxys-package` skill (`github.com/eudoxys/claude`) and sibling
packages:

- `eudoxys/loads`: column names `elec_{category}_MW`, DG $\leq 0$,
  `elec_net_MW = elec_total_MW + elec_dg_MW`, UTC hour-beginning `timestamp`
  index, `state`/`county` arguments, `CACHEDIR` and `refresh`, `makeargs`.
- `eudoxys/fips`: `Counties()` for validation, centroid `LAT`/`LON`,
  `TZOFFSET`, `FIPS`; WECC membership via `RO == "WECC"`.
- `eudoxys/weather`: weather column names and NSRDB credentials in
  `~/.nsrdb/credentials.json`.
- `eudoxys/eia`: `Form861m` columns `{res,com,ind,tot}_{mw,mwh}`.
- `eudoxys/cache`: cache paths, `Cache.CACHEDIR`, archives.

## Module layout

```
dgen/
  __init__.py      package docs (spec, columns, data flow); re-exports
  cli.py           main(): dgen {print,scaling,compile} -S -C -Y -s -R -o --refresh -d -w
  smallscale.py    SmallScaleSolar(year,state=None,*,source=None,refresh=False)
  population.py    Population(state,*,refresh=False); Population.share(state,county,year)
  rooftop.py       Rooftop(state,*,refresh=False); Rooftop.orientations(state,county); partitions()
  allocation.py    HousingUnits(state); FloorArea(state); shares(state,year,*,rooftop=True)
  pvwatts.py       PVSystem(...) settings; pvwatts(weather,lat,lon,system) -> MW per MW;
                   pvwatts_mix(weather,lat,lon,orientations,system)
  dg.py            DG(state,county,year=2018,*,weights=None,system=PVSystem(),source=None,rooftop=True,refresh=False);
                   DG.merge(data,state,county,sector=None,**kwargs); compile(...)
  # planned
  loads integration in eudoxys/loads: Residential/Commercial use DG(...)[elec_dg_{sector}_MW]
                   in place of ResStock/ComStock PV (PR in eudoxys/loads)
```

### Constructor and columns

```python
DG(state:str,county:str,year:int|list[int]=2018,*,
   weights:float|dict|None=None,system:PVSystem=PVSystem(),
   source:str|None=None,rooftop:bool=True,refresh:bool=False)
```

| class | index | columns |
|---|---|---|
| `SmallScaleSolar` | (`month` period, `state`) | `{res,com,ind,tot}_{mw,mwh}` |
| `Population` | `FIPS` | one column per year, residents |
| `Rooftop` | `FIPS` | `population`, `covered_population`, `coverage`, `covered`, `area_m2`, `total_area_m2`, `area_{a}_m2`, `tilt_{a}_deg` |
| `HousingUnits` | `FIPS` | one column per year (2020–2024) |
| `FloorArea` | `FIPS` | `floor_area_sf` |
| `shares(...)` | `FIPS` | `residential`, `commercial`, `industrial`, `other`, `method`, `housing_units`, `floor_area_sf`, `roof_area_m2` |
| `DG` | `timestamp` | `elec_dg_residential_MW`, `elec_dg_commercial_MW`, `elec_dg_industrial_MW`, `elec_dg_other_MW`, `elec_dg_MW` (all $\leq 0$) |
| `DG.scaling` | (`month`, `sector`) | `share`, `capacity_MW`, `simulated_MWh`, `actual_MWh`, `scaling` |

`DG.merge(data,state,county,sector=None)` returns a copy of `data` with
`elec_dg_MW` set to the chosen sector (all sectors when `None`) on the index
of `data`, and `elec_net_MW = elec_total_MW + elec_dg_MW` when
`elec_total_MW` is present.

## Sources

| output | primary source | fallback | anchor/reconciliation |
|---|---|---|---|
| state monthly DG capacity, generation by sector | EIA-861M small-scale solar (`eia.Form861m`) | local file (`source=`) | — |
| county share, covered counties | OEDI PV Rooftop Database developable roof area | — | user `weights` |
| county share, other counties | Census housing units 2020–2024 (residential); OEDI 906 commercial floor area 2019 (other sectors) | nearest year; population for counties missing from the Census table | user `weights` |
| roof orientation | OEDI PV Rooftop Database slope and aspect | 20°, 180° | — |
| coverage | Census 2020 block-group centers of population; county boundaries `cb_2020_us_county_500k` | — | — |
| hourly irradiance, temperature | NSRDB via `weather.Weather` | — | — |
| hourly shape | PVWatts (pvlib) | — | monthly EIA energy (forced) |

## Method

For state $s$, county $c$, year $y$, local month $m$, sector $k$, and hour
$h \in m$:

1. **EIA.** Read $C_{smk}$ (MW) and $E_{smk}$ (MWh) from EIA-861M; the
   `other` sector is $E_{sm,\text{tot}} - \sum_k E_{smk}$ (clipped at 0).
2. **Share.** $w_{ck} = W_{ck}/\sum_{c \in s} W_{ck}$ where $W_{ck} = R_c$, the
   estimated roof area, for covered counties and $W_{ck} = r_{sk} X_{ck}$
   otherwise, with $X_{ck}$ the housing units ($k$ residential) or floor area
   and $r_{sk} = \sum_{\text{covered}} R_c / \sum_{\text{covered}} X_{ck}$
   (decision 3), or the caller's weight.
3. **Simulate.** $p_h$ is the PVWatts DC output per MW of capacity from the
   county weather, the area-weighted mix of the OEDI orientations of covered
   counties or 20°/180° otherwise (decisions 4, 13b); the simulated DG is
   $g_{hk} = w_{ck} C_{smk} p_h$.
4. **Rescale.** $f_{mk} = w_{ck} E_{smk} / \sum_{h \in m} g_{hk}$ and
   $D_{hk} = -f_{mk} g_{hk}$, so $\sum_{h\in m} D_{hk} = -w_{ck} E_{smk}$.
   $f_{mk}$ is reported in `DG.scaling` (it is the ratio of the EIA
   generation to what PVWatts produces from the EIA capacity).
5. **Total.** $D_h = \sum_k D_{hk}$.

Because the capacity is constant within a month, $D_{hk}$ does not depend on
$C_{smk}$; capacity only enters $f_{mk}$, which is a diagnostic. This is also
true of the REGROW method.

## Outputs

### `DG`

Key: `timestamp`.

| column | dtype | notes |
|---|---|---|
| `elec_dg_residential_MW` | float | $\leq 0$ |
| `elec_dg_commercial_MW` | float | $\leq 0$ |
| `elec_dg_industrial_MW` | float | $\leq 0$ |
| `elec_dg_other_MW` | float | $\leq 0$; EIA total not in a sector |
| `elec_dg_MW` | float | $\leq 0$; sum of the four |

## Files and formats

Cache: `CACHEDIR/dgen/2/ST/COUNTY/DG_YEAR.csv.gz` (5 columns, 8760 rows,
about 60 kB) and `DG_YEAR_scaling.csv`; `CACHEDIR/dgen/1/oedi/CITY_ST_YY.csv.gz`
and `CITY_ST_YY_blockgroups.csv.gz` (county summary and covered block groups
of each PVRDB partition, under 100 kB each), `CACHEDIR/dgen/1/oedi/partitions.csv`,
`blockgroups.csv.gz` (3 MB) and the county boundaries (13 MB);
`CACHEDIR/dgen/0/housing/ST.csv`, `CACHEDIR/dgen/0/floorarea/REGION.csv.gz`;
`CACHEDIR/dgen/0/population.csv.gz`
(all counties, about 100 kB). Sizes are estimates. `compile()` writes one
`County ST` column per county.

## Dependencies and gaps in sibling packages

| need | status |
|---|---|
| EIA-861M monthly state DG | `eia.Form861m` ✔ |
| county centroid, time zone | `fips.Counties` ✔ |
| hourly GHI, DNI, DHI, temperature | `weather.Weather` ✔ |
| hourly wind speed (cell temperature) | `weather.Weather` `wind_mps` ✔ (weather cache version 2, eudoxys/weather#27); older cached weather and the WECC archive files have none, so 1 m/s is used for them |
| county DG input to `loads` sector models | none; planned PR in `eudoxys/loads` |
| housing units, floor area | duplicated from `loads` (`Units`, `Floorarea`) because `dgen` must not import `loads` (decision 12) |

## Known issues to handle

- Weather files without `wind_mps` (the WECC archive files and weather
  cached before eudoxys/weather#27) fall back to 1 m/s. A constant can also
  be forced with `PVSystem(wind_speed_mps=...)`.
- **Assumption:** developable roof area (technical potential) stands in for
  installed DG in covered counties; it ignores differences in adoption
  (e.g., income, utility net metering rules). Override with `weights`.
- **Assumption:** OEDI has no building types, so covered counties use the
  same roof area and orientation mix for every sector.
- **Assumption:** the roof stock is that of the lidar year (2004 to 2014).
- **Assumption:** coverage is measured by population; extents covering the
  dense core of a county with most of its people but a smaller share of its
  roofs overestimate the county roof area.
- Overlapping lidar extents of different cities count their buildings twice.
- Some partitions have no developable planes (e.g., `losangeles_ca_07`, so
  Los Angeles County uses the fallback) or no lidar extent table
  (`andrewsafb_dc_12`, `tampa_fl_13`; the convex hull of their buildings is
  used).
- There is no industrial floor area; industrial and other sectors use the
  commercial floor area in fallback counties.
- Housing units cover 2020 to 2024 (other years use the nearest).
  Connecticut reports planning regions and Valdez-Cordova AK was split, so
  those counties share the remaining housing units by population.
- EIA-861M months not yet published give `NaN` hours (not cached).
- A month with EIA generation and no simulated output (sun always below the
  horizon) cannot be shaped; its energy is dropped with a warning.
- NSRDB weather is hourly; REGROW used 30-minute data.

## Open questions

1. ~~Should the default county share be population, housing units and floor
   area, or a DG-specific source?~~ Decided 2026-12-17: OEDI PV Rooftop roof
   area, with housing units and floor area for counties without OEDI data
   (decisions 3, 13).
2. ~~Should commercial and industrial DG use a flatter tilt?~~ Decided
   2026-12-17: covered counties use the OEDI aspect and slope mix, flat roofs
   at 10° (decision 13b); other counties keep 20°.
4. ~~Is 25% population coverage the right threshold for a county to count
   as covered (`Rooftop.COVERAGE`)?~~ Confirmed by the maintainer
   2026-12-18 (decision 13).
3. ~~Should `weather.Weather` add NSRDB wind speed so cell temperature uses
   it?~~ Done in eudoxys/weather#27 (2026-12-17); `dgen` uses `wind_mps`.
