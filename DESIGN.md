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
| 3 | State values are allocated to a county by a share $w_c$. The default share is the county's fraction of the state's Census resident population for that year (the county counterpart of the REGROW bus `load_fraction`). Callers can pass their own share (one value, or one per sector), e.g., `loads` housing units for residential and floor area for commercial. |
| 4 | The hourly shape is a PVWatts DC simulation with the REGROW settings: fixed tilt 20°, azimuth 180°, albedo 0.2, Perez transposition, physical IAM ($n=1.5$) on the direct component, SAPM open-rack glass/glass cell temperature with the weather wind speed, $\gamma_{pdc}=-0.0047$/°C, no inverter clipping. Settings are a `PVSystem` tuple and can be overridden. |
| 5 | Weather is `weather.Weather(state,county,year)` (NSRDB GOES aggregated v4, hourly, hour-beginning UTC) at the county centroid, including `wind_mps` for cell temperature. Weather without `wind_mps` (cached before `weather` added it) uses 1 m/s with a warning, and the result is not cached. Solar position is computed at the middle of each hour. |
| 6 | Each month's simulated energy is rescaled to the allocated EIA generation of that month and sector (REGROW step 3), so monthly county DG energy equals $w_c$ times EIA exactly. The scaling factor is reported, not forced to a range. |
| 7 | Months are local standard time months (county `TZOFFSET` from `fips`, no DST), as EIA reports calendar months. The output is the UTC calendar year; the few leading UTC hours that fall in the previous local year are counted in local January. |
| 8 | Sectors are EIA's: `residential`, `commercial`, `industrial`, plus `other`, the part of the EIA state total not reported in any sector (nonzero in a few states, e.g., GA, VT). `elec_dg_MW` is their sum and equals the EIA total. |
| 9 | DG is a negative load: every `elec_dg_*_MW` value is $\leq 0$ (same as `loads`, decision 10). Columns encode units. |
| 10 | Time index is hourly, tz-aware UTC, named `timestamp`, hour-beginning, 8760 or 8784 rows per year (same as `loads`, decision 9). |
| 11 | Results are cache-first through `eudoxys/cache`, `package="dgen"`, per county and year, with a cache `version` bumped when the format or method changes (1: weather wind speed). Years with missing EIA months are returned with `NaN` hours and are not cached. |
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
  pvwatts.py       PVSystem(...) settings; pvwatts(weather,lat,lon,system) -> MW per MW
  dg.py            DG(state,county,year=2018,*,weights=None,system=PVSystem(),source=None,refresh=False);
                   DG.merge(data,state,county,sector=None,**kwargs); compile(...)
  # planned
  loads integration in eudoxys/loads: Residential/Commercial use DG(...)[elec_dg_{sector}_MW]
                   in place of ResStock/ComStock PV (PR in eudoxys/loads)
```

### Constructor and columns

```python
DG(state:str,county:str,year:int|list[int]=2018,*,
   weights:float|dict|None=None,system:PVSystem=PVSystem(),
   source:str|None=None,refresh:bool=False)
```

| class | index | columns |
|---|---|---|
| `SmallScaleSolar` | (`month` period, `state`) | `{res,com,ind,tot}_{mw,mwh}` |
| `Population` | `COUNTY` | one column per year, residents |
| `DG` | `timestamp` | `elec_dg_residential_MW`, `elec_dg_commercial_MW`, `elec_dg_industrial_MW`, `elec_dg_other_MW`, `elec_dg_MW` (all $\leq 0$) |
| `DG.scaling` | (`month`, `sector`) | `capacity_MW`, `simulated_MWh`, `actual_MWh`, `scaling` |

`DG.merge(data,state,county,sector=None)` returns a copy of `data` with
`elec_dg_MW` set to the chosen sector (all sectors when `None`) on the index
of `data`, and `elec_net_MW = elec_total_MW + elec_dg_MW` when
`elec_total_MW` is present.

## Sources

| output | primary source | fallback | anchor/reconciliation |
|---|---|---|---|
| state monthly DG capacity, generation by sector | EIA-861M small-scale solar (`eia.Form861m`) | local file (`source=`) | — |
| county share | Census population estimates 2010–2024 (`co-est2020-alldata.csv`, `co-est2024-alldata.csv`) | nearest year | user `weights` |
| hourly irradiance, temperature | NSRDB via `weather.Weather` | — | — |
| hourly shape | PVWatts (pvlib) | — | monthly EIA energy (forced) |

## Method

For state $s$, county $c$, year $y$, local month $m$, sector $k$, and hour
$h \in m$:

1. **EIA.** Read $C_{smk}$ (MW) and $E_{smk}$ (MWh) from EIA-861M; the
   `other` sector is $E_{sm,\text{tot}} - \sum_k E_{smk}$ (clipped at 0).
2. **Share.** $w_{ck}$ is the population share of $c$ in $s$ for year $y$
   (decision 3) or the caller's weight.
3. **Simulate.** $p_h$ is the PVWatts DC output per MW of capacity from the
   county weather (decision 4); the simulated DG is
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

Cache: `CACHEDIR/dgen/1/ST/COUNTY/DG_YEAR.csv.gz` (5 columns, 8760 rows,
about 60 kB) and `DG_YEAR_scaling.csv`; `CACHEDIR/dgen/0/population.csv.gz`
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

## Known issues to handle

- Weather files without `wind_mps` (the WECC archive files and weather
  cached before eudoxys/weather#27) fall back to 1 m/s. A constant can also
  be forced with `PVSystem(wind_speed_mps=...)`.
- **Assumption:** population share stands in for the share of state DG; it
  ignores differences in DG adoption between counties (e.g., income, roof
  stock, utility net metering rules). Override with `weights`.
- **Assumption:** every sector uses the same panel orientation (decision 4);
  commercial and industrial roofs are often flatter.
- Years outside the Census data (before 2010 or after 2024) use the nearest
  year's share. Connecticut's 2022 planning regions are not in `fips`, so CT
  shares come from the latest year that reports the old counties.
- EIA-861M months not yet published give `NaN` hours (not cached).
- A month with EIA generation and no simulated output (sun always below the
  horizon) cannot be shaped; its energy is dropped with a warning.
- NSRDB weather is hourly; REGROW used 30-minute data.

## Open questions

1. Should the default county share be population (current), housing units
   (residential) and floor area (commercial) from `loads`, or a DG-specific
   source (e.g., LBNL Tracking the Sun or utility net-metering counts by
   county)?
2. Should commercial and industrial DG use a flatter tilt (e.g., 10°)?
3. ~~Should `weather.Weather` add NSRDB wind speed so cell temperature uses
   it?~~ Done in eudoxys/weather#27 (2026-12-17); `dgen` uses `wind_mps`.
