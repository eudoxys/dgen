"""Tests of `dgen.allocation` (fast tests use synthetic tables)"""

import numpy as np
import pandas as pd
import pytest

from fips import Counties
from dgen import allocation
from dgen.allocation import shares, HousingUnits, FloorArea

FIPS = list(Counties("DE")["FIPS"]) # 10001 Kent, 10003 New Castle, 10005 Sussex

@pytest.fixture(name="tables")
def fixture_tables(monkeypatch):
    """Delaware: housing units 100/300/600, floor area 1/2/7, Kent covered by OEDI"""
    monkeypatch.setattr(HousingUnits,"get",classmethod(
        lambda cls,s,y: pd.Series([100.0,300.0,600.0],index=FIPS)))
    monkeypatch.setattr(FloorArea,"get",classmethod(
        lambda cls,s: pd.Series([1.0,2.0,7.0],index=FIPS)))
    roofs = pd.DataFrame({"covered":[True,False,False],
        "total_area_m2":[1000.0,np.nan,np.nan]},index=pd.Index(FIPS,name="FIPS"))
    monkeypatch.setattr(allocation,"Rooftop",lambda state: roofs)

def test_shares_sum_to_one(tables): # pylint: disable=unused-argument
    """Each sector's shares sum to one over the state"""
    data = shares("DE",2018)
    for sector in allocation.SECTORS:
        assert data[sector].sum() == pytest.approx(1.0)
    assert list(data["method"]) == ["oedi","fallback","fallback"]

def test_ratio_to_oedi(tables): # pylint: disable=unused-argument
    """Fallback counties are converted to roof area with the covered counties' ratio"""
    data = shares("DE",2018)
    # residential: Kent 1000 m2 for 100 units -> 10 m2/unit; others 3000 and 6000
    assert np.allclose(data["residential"],np.array([1000,3000,6000])/10000)
    # commercial: Kent 1000 m2 for 1 -> 1000 per unit; others 2000 and 7000
    assert np.allclose(data["commercial"],np.array([1000,2000,7000])/10000)
    assert np.allclose(data["industrial"],data["commercial"])

def test_without_rooftop(tables): # pylint: disable=unused-argument
    """rooftop=False uses housing units and floor area everywhere"""
    data = shares("DE",2018,rooftop=False)
    assert np.allclose(data["residential"],[0.1,0.3,0.6])
    assert np.allclose(data["commercial"],[0.1,0.2,0.7])
    assert (data["method"] == "fallback").all()

def test_no_basis(monkeypatch,tables): # pylint: disable=unused-argument
    """A state with no allocation basis raises ValueError"""
    monkeypatch.setattr(FloorArea,"get",classmethod(lambda cls,s: pd.Series(0.0,index=FIPS)))
    with pytest.raises(ValueError):
        shares("DE",2018,rooftop=False)

def test_floor_area_region():
    """States outside the floor area regions raise ValueError"""
    with pytest.raises(ValueError):
        FloorArea("PR")

@pytest.mark.network
def test_census_and_oedi():
    """Housing units, floor area and California shares from the sources"""
    units = HousingUnits.get("CT",2023) # planning regions in the Census table
    assert len(units) == 8 and units.sum() == pytest.approx(HousingUnits("CT")[2023].sum())
    assert (HousingUnits.get("AK",2020) > 0).all() # Valdez-Cordova split
    assert FloorArea.get("CA")["06001"] > 1e8
    data = shares("CA",2018)
    assert data.loc["06001","method"] == "oedi"
    assert data.loc["06003","method"] == "fallback"
    for sector in allocation.SECTORS:
        assert data[sector].sum() == pytest.approx(1.0)
