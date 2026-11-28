# Khoj

**Discover the stories around you.** An India-first, mobile-first location intelligence and discovery app that explains why the places around you are interesting: history, geography, culture, people, and what is nearby, with sources for every claim.

Status: planning docs done; **M0 (foundations) in place**. M1a (state/district boundaries) done; next M1b (OSM towns, villages, POIs).

## Documents

| Doc | Contents |
|---|---|
| [docs/architecture.md](docs/architecture.md) | Stack and justification, system design, modules, ADRs, data-source and cost plan, risks |
| [docs/data-model.md](docs/data-model.md) + [db/schema.sql](db/schema.sql) | ERD and PostgreSQL/PostGIS schema |
| [docs/api-spec.md](docs/api-spec.md) | MVP REST API contracts |
| [docs/ux.md](docs/ux.md) | Navigation, user journeys, wireframes |
| [docs/ai-retrieval.md](docs/ai-retrieval.md) | RAG, citation and validation strategy; ingestion quality pipeline |
| [docs/roadmap-testing.md](docs/roadmap-testing.md) | Milestones M0–M9 and testing strategy |
| [docs/open-decisions.md](docs/open-decisions.md) | Decisions needing owner input, with recommended defaults |

The product requirements document ([docs/PRD.md](docs/PRD.md)) is the source of truth for scope.

## Planned layout

```
backend/   FastAPI modular monolith (location_intel, knowledge, discovery, ai_orchestrator, users, ingestion)
mobile/    Expo / React Native app
db/        SQL schema, later Alembic migrations
docs/      Architecture and specs
```

## Principles
- Location intelligence is separate from knowledge intelligence.
- The LLM explains; stored, sourced claims are the truth.
- Honest about uncertainty: evidence classes, regional-context labelling, "not enough sources" answers.
- Privacy by default: no location trails stored, opt-in journey tracking, no secrets in the client.
- No fake data: missing credentials produce an explicit error, not placeholder content.

## Quick start (local, no paid services)

```bash
cp .env.example .env
docker compose up -d db        # PostGIS + pgvector, schema auto-loaded on first start
cd backend && python -m venv .venv && . .venv/bin/activate
pip install -e ".[dev]"
uvicorn app.main:app --reload  # http://localhost:8000/health and /health/ready
pytest -q && ruff check .
```

`/health/ready` reports database status and which providers (LLM, embeddings, tiles) have credentials. Features that need a missing provider return `503 provider_not_configured`.

### Load boundaries (M1a)

```bash
export DATABASE_URL=postgresql://khoj:khoj@localhost:5432/khoj
python -m app.ingestion.admin_boundaries   # 1 country, 36 states, 641 districts; safe to re-run
```

Integration tests need a PostGIS database with the schema loaded:
`KHOJ_TEST_DATABASE_URL=postgresql://khoj:khoj@localhost:5432/khoj pytest -q`

## Data attribution
State and district boundaries: DataMeet India community ([github.com/datameet/maps](https://github.com/datameet/maps)), CC BY 4.0 (states) and CC BY 2.5 India (districts, derived from the Census 2011 atlas). **District boundaries are 2011 vintage**: districts created after 2011 are missing and a few renames are mapped by alias (e.g. Allahabad → Prayagraj). Replacing this with a current district dataset is tracked in `docs/open-decisions.md`.
