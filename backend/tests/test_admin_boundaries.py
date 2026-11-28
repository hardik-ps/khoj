"""Unit tests use tiny synthetic polygons as fixtures only; the integration test uses real data."""

import os
from pathlib import Path

import psycopg
import pytest
from shapely.geometry import Polygon, box

from app.ingestion import admin_boundaries as ab


def test_slugify():
    assert ab.slugify("Dadra and Nagar Haveli") == "dadra-and-nagar-haveli"
    assert ab.slugify("Jammu & Kashmir") == "jammu-kashmir"
    assert ab.slugify("!!!") == "unnamed"


def test_to_valid_multipolygon_repairs_bowtie():
    bowtie = Polygon([(0, 0), (2, 2), (2, 0), (0, 2)])
    assert not bowtie.is_valid
    mp = ab.to_valid_multipolygon(bowtie)
    assert mp.is_valid and not mp.is_empty


def test_assign_states_contains_and_nearest_fallback():
    states = [box(0, 0, 10, 10), box(20, 0, 30, 10)]
    districts = [box(1, 1, 3, 3), box(21, 1, 23, 3), box(12, 4, 13, 5)]  # last lies in a gap
    result = ab.assign_states(districts, states)
    assert result[0] == (0, "contains")
    assert result[1] == (1, "contains")
    assert result[2] == (0, "nearest")


def test_known_renames_present():
    assert ab.DISTRICT_ALIASES[("Uttar Pradesh", "Allahabad")] == "Prayagraj"
    assert ab.DISTRICT_ALIASES[("Uttar Pradesh", "Faizabad")] == "Ayodhya"


DB_URL = os.environ.get("KHOJ_TEST_DATABASE_URL")


@pytest.mark.skipif(not DB_URL, reason="set KHOJ_TEST_DATABASE_URL (PostGIS DB with schema loaded)")
def test_real_boundaries_resolve_reference_cities(tmp_path: Path):
    cache = Path(os.environ.get("KHOJ_TEST_CACHE", "data/cache/datameet"))
    state_base, district_base = ab.download(cache)
    with psycopg.connect(DB_URL) as conn:
        stats = ab.load(conn, state_base, district_base)
        assert stats["states"] == 36 and stats["districts"] == 641

        # idempotent: loading twice does not duplicate
        ab.load(conn, state_base, district_base)
        n = conn.execute(
            "SELECT count(*) FROM place WHERE attrs->>'dataset' = %s", (ab.DATASET_TAG,)
        ).fetchone()[0]
        assert n == 1 + 36 + 641

        # every district has a state parent, every state has the country as parent
        orphans = conn.execute(
            "SELECT count(*) FROM place "
            "WHERE place_type IN ('district','state') AND parent_id IS NULL"
        ).fetchone()[0]
        assert orphans == 0

        cases = {  # (lat, lng): (state, district) - well-known city coordinates
            "Prayagraj": (25.4358, 81.8463, "Uttar Pradesh", "Prayagraj"),
            "Lucknow": (26.8467, 80.9462, "Uttar Pradesh", "Lucknow"),
            "Varanasi": (25.3176, 82.9739, "Uttar Pradesh", "Varanasi"),
            "Pune": (18.5204, 73.8567, "Maharashtra", "Pune"),
            "Chennai": (13.0827, 80.2707, "Tamil Nadu", "Chennai"),
            "Hyderabad": (17.3850, 78.4867, "Telangana", "Hyderabad"),
        }
        for name, (lat, lng, state, district) in cases.items():
            row = conn.execute(
                """SELECT s.name_i18n->>'en', d.name_i18n->>'en'
                   FROM place d JOIN place s ON s.id = d.parent_id
                   WHERE d.place_type = 'district'
                     AND ST_Intersects(
                       d.boundary, ST_SetSRID(ST_MakePoint(%s, %s), 4326)::geography)""",
                (lng, lat),
            ).fetchall()
            assert (state, district) in row, f"{name}: got {row}"
