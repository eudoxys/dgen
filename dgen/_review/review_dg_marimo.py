import marimo

__generated_with = "0.26.1"
app = marimo.App(width="medium")


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    # Review of county distributed generation

    This notebook allows you to review the small-scale solar DG that `dgen`
    produces for a state and its counties, year by year:

    - **State**: the EIA-861M monthly state data, how it is allocated to
      counties (OEDI PV Rooftop roof area or the housing units / floor area
      fallback), and, on request (button), the hourly DG of every county.
    - **County**: the hourly DG of one county, the monthly comparison of the
      PVWatts simulation with EIA, the average day of each month, and the
      roof orientations used.
    - **Year by year**: the EIA state totals and, on request (button), the
      county DG, share and scaling of each selected year.

    DG is a negative load (MW $\leq 0$); energies below are shown as
    positive generation (MWh). Hourly DG needs the county weather (from the
    Eudoxys data archive or the NSRDB) and, for OEDI-covered states, the
    PV Rooftop data (about 1 GB and 5 minutes for California the first
    time); results are cached.
    """)
    return


@app.cell
def _(Counties, dt):
    counties = Counties()
    states = sorted(counties["ST"].unique())
    state_counties = {x:sorted(counties.loc[counties["ST"]==x,"COUNTY"]) for x in states}
    county_fips = {(x,y):z for x,y,z in counties[["ST","COUNTY","FIPS"]].values}
    county_tzoffset = {(x,y):float(z) for x,y,z in counties[["ST","COUNTY","TZOFFSET"]].values}
    years = list(range(2018,dt.datetime.now().year))
    SECTORS = ["residential","commercial","industrial","other"]
    EIA_SECTORS = {"residential":"res","commercial":"com","industrial":"ind","other":None}
    return (
        EIA_SECTORS,
        SECTORS,
        county_fips,
        county_tzoffset,
        state_counties,
        states,
        years,
    )


@app.cell
def _(mo, states, years):
    state_ui = mo.ui.dropdown(options=states,value="CA",label="State:")
    year_ui = mo.ui.dropdown(options=[str(x) for x in years],value="2018",label="Year:")
    return state_ui, year_ui


@app.cell
def _(mo, state_counties, state_ui):
    _options = state_counties[state_ui.value]
    county_ui = mo.ui.dropdown(options=_options,
        value="Alameda" if "Alameda" in _options else _options[0],label="County:")
    return (county_ui,)


@app.cell
def _(county_ui, mo, state_ui, year_ui):
    mo.hstack([state_ui,year_ui,county_ui],justify="start")
    return


@app.cell
def _(county_ui, state_ui, year_ui):
    state = state_ui.value
    year = int(year_ui.value)
    county = county_ui.value
    return county, state, year


@app.cell
def _(EIA_SECTORS, SmallScaleSolar, mo, pd, state, year):
    # monthly EIA-861M data of the state, with the "other" sector (total less the sectors)
    try:
        with mo.status.spinner(f"Reading EIA-861M {year}"):
            eia = SmallScaleSolar(year,state).droplevel("state")
        eia_error = None
    except Exception as _err:
        eia = pd.DataFrame()
        eia_error = str(_err)
    if not eia.empty:
        for _kind in ["mw","mwh"]:
            eia[f"oth_{_kind}"] = (eia[f"tot_{_kind}"]
                - eia[[f"{x}_{_kind}" for x in EIA_SECTORS.values() if x]].sum(axis=1)).clip(lower=0)
    return eia, eia_error


@app.cell
def _(mo, pd, shares, state, year):
    # county allocation (shares by sector) and OEDI coverage
    try:
        with mo.status.spinner(f"Allocating {state} to counties (first use of a state reads the OEDI PV Rooftop data)"):
            allocation = shares(state,year)
        allocation_error = None
    except Exception as _err:
        allocation = pd.DataFrame()
        allocation_error = str(_err)
    return allocation, allocation_error


@app.cell
def _(Rooftop, allocation, mo, pd, state):
    try:
        roofs = Rooftop(state) if (allocation["method"] == "oedi").any() else pd.DataFrame()
    except Exception as _err:
        roofs = pd.DataFrame()
        mo.output.append(mo.callout(f"OEDI PV Rooftop data unavailable: {_err}",kind="warn"))
    return (roofs,)


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## State
    """)
    return


