from pathlib import Path


def test_K18_01_no_legacy_ui():
    text = Path("docs/migration/inventory.md").read_text("utf-8")
    for prefix in ("smartgis/web/", "ui/", "apps/"):
        assert "|不搬|" in next(row for row in text.splitlines() if row.startswith("|" + prefix))
    for module in ("distance", "area_units", "parcel_geometry", "buffer_geometry"):
        assert module + ".py" in text
