"""Tests of `dgen.population` (fast tests use a synthetic table)"""

import pandas as pd
import pytest

from fips import Counties
from dgen.population import Population

@pytest.fixture(name="table")
def fixture_table(monkeypatch):
    """Synthetic population: every county has 1000 people times its index in the state"""
    rows = {}
    for state in ["CT","DE"]:
        for n,fips in enumerate(Counties(state)["FIPS"],1):
            rows[fips] = {2019:1000*n,2020:1000*n,2021:1000*n}
    data = pd.DataFrame(rows).T.astype("Int64")
    # Connecticut counties are gone after 2021, as in the Census files
    data.loc[data.index.str.startswith("09"),2021] = pd.NA
    monkeypatch.setattr(Population,"_data",data)
    return data

def test_state_selection(table): # pylint: disable=unused-argument
    """A state selects its own counties"""
    assert len(Population("DE")) == 3
    assert (Population("DE").index.str[:2] == "10").all()

def test_share(table): # pylint: disable=unused-argument
    """Shares sum to one over a state's counties"""
    counties = Counties("DE")["COUNTY"]
    shares = [Population.share("DE",x,2020) for x in counties]
    assert sum(shares) == pytest.approx(1.0)
    assert shares[0] == pytest.approx(1/6)

def test_nearest_year(table): # pylint: disable=unused-argument
    """Years without the county use the nearest year that reports it"""
    assert Population.share("CT","Fairfield",2023) == pytest.approx(Population.share("CT","Fairfield",2020))
    assert Population.share("DE","Kent",2030) == pytest.approx(Population.share("DE","Kent",2021))

def test_invalid_county(table): # pylint: disable=unused-argument
    """Unknown counties raise ValueError"""
    with pytest.raises(ValueError):
        Population.share("DE","Nowhere",2020)

@pytest.mark.network
def test_census():
    """Census shares of California counties sum to one"""
    shares = [Population.share("CA",x,2018) for x in Counties("CA")["COUNTY"]]
    assert sum(shares) == pytest.approx(1.0)
    assert Population.share("CA","Alameda",2018) == pytest.approx(0.0423,abs=0.001)