@app.cell
def _(allocation, allocation_error, eia, eia_error, mo, state, year):
    mo.stop(eia_error is not None,mo.callout(f"EIA-861M {year}: {eia_error}",kind="danger"))
    mo.stop(allocation_error is not None,mo.callout(f"Allocation of {state}: {allocation_error}",kind="danger"))
    _covered = allocation["method"] == "oedi"
    mo.hstack([
        mo.stat(f"{eia['tot_mwh'].sum()/1e3:,.0f} GWh",label=f"{state} small-scale PV generation {year}"),
        mo.stat(f"{eia['tot_mw'].iloc[-1]:,.0f} MW",label=f"Capacity, {eia.index[-1]}"),
        mo.stat(f"{_covered.sum()} of {len(allocation)}",label="Counties covered by OEDI"),
        mo.stat(f"{allocation.loc[_covered,'residential'].sum():.0%}",label="Residential DG in covered counties"),
        mo.stat(f"{allocation.loc[_covered,'commercial'].sum():.0%}",label="Other DG in covered counties"),
    ],justify="start",wrap=True)
    return


@app.cell
def _(EIA_SECTORS, SECTORS, eia, eia_error, mo, plt, state, year):
    mo.stop(eia_error is not None)
    _fig,(_ax1,_ax2) = plt.subplots(1,2,figsize=(12,4))
    _months = [str(x) for x in eia.index]
    _bottom = 0
    for _sector in SECTORS:
        _prefix = EIA_SECTORS[_sector] or "oth"
        _values = eia[f"{_prefix}_mwh"].values / 1e3
        _ax1.bar(_months,_values,bottom=_bottom,label=_sector)
        _bottom = _bottom + _values
        _ax2.plot(_months,eia[f"{_prefix}_mw"].values,marker=".",label=_sector)
    _ax1.set_title(f"{state} EIA-861M generation {year}")
    _ax1.set_ylabel("GWh")
    _ax2.set_title(f"{state} EIA-861M capacity {year}")
    _ax2.set_ylabel("MW")
    for _ax in (_ax1,_ax2):
        _ax.tick_params(axis="x",rotation=90)
        _ax.grid(alpha=0.3)
        _ax.legend(fontsize=8)
    _fig.tight_layout()
    _fig
    return


@app.cell
def _(
    EIA_SECTORS,
    SECTORS,
    allocation,
    allocation_error,
    counties_by_fips,
    eia,
    eia_error,
    pd,
    roofs,
):
    # county table: shares, method, coverage, and allocated annual EIA energy (MWh)
    if eia_error is None and allocation_error is None:
        county_table = pd.DataFrame({"county":[counties_by_fips.get(x,x) for x in allocation.index]},
            index=allocation.index)
        county_table["method"] = allocation["method"]
        county_table["coverage"] = roofs["coverage"].reindex(allocation.index) if not roofs.empty else float("nan")
        for _sector in SECTORS:
            county_table[f"{_sector}_share"] = allocation[_sector]
        for _sector in SECTORS:
            _prefix = EIA_SECTORS[_sector] or "oth"
            county_table[f"{_sector}_MWh"] = allocation[_sector] * eia[f"{_prefix}_mwh"].sum()
        county_table["total_MWh"] = county_table[[f"{x}_MWh" for x in SECTORS]].sum(axis=1)
        county_table["housing_units"] = allocation["housing_units"]
        county_table["floor_area_sf"] = allocation["floor_area_sf"]
        county_table["roof_area_m2"] = allocation["roof_area_m2"]
        county_table = county_table.sort_values("total_MWh",ascending=False)
    else:
        county_table = pd.DataFrame()
    return (county_table,)


@app.cell
def _(county_table, mo, plt, state, year):
    mo.stop(county_table.empty)
    _top = county_table.head(25).iloc[::-1]
    _fig,_ax = plt.subplots(figsize=(10,max(3,0.28*len(_top))))
    _colors = ["tab:orange" if x == "oedi" else "tab:gray" for x in _top["method"]]
    _ax.barh(_top["county"],_top["total_MWh"]/1e3,color=_colors)
    _ax.set_xlabel("Allocated annual DG (GWh)")
    _ax.set_title(f"{state} {year}: largest counties (orange: OEDI roof area, gray: housing units/floor area)")
    _ax.grid(alpha=0.3,axis="x")
    _fig.tight_layout()
    mo.vstack([
        mo.md("### County allocation"),
        _fig,
        mo.ui.table(county_table.round({"coverage":3,"residential_share":5,"commercial_share":5,
            "industrial_share":5,"other_share":5,"residential_MWh":0,"commercial_MWh":0,
            "industrial_MWh":0,"other_MWh":0,"total_MWh":0,"roof_area_m2":0}),
            selection=None,page_size=15),
    ])
    return


