"""Tests of `dgen.dg` (fast tests use synthetic inputs; network tests use Alameda CA 2018)"""

import os
import warnings

import numpy as np
import pandas as pd
import pytest

from dgen.dg import DG, SECTORS, CACHE_VERSION, compile as dg_compile
from dgen.pvwatts import PVSystem
import synthetic # pylint: disable=import-error

def _local_month(index:pd.DatetimeIndex,offset:float=-8.0) -> pd.PeriodIndex:
    """Local standard time month of each hour, clipped to the year (as `DG` does)"""
    local = (index + pd.Timedelta(hours=offset)).tz_localize(None)
    year = index[0].year
    local = local.where(local.year == year,pd.Timestamp(year=year,month=1,day=1))
    return local.to_period("M")

def test_shape_and_columns(offline): # pylint: disable=unused-argument
    """One row per UTC hour, UTC hour-beginning index, documented columns"""
    data = DG("CA","Alameda",2018)
    assert list(data.columns) == DG.COLUMNS
    assert len(data) == 8760
    assert data.index.name == "timestamp"
    assert str(data.index.tz) == "UTC"
    assert data.index[0] == pd.Timestamp("2018-01-01 00:00:00+00:00")
    assert data.notna().all().all()

def test_leap_year_and_years(offline): # pylint: disable=unused-argument
    """Leap years have 8784 hours; several years are concatenated"""
    assert len(DG("CA","Alameda",2020)) == 8784
    assert len(DG("CA","Alameda",[2019,2020])) == 8760 + 8784

def test_sign_and_sum(offline): # pylint: disable=unused-argument
    """DG is never positive and the total is the sum of the sectors"""
    data = DG("CA","Alameda",2018)
    assert (data.values <= 0).all()
    total = data[[f"elec_dg_{x}_MW" for x in SECTORS]].sum(axis=1)
    assert np.allclose(total,data["elec_dg_MW"],atol=1e-5)
    assert (data["elec_dg_MW"] < 0).any()

def test_monthly_energy_matches_eia(offline): # pylint: disable=unused-argument
    """Each local month's energy is the share times the EIA generation"""
    data = DG("CA","Alameda",2018)
    month = _local_month(data.index)
    eia = synthetic.smallscale(2018,"CA").droplevel("state")
    energy = -data.groupby(month).sum()
    assert np.allclose(energy["elec_dg_residential_MW"],0.1*eia["res_mwh"],rtol=1e-6)
    assert np.allclose(energy["elec_dg_commercial_MW"],0.1*eia["com_mwh"],rtol=1e-6)
    assert np.allclose(energy["elec_dg_industrial_MW"],0.1*eia["ind_mwh"],rtol=1e-6)
    other = eia["tot_mwh"] - eia["res_mwh"] - eia["com_mwh"] - eia["ind_mwh"]
    assert np.allclose(energy["elec_dg_other_MW"],0.1*other,rtol=1e-6)
    assert np.allclose(energy["elec_dg_MW"],0.1*eia["tot_mwh"],rtol=1e-6)

def test_no_capacity_keeps_energy(offline):
    """Energy in a sector with no reported capacity is shaped, not dropped, without a warning"""
    def smallscale(year,state,**kwargs):
        data = synthetic.smallscale(year,state,**kwargs)
        data["tot_mw"] = data["res_mw"] + data["com_mw"] + data["ind_mw"]
        return data
    offline("SmallScaleSolar",smallscale)
    with warnings.catch_warnings():
        warnings.simplefilter("error",UserWarning)
        data = DG("CA","Alameda",2018)
    assert (data["elec_dg_other_MW"] < 0).any()
    assert np.isnan(data.scaling.xs("other",level="sector")["scaling"]).all()

def test_night_is_zero(offline): # pylint: disable=unused-argument
    """No DG at local midnight"""
    data = DG("CA","Alameda",2018)
    assert (data.loc[data.index.hour == 8,"elec_dg_MW"] == 0).all() # 00:00 PST

