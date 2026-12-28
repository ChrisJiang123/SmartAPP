"""Create a single planar MultiPolygon layer without touching the input datasets."""

import base64
import sqlite3
import struct
from contextlib import closing
from typing import Any

import shapely as sh  # type: ignore[import-untyped]
from pyproj import CRS
from sa_spec.models import Issue

# GeoPackage core tables only. A fixed epoch makes repeated exports byte-identical.
SCHEMA = """
PRAGMA application_id = 1196444487;
PRAGMA user_version = 10300;
PRAGMA foreign_keys = ON;
CREATE TABLE gpkg_spatial_ref_sys (
    srs_name TEXT NOT NULL, srs_id INTEGER PRIMARY KEY, organization TEXT NOT NULL,
    organization_coordsys_id INTEGER NOT NULL, definition TEXT NOT NULL, description TEXT
);
CREATE TABLE gpkg_contents (
    table_name TEXT PRIMARY KEY, data_type TEXT NOT NULL, identifier TEXT UNIQUE,
    description TEXT DEFAULT '', last_change DATETIME NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
    min_x DOUBLE, min_y DOUBLE, max_x DOUBLE, max_y DOUBLE,
    srs_id INTEGER REFERENCES gpkg_spatial_ref_sys(srs_id)
);
CREATE TABLE gpkg_geometry_columns (
    table_name TEXT NOT NULL UNIQUE REFERENCES gpkg_contents(table_name), column_name TEXT NOT NULL,
    geometry_type_name TEXT NOT NULL, srs_id INTEGER NOT NULL REFERENCES gpkg_spatial_ref_sys(srs_id),
    z TINYINT NOT NULL, m TINYINT NOT NULL, PRIMARY KEY (table_name,column_name)
);
CREATE TABLE uncovered (
    fid INTEGER PRIMARY KEY AUTOINCREMENT, geom MULTIPOLYGON NOT NULL, parcel_id TEXT NOT NULL, area_m2 REAL NOT NULL
);
"""


def layer(code: int, records: list[tuple[str, Any]]) -> str:
    try:
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(SCHEMA)
            rows = [
                ("Undefined Cartesian SRS", -1, "NONE", -1, "undefined", None),
                ("Undefined geographic SRS", 0, "NONE", 0, "undefined", None),
            ]
            for epsg in (4326, code):
                crs = CRS.from_epsg(epsg)
                rows.append((crs.name, epsg, "EPSG", epsg, crs.to_wkt(version="WKT1_GDAL"), None))
            db.executemany("INSERT INTO gpkg_spatial_ref_sys VALUES (?,?,?,?,?,?)", rows)
            extent = sh.total_bounds([g for _, g in records]).tolist() if records else [None] * 4
            db.execute(
                """INSERT INTO gpkg_contents VALUES
                ('uncovered','features','uncovered','','1970-01-01T00:00:00.000Z',?,?,?,?,?)""",
                (*extent, code),
            )
            db.execute(
                "INSERT INTO gpkg_geometry_columns VALUES ('uncovered','geom','MULTIPOLYGON',?,0,0)",
                (code,),
            )
            for key, g in records:
                if not g.is_valid or g.is_empty or g.geom_type != "MultiPolygon" or not g.area > 0:
                    raise Issue("balance")
                west, south, east, north = g.bounds
                header = struct.pack("<2sBBi4d", b"GP", 0, 3, code, west, east, south, north)
                data = header + sh.to_wkb(g, byte_order=1, output_dimension=2, flavor="iso")
                db.execute(
                    "INSERT INTO uncovered(geom,parcel_id,area_m2) VALUES(?,?,?)", (data, key, g.area)
                )
            db.commit()
            raw = db.serialize()
        with closing(sqlite3.connect(":memory:")) as check:
            check.deserialize(raw)
            if check.execute("PRAGMA quick_check").fetchone() != ("ok",):
                raise Issue("gpkg")
            cursor = check.execute("SELECT parcel_id,geom,area_m2 FROM uncovered ORDER BY fid")
            for (key, original), (label, blob, area) in zip(records, cursor, strict=True):
                if (
                    key != label
                    or original.area != area
                    or not sh.equals_exact(original, sh.from_wkb(blob[40:]), 0)
                ):
                    raise Issue("gpkg")
        return base64.b64encode(raw).decode()
    except sqlite3.Error as exc:
        raise Issue("gpkg") from exc
