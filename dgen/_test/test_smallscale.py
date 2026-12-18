"""Tests of `dgen.smallscale` (fast tests read a local file)"""

import pandas as pd
import pytest

from dgen.smallscale import SmallScaleSolar

REGROW = """\ufeffYear,Month,State,Data Status,Residential Capacity (MW),Commercial Capacity (MW),Industrial Capacity (MW),Total Capacity (MW),Residential Generation (MWh),Commercial Generation (MWh),Industrial Generation (MWh),Total Generation (MWh)
2018,1,CA,Final,"4,162.804","1,558.903",934.243,"6,655.950","414,336.817","169,236.099","101,465.549","685,038.465"
2018,2,CA,Final,"4,222.677","1,585.727",939.872,"6,748.276","460,476.790","184,107.351","105,995.608","750,579.748"
2018,1,NV,Final,100.0,50.0,.,150.0,"12,000.0",6000.0,,18000.0
2019,1,CA,Final,1,1,1,3,10,10,10,30
"""

@pytest.fixture(name="source")
def fixture_source(tmp_path):
    """A local file in the REGROW `wecc_dg_solar.csv` layout"""
    path = tmp_path / "wecc_dg_solar.csv"
    path.write_text(REGROW,encoding="utf-8")
    return str(path)

def test_source(source):
    """Local files are parsed, with thousands separators and blanks"""
    data = SmallScaleSolar(2018,source=source)
    assert list(data.columns) == SmallScaleSolar.COLUMNS
    assert data.index.names == ["month","state"]
    assert len(data) == 3
    row = data.loc[(pd.Period("2018-01",freq="M"),"CA")]
    assert row["res_mw"] == pytest.approx(4162.804)
    assert row["tot_mwh"] == pytest.approx(685038.465)
    assert data.loc[(pd.Period("2018-01",freq="M"),"NV"),"ind_mwh"] == 0.0

def test_source_selection(source):
    """Years and states are selected"""
    assert len(SmallScaleSolar(2018,"CA",source=source)) == 2
    assert len(SmallScaleSolar([2018,2019],["CA"],source=source)) == 3
    assert len(SmallScaleSolar(2019,"NV",source=source)) == 0

def test_early_year():
    """Years before 2017 raise ValueError"""
    with pytest.raises(ValueError):
        SmallScaleSolar(2016)

@pytest.mark.network
def test_eia_2018():
    """EIA-861M 2018 has 12 months for California"""
    data = SmallScaleSolar(2018,"CA")
    assert len(data) == 12
    assert (data["tot_mwh"] > 0).all()
    assert data.loc[(pd.Period("2018-01",freq="M"),"CA"),"tot_mwh"] == pytest.approx(685038.465)