@app.cell
def _(county_table, mo):
    mo.stop(county_table.empty)
    state_run_ui = mo.ui.run_button(label="Build hourly DG for every county of the state")
    mo.vstack([
        mo.md("""### State hourly DG

    Builds `DG` for every county of the state for the selected year. Each
    county needs its weather for the year, so the first build of a state can
    take a long time; results are cached. Counties that fail are listed."""),
        state_run_ui,
    ])
    return (state_run_ui,)


@app.cell
def _(DG, county_fips, mo, pd, state, state_counties, state_run_ui, year):
    mo.stop(not state_run_ui.value)
    _results,state_failures = {},{}
    for _county in mo.status.progress_bar(state_counties[state],title=f"Building {state} {year} DG",
            show_eta=True,show_rate=True,remove_on_exit=True):
        try:
            _results[county_fips[(state,_county)]] = DG(state,_county,year)["elec_dg_MW"]
        except Exception as _err:
            state_failures[_county] = str(_err)
    state_hourly = pd.DataFrame(_results)
    return state_failures, state_hourly


@app.cell
def _(
    counties_by_fips,
    county_tzoffset,
    eia,
    mo,
    np,
    pd,
    plt,
    state,
    state_counties,
    state_failures,
    state_hourly,
    year,
):
    _total = -state_hourly.sum(axis=1)
    _offset = np.mean([county_tzoffset[(state,x)] for x in state_counties[state]])
    _local = _total.copy()
    _local.index = (_local.index + pd.Timedelta(hours=_offset)).tz_localize(None)
    _fig,(_ax1,_ax2) = plt.subplots(1,2,figsize=(12,4))
    (_total/1e3).plot(ax=_ax1,lw=0.4)
    _ax1.set_title(f"{state} total DG {year} (sum of {state_hourly.shape[1]} counties)")
    _ax1.set_ylabel("GW")
    _ax1.set_xlabel("UTC")
    _ax1.grid(alpha=0.3)
    _profile = _local.groupby([_local.index.month,_local.index.hour]).mean().unstack(0)
    _image = _ax2.imshow(_profile.values/1e3,aspect="auto",origin="lower",cmap="viridis")
    _ax2.set_xticks(range(12),[str(x) for x in _profile.columns])
    _ax2.set_xlabel("Month")
    _ax2.set_ylabel("Hour (local standard time)")
    _ax2.set_title("Average day (GW)")
    _fig.colorbar(_image,ax=_ax2)
    _fig.tight_layout()
    _annual = (-state_hourly.sum()).rename("MWh").sort_values(ascending=False).to_frame()
    _annual.insert(0,"county",[counties_by_fips.get(x,x) for x in _annual.index])
    _annual["peak_MW"] = -state_hourly.min()
    _expected = eia["tot_mwh"].sum()
    _items = [
        mo.hstack([
            mo.stat(f"{_total.sum()/1e3:,.0f} GWh",label="Sum of county DG"),
            mo.stat(f"{_expected/1e3:,.0f} GWh",label="EIA-861M state total"),
            mo.stat(f"{100*(_total.sum()-_expected)/_expected:+.2f}%",label="Difference",
                caption="from failed counties, missing months, or December hours in the next UTC year"),
            mo.stat(f"{_total.max()/1e3:,.2f} GW",label="State peak DG"),
        ],justify="start"),
        _fig,
        mo.ui.table(_annual.round(1),selection=None,page_size=10),
    ]
    if state_failures:
        _items.append(mo.callout(mo.md("Counties that failed:\n\n"
            + "\n".join(f"- {x}: {y}" for x,y in state_failures.items())),kind="warn"))
    mo.vstack(_items)
    return


@app.cell(hide_code=True)
def _(county, mo, state, year):
    mo.md(f"""
    ## County: {county} {state}, {year}
    """)
    return


@app.cell
def _(DG, county, mo, pd, state, year):
    try:
        with mo.status.spinner(f"Building DG for {county} {state} {year}"):
            county_dg = DG(state,county,year)
        county_error = None
    except Exception as _err:
        county_dg = pd.DataFrame()
        county_error = str(_err)
    return county_dg, county_error


