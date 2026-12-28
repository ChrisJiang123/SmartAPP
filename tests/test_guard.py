import pytest

from tools.guard import check_license, inspect_code


@pytest.mark.parametrize(
    "name,body",
    [
        ("core/sa_data/reader.py", "from sa_server import app"),
        ("core/sa_data/reader.py", "import sa_agent"),
        ("core/sa_agent/run.py", "title='SmartGIS'"),
        ("ui/app/App.vue", "<button>确认执行</button>"),
        ("packs/gis/to.py", "import packs.survey"),
        ("core/sa_agent/other.py", "import shapely"),
    ],
)
def test_invalid_boundaries(name, body):
    with pytest.raises(ValueError):
        inspect_code(name, body, {"input"})


@pytest.mark.parametrize("lic", ["GPL-3.0", "AGPL-3.0", "unknown", "CC-BY-NC", "MIT AND GPL-2.0"])
def test_forbidden_license(lic):
    with pytest.raises(ValueError):
        check_license(lic)
