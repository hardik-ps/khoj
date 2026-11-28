"""Load India state and district boundaries into `place` (milestone M1a).

Source: DataMeet "maps" repository (https://github.com/datameet/maps).
  - States/Admin2            state / UT polygons        (CC BY 4.0, repo default)
  - Districts/Census_2011    district polygons, 2011    (CC BY 2.5 India)

Caveats, recorded in `place.attrs` and in `source`:
  * District boundaries and names are Census 2011. Districts created or renamed since
    then are not represented, apart from the renames listed in DISTRICT_ALIASES.
  * The two files spell state names differently and the district file predates Telangana,
    so districts are assigned to states by geometry, not by name.

Run:  python -m app.ingestion.admin_boundaries   (needs DATABASE_URL and internet access)
"""

from __future__ import annotations

import argparse
import json
import re
import urllib.request
from dataclasses import dataclass
from pathlib import Path

import psycopg
import shapefile
from shapely import STRtree, make_valid
from shapely.geometry import MultiPolygon, Polygon, shape
from shapely.geometry.base import BaseGeometry

RAW = "https://raw.githubusercontent.com/datameet/maps/master"
STATE_BASE = "States/Admin2"
DISTRICT_BASE = "Districts/Census_2011/2011_Dist"
EXTS = (".shp", ".dbf", ".shx", ".prj")

DATASET_TAG = "datameet-admin"

# Renames after the 2011 census (name in the 2011 file -> current official name).
DISTRICT_ALIASES = {
    ("Uttar Pradesh", "Allahabad"): "Prayagraj",  # renamed 2018
    ("Uttar Pradesh", "Faizabad"): "Ayodhya",  # renamed 2018
}

SOURCES = {
    "states": dict(
        title="India state boundaries (Admin2)",
        author="DataMeet India community",
        url="https://github.com/datameet/maps/tree/master/States",
        licence="CC-BY-4.0",
        attribution="State boundaries by DataMeet India community (CC BY 4.0)",
    ),
    "districts": dict(
        title="India district boundaries, Census 2011",
        author="DataMeet India community",
        url="https://github.com/datameet/maps/tree/master/Districts/Census_2011",
        licence="CC-BY-2.5-IN",
        attribution=(
            "District boundaries by DataMeet India community, derived from the Census of India "
            "2011 administrative atlas (CC BY 2.5 India)"
        ),
    ),
}


@dataclass
class AdminUnit:
    name: str
    geom: BaseGeometry
    attrs: dict