@app.cell
def _(
    Rooftop,
    SECTORS,
    allocation,
    county,
    county_dg,
    county_error,
    county_fips,
    mo,
    roofs,
    state,
):
    mo.stop(county_error is not None,mo.callout(f"DG for {county} {state}: {county_error}",kind="danger"))
    _fips = county_fips[(state,county)]
    _row = allocation.loc[_fips] if _fips in allocation.index else None
    _stats = [
        mo.stat(f"{-county_dg['elec_dg_MW'].sum()/1e3:,.1f} GWh",label="Annual DG"),
        mo.stat(f"{-county_dg['elec_dg_MW'].min():,.1f} MW",label="Peak DG"),
    ]
    if _row is not None:
        _stats.append(mo.stat("OEDI roof area" if _row["method"] == "oedi" else "housing units / floor area",
            label="Allocation"))
        _stats.append(mo.stat(f"{_row['residential']:.4f}",label="Residential share"))
        _stats.append(mo.stat(f"{_row['commercial']:.4f}",label="Other sectors share"))
    if not roofs.empty and _fips in roofs.index:
        _stats.append(mo.stat(f"{roofs.loc[_fips,'coverage']:.0%}",label="OEDI population coverage"))
    _orientations = Rooftop.orientations(state,county) if _row is not None and _row["method"] == "oedi" else None
    if _orientations:
        _text = "Roof orientations (OEDI): " + ", ".join(
            f"{'flat' if i == 0 and t == 10.0 and a == 180.0 else f'{a:.0f}°'} at {t:.1f}° tilt ({w:.0%})"
            for i,(t,a,w) in enumerate(_orientations))
    else:
        _text = "Roof orientation: 20° tilt facing south (no OEDI data)"
    _energy = (-county_dg[[f"elec_dg_{x}_MW" for x in SECTORS]].sum()/1e3).rename("GWh")
    _energy.index = SECTORS
    mo.vstack([
        mo.hstack(_stats,justify="start",wrap=True),
        mo.md(_text),
        mo.ui.table(_energy.round(2).to_frame(),selection=None),
    ])
    return


@app.cell
def _(mo):
    _options = {"All year":0} | {x:i for i,x in enumerate(
        ["January","February","March","April","May","June","July","August",
         "September","October","November","December"],1)}
    month_ui = mo.ui.dropdown(options=_options,value="All year",label="Month:")
    sector_ui = mo.ui.multiselect(options=["total","residential","commercial","industrial","other"],
        value=["total"],label="Show:")
    mo.hstack([month_ui,sector_ui],justify="start")
    return month_ui, sector_ui


@app.cell
def _(
    county,
    county_dg,
    county_error,
    mo,
    month_ui,
    plt,
    sector_ui,
    state,
    year,
):
    mo.stop(county_error is not None)
    _data = county_dg if not month_ui.value else county_dg[county_dg.index.month == month_ui.value]
    _fig,_ax = plt.subplots(figsize=(12,4))
    for _sector in sector_ui.value or ["total"]:
        _column = "elec_dg_MW" if _sector == "total" else f"elec_dg_{_sector}_MW"
        _ax.plot(_data.index,_data[_column],lw=0.5 if not month_ui.value else 1.0,label=_sector)
    _ax.set_title(f"{county} {state} hourly DG {year}")
    _ax.set_ylabel("MW (negative load)")
    _ax.set_xlabel("UTC")
    _ax.grid(alpha=0.3)
    _ax.legend(fontsize=8)
    _fig.tight_layout()
    _fig
    return


