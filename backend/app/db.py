import psycopg


async def check_database(database_url: str, timeout_s: int = 3) -> tuple[bool, str | None]:
    """Return (ok, detail). Confirms connectivity and that PostGIS and pgvector are installed."""
    try:
        async with await psycopg.AsyncConnection.connect(
            database_url, connect_timeout=timeout_s
        ) as conn:
            cur = await conn.execute(
                "SELECT extname FROM pg_extension WHERE extname IN ('postgis','vector')"
            )
            found = {row[0] for row in await cur.fetchall()}
            missing = {"postgis", "vector"} - found
            if missing:
                return False, f"missing extensions: {', '.join(sorted(missing))}"
            return True, None
    except Exception as exc:  # connectivity problems of any kind
        return False, type(exc).__name__
