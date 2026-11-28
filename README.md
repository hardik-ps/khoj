# Khoj

**Discover the stories around you.** An India-first, mobile-first location intelligence and discovery app that explains why the places around you are interesting: history, geography, culture, people, and what is nearby, with sources for every claim.

Status: planning docs done; **M0 (foundations) in place**. Next: M1 geodata load.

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