@app.cell
def _(
    county,
    county_dg,
    county_error,
    county_tzoffset,
    mo,
    pd,
    plt,
    state,
    year,
):
    mo.stop(county_error is not None)
    _scaling = county_dg.scaling
    _months = [str(x) for x in _scaling.index.get_level_values("month").unique()]
    _sum = _scaling.groupby(level="month")[["simulated_MWh","actual_MWh"]].sum()
    _res = _scaling.xs("residential",level="sector")
    _fig,(_ax1,_ax2) = plt.subplots(1,2,figsize=(12,4))
    _x = range(len(_months))
    _ax1.bar([x-0.2 for x in _x],_sum["simulated_MWh"]/1e3,width=0.4,label="PVWatts of EIA capacity")
    _ax1.bar([x+0.2 for x in _x],_sum["actual_MWh"]/1e3,width=0.4,label="EIA generation (allocated)")
    _ax1.set_xticks(list(_x),_months,rotation=90)
    _ax1.set_ylabel("GWh")
    _ax1.set_title(f"{county} {state} {year}: simulated vs EIA (all sectors)")
    _ax1.set_ylim(top=1.35*_sum.max().max()/1e3)
    _ax1.legend(fontsize=8,loc="upper left")
    _ax1.grid(alpha=0.3)
    _ax3 = _ax1.twinx()
    _ax3.plot(list(_x),_res["scaling"].values,color="k",marker="o",label="residential scaling")
    _ax3.axhline(1.0,color="k",lw=0.5,ls=":")
    _ax3.set_ylabel("Scaling factor")
    _ax3.legend(fontsize=8,loc="upper right")
    _local = -county_dg["elec_dg_MW"]
    _local.index = (_local.index + pd.Timedelta(hours=county_tzoffset[(state,county)])).tz_localize(None)
    _profile = _local.groupby([_local.index.month,_local.index.hour]).mean().unstack(0)
    _image = _ax2.imshow(_profile.values,aspect="auto",origin="lower",cmap="viridis")
    _ax2.set_xticks(range(len(_profile.columns)),[str(x) for x in _profile.columns])
    _ax2.set_xlabel("Month")
    _ax2.set_ylabel("Hour (local standard time)")
    _ax2.set_title("Average day (MW)")
    _fig.colorbar(_image,ax=_ax2)
    _fig.tight_layout()
    mo.vstack([
        _fig,
        mo.accordion({"Monthly scaling table":mo.ui.table(_scaling.reset_index().assign(
            month=lambda x: x["month"].astype(str)).round(3),selection=None,page_size=12)}),
        mo.download(data=county_dg.to_csv().encode(),filename=f"dg_{state}_{county.replace(' ','_')}_{year}.csv",
            mimetype="text/csv",label="Download hourly DG (CSV)"),
    ])
    return


@app.cell(hide_code=True)
def _(mo):
    mo.md(r"""
    ## Year by year
    """)
    return


@app.cell
def _(mo, years):
    years_ui = mo.ui.multiselect(options=[str(x) for x in years],value=[str(x) for x in years[:3]],
        label="Years:")
    years_run_ui = mo.ui.run_button(label="Compare the county over these years")
    mo.hstack([years_ui,years_run_ui],justify="start")
    return years_run_ui, years_ui


@app.cell
def _(EIA_SECTORS, SECTORS, SmallScaleSolar, mo, pd, plt, state, years_ui):
    # EIA state totals by year (cheap)
    _years = sorted(int(x) for x in years_ui.value)
    mo.stop(not _years,mo.md("Select one or more years."))
    _rows = {}
    for _year in _years:
        try:
            _data = SmallScaleSolar(_year,state).droplevel("state")
        except Exception as _err:
            _rows[_year] = {"error":str(_err)}
            continue
        _row = {}
        for _sector in SECTORS:
            _prefix = EIA_SECTORS[_sector]
            if _prefix is None:
                _mwh = (_data["tot_mwh"] - _data[["res_mwh","com_mwh","ind_mwh"]].sum(axis=1)).clip(lower=0).sum()
                _mw = max(0.0,_data["tot_mw"].iloc[-1] - _data[["res_mw","com_mw","ind_mw"]].iloc[-1].sum())
            else:
                _mwh = _data[f"{_prefix}_mwh"].sum()
                _mw = _data[f"{_prefix}_mw"].iloc[-1]
            _row[f"{_sector}_GWh"] = _mwh / 1e3
            _row[f"{_sector}_MW"] = _mw
        _row["months"] = int(_data["tot_mwh"].notna().sum())
        _rows[_year] = _row
    state_years = pd.DataFrame(_rows).T
    state_years.index.name = "year"
    _ok = state_years.dropna(subset=[f"{SECTORS[0]}_GWh"]) if f"{SECTORS[0]}_GWh" in state_years else state_years
    _fig,_ax = plt.subplots(figsize=(8,3.5))
    _bottom = 0
    for _sector in SECTORS:
        if f"{_sector}_GWh" in _ok:
            _ax.bar([str(x) for x in _ok.index],_ok[f"{_sector}_GWh"],bottom=_bottom,label=_sector)
            _bottom = _bottom + _ok[f"{_sector}_GWh"].values
    _ax.set_ylabel("GWh")
    if not isinstance(_bottom,int):
        _ax.set_ylim(top=1.25*max(_bottom))
    _ax.set_title(f"{state} EIA-861M small-scale PV generation by year")
    _ax.grid(alpha=0.3,axis="y")
    _ax.legend(fontsize=8)
    _fig.tight_layout()
    mo.vstack([_fig,mo.ui.table(state_years.astype(object).round(1) if "error" not in state_years
        else state_years,selection=None)])
    return