def slugify(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return s or "unnamed"


def to_valid_multipolygon(geom: BaseGeometry) -> MultiPolygon:
    if not geom.is_valid:
        geom = make_valid(geom)
    if isinstance(geom, Polygon):
        return MultiPolygon([geom])
    if isinstance(geom, MultiPolygon):
        return geom
    polys = [g for g in getattr(geom, "geoms", []) if isinstance(g, (Polygon, MultiPolygon))]
    flat: list[Polygon] = []
    for g in polys:
        flat.extend(g.geoms if isinstance(g, MultiPolygon) else [g])
    if not flat:
        raise ValueError("geometry has no polygonal part")
    return MultiPolygon(flat)


def assign_states(
    district_geoms: list[BaseGeometry], state_geoms: list[BaseGeometry]
) -> list[tuple[int, str]]:
    """For each district return (state_index, method) where method is 'contains' or 'nearest'."""
    tree = STRtree(state_geoms)
    out: list[tuple[int, str]] = []
    for g in district_geoms:
        pt = g.representative_point()
        hits = [i for i in tree.query(pt, predicate="within")]
        if hits:
            out.append((int(hits[0]), "contains"))
        else:
            out.append((int(tree.nearest(pt)), "nearest"))
    return out


def read_units(base: Path, name_field: str, extra_fields: tuple[str, ...] = ()) -> list[AdminUnit]:
    reader = shapefile.Reader(str(base))
    units = []
    for rec, shp in zip(reader.records(), reader.shapes(), strict=True):
        d = rec.as_dict()
        geom = to_valid_multipolygon(shape(shp.__geo_interface__))
        units.append(
            AdminUnit(
                name=str(d[name_field]).strip(),
                geom=geom,
                attrs={k: d[k] for k in extra_fields},
            )
        )
    return units


def download(cache_dir: Path) -> tuple[Path, Path]:
    for base in (STATE_BASE, DISTRICT_BASE):
        for ext in EXTS:
            dest = cache_dir / (base + ext)
            if dest.exists() and dest.stat().st_size > 0:
                continue
            dest.parent.mkdir(parents=True, exist_ok=True)
            url = f"{RAW}/{base}{ext}"
            with urllib.request.urlopen(url, timeout=120) as resp:  # noqa: S310 (fixed https URL)
                dest.write_bytes(resp.read())
    return cache_dir / STATE_BASE, cache_dir / DISTRICT_BASE


def _insert_source(cur: psycopg.Cursor, spec: dict) -> str:
    cur.execute(
        """INSERT INTO source
             (kind, title, author, publisher, url, licence, attribution, retrieved_at)
           VALUES ('other', %(title)s, %(author)s, 'GitHub', %(url)s, %(licence)s,
                   %(attribution)s, now())
           ON CONFLICT (url) DO UPDATE SET title = EXCLUDED.title, licence = EXCLUDED.licence,
             attribution = EXCLUDED.attribution, retrieved_at = now()
           RETURNING id""",
        spec,
    )
    return str(cur.fetchone()[0])


_INSERT_PLACE = """
INSERT INTO place (place_type, parent_id, name_i18n, slug, centroid, boundary, attrs)
VALUES (%(ptype)s, %(parent)s, %(names)s::jsonb, %(slug)s,
        ST_SetSRID(ST_MakePoint(%(x)s, %(y)s), 4326)::geography,
        ST_Multi(ST_GeomFromWKB(%(wkb)s, 4326))::geography,
        %(attrs)s::jsonb)
RETURNING id
"""


def load(conn: psycopg.Connection, state_base: Path, district_base: Path) -> dict:
    states = read_units(state_base, "ST_NM")
    districts = read_units(
        district_base, "DISTRICT", ("ST_NM", "ST_CEN_CD", "DT_CEN_CD", "censuscode")
    )
    assignment = assign_states([d.geom for d in districts], [s.geom for s in states])

    stats = {"states": len(states), "districts": len(districts), "nearest_fallback": 0}
    with conn.transaction(), conn.cursor() as cur:
        src_states = _insert_source(cur, SOURCES["states"])
        src_districts = _insert_source(cur, SOURCES["districts"])

        # idempotent reload: remove only rows this loader created (children first)
        cur.execute(
            "DELETE FROM place WHERE attrs->>'dataset' = %s "
            "AND place_type IN ('district','state','country')",
            (DATASET_TAG,),
        )

        # states first (parent set after the country row exists); country = union of states,
        # derived so there is no hand-typed geometry
        state_ids: list[str] = []
        for s in states:
            pt = s.geom.representative_point()
            cur.execute(
                _INSERT_PLACE,
                dict(
                    ptype="state", parent=None, names=json.dumps({"en": s.name}),
                    slug=slugify(s.name), x=pt.x, y=pt.y, wkb=s.geom.wkb,
                    attrs=json.dumps({"dataset": DATASET_TAG, "source_id": src_states}),
                ),
            )
            state_ids.append(str(cur.fetchone()[0]))

        cur.execute(
            """INSERT INTO place (place_type, name_i18n, slug, centroid, boundary, attrs)
               SELECT 'country', %s::jsonb, 'india', ST_PointOnSurface(u)::geography,
                      ST_Multi(u)::geography, %s::jsonb
               FROM (SELECT ST_UnaryUnion(ST_Collect(boundary::geometry)) AS u
                     FROM place WHERE place_type = 'state' AND attrs->>'dataset' = %s) t
               RETURNING id""",
            (
                json.dumps({"en": "India", "hi": "भारत"}),
                json.dumps({"dataset": DATASET_TAG, "derived_from": "union of state polygons"}),
                DATASET_TAG,
            ),
        )
        country_id = str(cur.fetchone()[0])
        cur.execute(
            "UPDATE place SET parent_id = %s WHERE id = ANY(%s::uuid[])", (country_id, state_ids)
        )

        for d, (si, method) in zip(districts, assignment, strict=True):
            pt = d.geom.representative_point()
            alias = DISTRICT_ALIASES.get((d.attrs["ST_NM"], d.name))
            names = {"en": alias or d.name}
            attrs = {
                "dataset": DATASET_TAG,
                "source_id": src_districts,
                "vintage": "census-2011",
                "census_state_name": d.attrs["ST_NM"],
                "census_district_code": d.attrs["DT_CEN_CD"],
                "state_assignment": method,
            }
            if alias:
                attrs["name_in_source"] = d.name
                attrs["aliases"] = [d.name]
            if method == "nearest":
                stats["nearest_fallback"] += 1
            cur.execute(
                _INSERT_PLACE,
                dict(
                    ptype="district", parent=state_ids[si], names=json.dumps(names),
                    slug=slugify(names["en"]), x=pt.x, y=pt.y, wkb=d.geom.wkb,
                    attrs=json.dumps(attrs),
                ),
            )
    return stats


def main() -> None:
    import os

    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    ap.add_argument("--cache-dir", default="data/cache/datameet", type=Path)
    args = ap.parse_args()
    if not args.database_url:
        raise SystemExit("DATABASE_URL is required")
    state_base, district_base = download(args.cache_dir)
    with psycopg.connect(args.database_url) as conn:
        print(load(conn, state_base, district_base))


if __name__ == "__main__":
    main()