def test_scaling(offline): # pylint: disable=unused-argument
    """Scaling holds capacity, simulated and actual energy, and their ratio"""
    data = DG("CA","Alameda",2018)
    scaling = data.scaling
    assert list(scaling.columns) == ["share","capacity_MW","simulated_MWh","actual_MWh","scaling"]
    assert np.allclose(scaling["share"],0.1)
    assert len(scaling) == 12 * len(SECTORS)
    residential = scaling.xs("residential",level="sector")
    assert np.allclose(residential["capacity_MW"],10.0)
    ratio = residential["actual_MWh"] / residential["simulated_MWh"]
    assert np.allclose(residential["scaling"],ratio)

def test_weights(offline): # pylint: disable=unused-argument
    """Weights scale the sectors they name; others keep the default share"""
    base = DG("CA","Alameda",2018)
    scaled = DG("CA","Alameda",2018,weights={"residential":0.2})
    assert np.allclose(scaled["elec_dg_residential_MW"],2*base["elec_dg_residential_MW"],atol=1e-5)
    assert np.allclose(scaled["elec_dg_commercial_MW"],base["elec_dg_commercial_MW"],atol=1e-5)
    single = DG("CA","Alameda",2018,weights=0.05)
    assert np.allclose(single["elec_dg_MW"],0.5*base["elec_dg_MW"],atol=1e-5)

def test_system_changes_shape_not_energy(offline): # pylint: disable=unused-argument
    """A different panel orientation changes the hourly shape, not the monthly energy"""
    base = DG("CA","Alameda",2018)
    west = DG("CA","Alameda",2018,system=PVSystem(azimuth_deg=270.0))
    assert not np.allclose(base["elec_dg_MW"],west["elec_dg_MW"])
    month = _local_month(base.index)
    assert np.allclose(base.groupby(month).sum(),west.groupby(month).sum(),rtol=1e-6)

def test_missing_eia_months(offline):
    """Months EIA has not published are NaN and the year is not cached"""
    offline("SmallScaleSolar",lambda year,state,**kw: synthetic.smallscale(year,state,months=6))
    with pytest.warns(UserWarning,match="EIA-861M has no CA data"):
        data = DG("CA","Alameda",2018)
    assert data.loc["2018-03","elec_dg_MW"].notna().all()
    assert data.loc["2018-09","elec_dg_MW"].isna().all()
    assert not os.path.exists(os.path.join(DG.CACHEDIR,"dgen",str(CACHE_VERSION),"CA","Alameda","DG_2018.csv.gz"))

def test_roof_orientations(offline):
    """OEDI orientations of covered counties set the hourly shape, not the monthly energy"""
    import dgen.dg # pylint: disable=import-outside-toplevel
    base = DG("CA","Alameda",2018)
    offline("Rooftop",type("Roofs",(),{"orientations":classmethod(
        lambda cls,s,c: [(10.0,180.0,0.5),(30.0,90.0,0.25),(30.0,270.0,0.25)])}))
    mixed = DG("CA","Alameda",2018,refresh=True)
    assert not np.allclose(base["elec_dg_MW"],mixed["elec_dg_MW"])
    month = _local_month(base.index)
    assert np.allclose(base.groupby(month).sum(),mixed.groupby(month).sum(),rtol=1e-6)
    # rooftop=False ignores OEDI orientations and is not cached
    plain = DG("CA","Alameda",2018,rooftop=False)
    assert np.allclose(plain["elec_dg_MW"],base["elec_dg_MW"],atol=1e-5)
    assert dgen.dg.DG is DG

def test_weather_wind(offline):
    """Wind speed from the weather changes the hourly shape, not the monthly energy"""
    calm = DG("CA","Alameda",2018,system=PVSystem(wind_speed_mps=0.0))
    windy = DG("CA","Alameda",2018)
    assert not np.allclose(calm["elec_dg_MW"],windy["elec_dg_MW"])
    month = _local_month(calm.index)
    assert np.allclose(calm.groupby(month).sum(),windy.groupby(month).sum(),rtol=1e-6)

def test_weather_without_wind(offline):
    """Weather without wind speed uses the default, with a warning, and is not cached"""
    offline("Weather",lambda *args,**kwargs: synthetic.weather(*args,**kwargs).drop("wind_mps",axis=1))
    with pytest.warns(UserWarning,match="no wind speed"):
        data = DG("CA","Alameda",2018)
    assert data.notna().all().all()
    assert not os.path.exists(os.path.join(DG.CACHEDIR,"dgen",str(CACHE_VERSION),"CA","Alameda","DG_2018.csv.gz"))