@app.cell
def _(DG, SECTORS, county, mo, pd, state, years_run_ui, years_ui):
    mo.stop(not years_run_ui.value,mo.md(f"Press the button to build {county} {state} DG for each selected year."))
    _rows,county_year_failures = {},{}
    _years = sorted(int(x) for x in years_ui.value)
    for _year in mo.status.progress_bar(_years,title=f"Building {county} {state} DG",remove_on_exit=True):
        try:
            _data = DG(state,county,_year)
        except Exception as _err:
            county_year_failures[_year] = str(_err)
            continue
        _row = {f"{x}_GWh":-_data[f"elec_dg_{x}_MW"].sum()/1e3 for x in SECTORS}
        _row["total_GWh"] = -_data["elec_dg_MW"].sum()/1e3
        _row["peak_MW"] = -_data["elec_dg_MW"].min()
        _shares = _data.scaling["share"].groupby(level="sector").first()
        _row["residential_share"] = _shares["residential"]
        _row["commercial_share"] = _shares["commercial"]
        _res = _data.scaling.xs("residential",level="sector")["scaling"]
        _row["scaling_min"] = _res.min()
        _row["scaling_mean"] = _res.mean()
        _row["scaling_max"] = _res.max()
        _row["missing_hours"] = int(_data["elec_dg_MW"].isna().sum())
        _rows[_year] = _row
    county_years = pd.DataFrame(_rows).T
    county_years.index.name = "year"
    return county_year_failures, county_years


@app.cell
def _(
    SECTORS,
    county,
    county_year_failures,
    county_years,
    mo,
    plt,
    state,
):
    _items = []
    if not county_years.empty:
        _fig,(_ax1,_ax2) = plt.subplots(1,2,figsize=(12,3.5))
        _x = [str(x) for x in county_years.index]
        _bottom = 0
        for _sector in SECTORS:
            _ax1.bar(_x,county_years[f"{_sector}_GWh"],bottom=_bottom,label=_sector)
            _bottom = _bottom + county_years[f"{_sector}_GWh"].values
        _ax1.set_ylabel("GWh")
        _ax1.set_ylim(top=1.25*county_years["total_GWh"].max())
        _ax1.set_title(f"{county} {state} DG by year")
        _ax1.legend(fontsize=8)
        _ax1.grid(alpha=0.3,axis="y")
        _ax2.plot(_x,county_years["scaling_mean"],marker="o",color="k",label="mean")
        _ax2.fill_between(_x,county_years["scaling_min"],county_years["scaling_max"],alpha=0.2,
            color="k",label="min to max")
        _ax2.axhline(1.0,lw=0.5,ls=":",color="k")
        _ax2.set_title("Monthly residential scaling factor")
        _ax2.legend(fontsize=8)
        _ax2.grid(alpha=0.3)
        _fig.tight_layout()
        _items += [_fig,mo.ui.table(county_years.round(4),selection=None)]
    if county_year_failures:
        _items.append(mo.callout(mo.md("Years that failed:\n\n"
            + "\n".join(f"- {x}: {y}" for x,y in county_year_failures.items())),kind="warn"))
    mo.vstack(_items)
    return


@app.cell
def _(Counties):
    counties_by_fips = dict(zip(Counties()["FIPS"],Counties()["COUNTY"]))
    return (counties_by_fips,)


@app.cell
def _():
    import marimo as mo
    import datetime as dt
    import warnings
    import numpy as np
    import pandas as pd
    import matplotlib.pyplot as plt
    from fips import Counties
    from dgen import DG, SmallScaleSolar, Rooftop, shares

    warnings.simplefilter("ignore")
    return Counties, DG, Rooftop, SmallScaleSolar, dt, mo, np, pd, plt, shares


if __name__ == "__main__":
    app.run()
