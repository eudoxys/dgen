"""Fast tests of `dgen.pvwatts` with clear-sky weather"""

import numpy as np
import pytest

from dgen.pvwatts import PVSystem, pvwatts
import synthetic # pylint: disable=import-error

@pytest.fixture(name="weather",scope="module")
def fixture_weather():
    """A year of clear-sky weather at Alameda CA"""
    return synthetic.weather("CA","Alameda",2018)

def test_output(weather):
    """Output is per MW, nonnegative, zero at night, on the weather index"""
    output = pvwatts(weather,synthetic.LAT,synthetic.LON)
    assert output.index.equals(weather.index)
    assert (output >= 0).all()
    assert output.max() < 1.2
    assert 0.15 < output.mean() < 0.35 # clear-sky capacity factor
    assert (output[output.index.hour == 8] == 0).all() # 00:00 PST
    assert output.idxmax().hour in (19,20,21) # around solar noon (UTC)

def test_settings(weather):
    """Orientation and temperature settings change the output as expected"""
    south = pvwatts(weather,synthetic.LAT,synthetic.LON)
    west = pvwatts(weather,synthetic.LAT,synthetic.LON,PVSystem(azimuth_deg=270.0))
    assert west.sum() < south.sum()
    hot = weather.assign(temperature_degF=100.0)
    assert pvwatts(hot,synthetic.LAT,synthetic.LON).sum() < south.sum()
    windy = pvwatts(weather,synthetic.LAT,synthetic.LON,PVSystem(wind_speed_mps=10.0))
    assert windy.sum() > south.sum()

def test_wind(weather):
    """Wind speed comes from the weather unless the system sets a constant"""
    base = pvwatts(weather,synthetic.LAT,synthetic.LON)
    windy = pvwatts(weather.assign(wind_mps=10.0),synthetic.LAT,synthetic.LON)
    assert windy.sum() > base.sum()
    fixed = PVSystem(wind_speed_mps=3.0)
    assert np.allclose(pvwatts(weather.assign(wind_mps=10.0),synthetic.LAT,synthetic.LON,fixed),base)
    gaps = weather.copy()
    gaps.loc[gaps.index[4000:4010],"wind_mps"] = np.nan
    assert pvwatts(gaps,synthetic.LAT,synthetic.LON).notna().all()
    with pytest.warns(UserWarning,match="no wind speed"):
        calm = pvwatts(weather.drop("wind_mps",axis=1),synthetic.LAT,synthetic.LON)
    assert np.allclose(calm,pvwatts(weather,synthetic.LAT,synthetic.LON,PVSystem(wind_speed_mps=1.0)))

def test_missing_column(weather):
    """Weather without irradiance raises ValueError"""
    with pytest.raises(ValueError):
        pvwatts(weather.drop("direct_Wpms",axis=1),synthetic.LAT,synthetic.LON)

def test_nan_weather(weather):
    """Missing irradiance gives zero output, not NaN"""
    data = weather.copy()
    data.iloc[4000:4010] = np.nan
    output = pvwatts(data,synthetic.LAT,synthetic.LON)
    assert output.notna().all()
