# PostGIS image plus pgvector (built from source, pinned), for local development and CI.
FROM postgis/postgis:16-3.4

ARG PGVECTOR_VERSION=v0.8.0

RUN set -eux; \
    apt-get update; \
    apt-get install -y --no-install-recommends ca-certificates git build-essential postgresql-server-dev-16; \
    git clone --depth 1 --branch "${PGVECTOR_VERSION}" https://github.com/pgvector/pgvector.git /tmp/pgvector; \
    make -C /tmp/pgvector OPTFLAGS=""; \
    make -C /tmp/pgvector install; \
    rm -rf /tmp/pgvector; \
    apt-get purge -y --auto-remove git build-essential postgresql-server-dev-16; \
    rm -rf /var/lib/apt/lists/*
