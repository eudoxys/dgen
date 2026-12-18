"""Tests of `dgen.rooftop` (fast tests use synthetic partition summaries)"""

import io

import numpy as np
import pandas as pd
import pytest

from fips import Counties
from dgen import rooftop
from dgen.rooftop import Rooftop, FLAT_TILT_DEG

FIPS = list(Counties("DE")["FIPS"]) # 10001 Kent, 10003 New Castle, 10005 Sussex

@pytest.fixture(name="summaries")
def fixture_summaries(monkeypatch):
    """Two Delaware partitions; Kent fully covered, New Castle 20% covered"""
    groups = pd.DataFrame({
        "GEOID":["1","2","3","4","5"],
        "FIPS":[FIPS[0],FIPS[0],FIPS[1],FIPS[1],FIPS[2]],
        "POPULATION":[100,100,100,400,500],
        "LATITUDE":0.0,"LONGITUDE":0.0})
    index = pd.DataFrame({"city":["dover","dover","wilmington"],"state":"DE","year":[2009,2013,2010],
        "planes":[10,5,4],"selected":[True,False,True],
        "west":-80.0,"south":38.0,"east":-74.0,"north":40.0},
        index=pd.Index(["dover_de_09","dover_de_13","wilmington_de_10"],name="city_year"))
    planes = {
        "dover_de_09":pd.DataFrame({"FIPS":[FIPS[0]]*3,"aspect":[0,5,3],
            "area_m2":[500.0,300.0,200.0],"tilt_area":[0.0,9000.0,4000.0],"planes":[1,1,1]}),
        "wilmington_de_10":pd.DataFrame({"FIPS":[FIPS[1]],"aspect":[5],
            "area_m2":[50.0],"tilt_area":[1000.0],"planes":[1]}),
    }
    covered = {"dover_de_09":["1","2"],"wilmington_de_10":["3"]}
    monkeypatch.setattr(rooftop,"_blockgroups",lambda: groups)
    monkeypatch.setattr(rooftop,"partitions",lambda: index)
    monkeypatch.setattr(rooftop,"_bounds",lambda fips: (-76.0,38.4,-75.0,39.9))
    def summarize(city_year,refresh=False): # pylint: disable=unused-argument
        assert city_year != "dover_de_13" # not selected
        return planes[city_year],pd.DataFrame({"GEOID":covered[city_year]})
    monkeypatch.setattr(rooftop,"_summarize",summarize)
    monkeypatch.setattr(Rooftop,"_data",{})

def test_summary(summaries): # pylint: disable=unused-argument
    """Coverage, covered flag, areas and tilts by county"""
    data = Rooftop("DE")
    assert list(data.index) == FIPS
    assert np.allclose(data["coverage"],[1.0,0.2,0.0])
    assert list(data["covered"]) == [True,False,False]
    assert np.allclose(data["area_m2"],[1000.0,50.0,0.0])
    assert data.loc[FIPS[0],"total_area_m2"] == pytest.approx(1000.0)
    assert np.isnan(data.loc[FIPS[1],"total_area_m2"])
    assert data.loc[FIPS[0],"tilt_5_deg"] == pytest.approx(30.0)
    assert data.loc[FIPS[0],"area_0_m2"] == pytest.approx(500.0)

def test_orientations(summaries): # pylint: disable=unused-argument
    """Covered counties get one orientation per aspect class; others None"""
    result = Rooftop.orientations("DE","Kent")
    assert result == [(FLAT_TILT_DEG,180.0,0.5),(20.0,90.0,0.2),(30.0,180.0,0.3)]
    assert Rooftop.orientations("DE","New Castle") is None
    with pytest.raises(ValueError):
        Rooftop.orientations("DE","Nowhere")

def test_first_vertex():
    """The first vertex of WKT polygons and multipolygons is extracted"""
    wkt = pd.Series(["MULTIPOLYGON(((-75.5 39.1,-75.4 39.2)))","POLYGON ((-121.9 37.5, 0 0))"])
    xy = rooftop._first_vertex(wkt) # pylint: disable=protected-access
    assert np.allclose(xy["lon"],[-75.5,-121.9]) and np.allclose(xy["lat"],[39.1,37.5])

def test_http_file(monkeypatch):
    """The range-request file reads, seeks and spans blocks"""
    content = bytes(range(256)) * 100
    class Reply(io.BytesIO):
        """Fake HTTP reply"""
        def __enter__(self):
            return self
        def __exit__(self,*args):
            return False
    def urlopen(request,timeout=None): # pylint: disable=unused-argument
        start,stop = [int(x) for x in request.headers["Range"][6:].split("-")]
        return Reply(content[start:stop+1])
    monkeypatch.setattr(rooftop.urllib.request,"urlopen",urlopen)
    monkeypatch.setattr(rooftop._HttpFile,"BLOCK",1000) # pylint: disable=protected-access
    source = rooftop._HttpFile("http://x",len(content)) # pylint: disable=protected-access
    source.seek(990)
    assert source.read(20) == content[990:1010]
    source.seek(-5,io.SEEK_END)
    assert source.read() == content[-5:]
    assert source.tell() == len(content)

def test_urlread_retries(monkeypatch):
    """Transient network errors are retried; other HTTP errors are not"""
    calls = []
    class Reply(io.BytesIO):
        """Fake HTTP reply"""
        def __enter__(self):
            return self
        def __exit__(self,*args):
            return False
    def flaky(request,timeout=None): # pylint: disable=unused-argument
        calls.append(request)
        if len(calls) < 3:
            reset = ConnectionResetError(104,"Connection reset by peer")
            raise rooftop.urllib.error.URLError(reset)
        return Reply(b"ok")
    monkeypatch.setattr(rooftop.urllib.request,"urlopen",flaky)
    monkeypatch.setattr(rooftop,"RETRY_DELAY",0)
    assert rooftop._urlread("http://x") == b"ok" and len(calls) == 3 # pylint: disable=protected-access
    def missing(request,timeout=None): # pylint: disable=unused-argument
        calls.append(request)
        raise rooftop.urllib.error.HTTPError(request,404,"Not Found",None,None)
    calls.clear()
    monkeypatch.setattr(rooftop.urllib.request,"urlopen",missing)
    with pytest.raises(rooftop.urllib.error.HTTPError):
        rooftop._urlread("http://x") # pylint: disable=protected-access
    assert len(calls) == 1
    def down(request,timeout=None): # pylint: disable=unused-argument
        calls.append(request)
        raise ConnectionResetError(104,"Connection reset by peer")
    calls.clear()
    monkeypatch.setattr(rooftop.urllib.request,"urlopen",down)
    with pytest.raises(OSError):
        rooftop._urlread("http://x") # pylint: disable=protected-access
    assert len(calls) == rooftop.RETRIES

@pytest.mark.network
def test_dover():
    """Dover DE lidar: Kent County is covered, flat and sloped roofs present"""
    planes,covered = rooftop._summarize("dover_de_09") # pylint: disable=protected-access
    assert set(planes["FIPS"]) == {"10001"}
    assert planes["area_m2"].sum() > 1e6
    assert set(planes["aspect"]) >= {0,5}
    assert len(covered) > 10
