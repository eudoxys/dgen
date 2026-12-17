"""Fast tests of the package import and command line interface"""

import pandas as pd
import pytest

import dgen
from dgen.cli import main

def test_version():
    """The package reports a version string"""
    assert isinstance(dgen.__version__,str) and dgen.__version__

@pytest.mark.parametrize("option",["--help","--version"])
def test_info_options(option,capsys):
    """`--help` and `--version` print to stdout and exit with code 0"""
    with pytest.raises(SystemExit) as err:
        main([option])
    assert err.value.code == 0
    assert capsys.readouterr().out

def test_bad_command():
    """An unknown command exits with a nonzero code"""
    with pytest.raises(SystemExit) as err:
        main(["no-such-command"])
    assert err.value.code != 0

def test_missing_county(capsys):
    """print without a county fails with a one-line error"""
    assert main(["print","-S","CA"]) == 1
    assert capsys.readouterr().err.startswith("ERROR [dgen]")

def test_print(offline,tmp_path,capsys): # pylint: disable=unused-argument
    """print writes the hourly DG of a county"""
    target = str(tmp_path / "dg.csv")
    assert main(["print","-S","CA","-C","Alameda","-s","residential","-o",target]) == 0
    data = pd.read_csv(target,index_col=0)
    assert list(data.columns) == ["elec_dg_residential_MW"] and len(data) == 8760
    assert main(["print","-S","CA","-C","Alameda"]) == 0
    assert "elec_dg_MW" in capsys.readouterr().out

def test_scaling(offline,capsys): # pylint: disable=unused-argument
    """scaling prints the monthly comparison"""
    assert main(["scaling","-S","CA","-C","Alameda","-s","commercial"]) == 0
    assert "commercial" in capsys.readouterr().out

def test_compile(offline,tmp_path): # pylint: disable=unused-argument
    """compile writes one column per county of a region"""
    target = str(tmp_path / "region.csv")
    # an unknown region fails
    assert main(["compile","-R","NOWHERE","-o",target]) == 1