def test_cache_roundtrip(offline):
    """A cached year reads back identically, without rebuilding"""
    first = DG("CA","Alameda",2018)
    assert os.path.exists(os.path.join(DG.CACHEDIR,"dgen",str(CACHE_VERSION),"CA","Alameda","DG_2018.csv.gz"))
    def fail(*args,**kwargs):
        raise AssertionError("weather was read although the result is cached")
    offline("Weather",fail)
    second = DG("CA","Alameda",2018)
    pd.testing.assert_frame_equal(first,second,check_freq=False,atol=1e-6)
    pd.testing.assert_frame_equal(first.scaling,second.scaling,atol=1e-6)
    with pytest.raises(AssertionError,match="weather was read"):
        DG("CA","Alameda",2018,refresh=True)

def test_merge(offline): # pylint: disable=unused-argument
    """merge replaces elec_dg_MW on the data index and sets net load"""
    index = pd.date_range("2018-01-01","2018-12-31 23:00",freq="1h",tz="UTC",name="timestamp")
    load = pd.DataFrame({"elec_total_MW":500.0,"elec_dg_MW":-1.0},index=index)
    dg = DG("CA","Alameda",2018)
    result = DG.merge(load,"CA","Alameda",sector="residential")
    assert np.allclose(result["elec_dg_MW"],dg["elec_dg_residential_MW"])
    assert np.allclose(result["elec_net_MW"],500.0 + dg["elec_dg_residential_MW"])
    assert (load["elec_dg_MW"] == -1.0).all() # input unchanged
    total = DG.merge(load[["elec_total_MW"]].iloc[:48],"CA","Alameda")
    assert np.allclose(total["elec_dg_MW"],dg["elec_dg_MW"].iloc[:48])

@pytest.mark.parametrize("args,kwargs",[
    (("XX","Alameda"),{}),
    (("CA","Nowhere"),{}),
    (("CA","Alameda",[]),{}),
    (("CA","Alameda"),{"weights":{"farm":0.1}}),
    (("CA","Alameda"),{"weights":1.5}),
    (("CA","Alameda"),{"system":"south"}),
    ])
def test_invalid_arguments(offline,args,kwargs): # pylint: disable=unused-argument
    """Invalid arguments raise ValueError"""
    with pytest.raises(ValueError):
        DG(*args,**kwargs)

def test_invalid_merge_sector(offline): # pylint: disable=unused-argument
    """merge rejects unknown sectors"""
    with pytest.raises(ValueError):
        DG.merge(pd.DataFrame(),"CA","Alameda",sector="farm")

def test_compile(offline,tmp_path): # pylint: disable=unused-argument
    """compile returns one column per county and writes CSV"""
    data = dg_compile([("CA","Alameda"),("CA","Contra Costa")],years=[2018])
    assert list(data.columns) == ["Alameda CA","Contra Costa CA"]
    assert len(data) == 8760
    target = str(tmp_path / "dg.csv")
    assert dg_compile([("CA","Alameda")],years=[2018],sector="commercial",target=target) is None
    assert pd.read_csv(target,index_col=0).shape == (8760,1)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        with pytest.raises(ValueError):
            dg_compile([("CA","Nowhere")])
    with pytest.raises(ValueError):
        dg_compile("NOWHERE")
    with pytest.raises(ValueError):
        dg_compile([("CA","Alameda")],sector="farm")

@pytest.mark.network
def test_alameda_2018():
    """Alameda CA 2018 from EIA, Census, and NSRDB: shape, sign, and EIA energy"""
    # pylint: disable=import-outside-toplevel
    from dgen.smallscale import SmallScaleSolar
    from dgen.allocation import shares
    data = DG("CA","Alameda",2018)
    assert data.shape == (8760,len(DG.COLUMNS))
    assert data.notna().all().all() and (data.values <= 0).all()
    share = shares("CA",2018).loc["06001"]
    assert share["method"] == "oedi"
    eia = SmallScaleSolar(2018,"CA")
    energy = -data["elec_dg_residential_MW"].groupby(_local_month(data.index)).sum()
    assert np.allclose(energy.values,share["residential"]*eia["res_mwh"].values,rtol=1e-5)
    scaling = data.scaling.xs("residential",level="sector")["scaling"]
    assert scaling.between(0.5,1.5).all()
