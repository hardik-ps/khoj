# Official Postgres image plus PostGIS and pgvector from the PGDG apt repo
# (already configured in the official image). For local development and CI.
FROM postgres:16-bookworm
RUN apt-get update \
    && apt-get install -y --no-install-recommends postgresql-16-postgis-3 postgresql-16-pgvector \
    && rm -rf /var/lib/apt/lists/*
