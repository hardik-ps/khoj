# Khoj — Architecture, Stack and Integration Plan

Status: proposal for review (deliverables 1, 2, 9 of PRD §21). Nothing here is implemented yet.

## 1. Guiding constraints from the PRD

- Working MVP with real location, real geodata and real retrieval; no fake data. Where credentials are missing, define a clean integration boundary and fail visibly.
- Location intelligence is separate from knowledge intelligence.
- LLM is an interpreter, never the source of truth. Every claim traces to a stored source.
- Modular monolith, no microservices in the MVP.
- Mobile-first, India network conditions, offline cache, Unicode/multilingual from day one.
- API secrets never ship in the client.

## 2. Recommended stack

| Layer | Choice | Why | Main alternative |
|---|---|---|---|
| Mobile | React Native + Expo (TypeScript) | One codebase for Android (dominant in India) and iOS; fast iteration; MapLibre and SQLite available; OTA updates | Flutter (good, but smaller shared-code win with a TS backend/SDK) |
| Backend | Python 3.12 + FastAPI | Best ecosystem for data pipelines, NLP/RAG, geospatial; async; auto OpenAPI | TypeScript/NestJS |
| DB | PostgreSQL 16 + PostGIS + pgvector + pg_trgm | One store for relational, geo, vector and fuzzy search; fewer moving parts for MVP | Separate vector DB (unneeded at MVP scale) |
| Cache / queue | Redis (cache, rate limits) + a Postgres-backed job queue (arq or Procrastinate) | Avoid extra infra early | Celery/RabbitMQ |
| Maps (client) | MapLibre GL Native with OSM vector tiles (provider: MapTiler or self-hosted Protomaps PMTiles) | No per-load Google pricing; offline tile packs possible; no lock-in | Mapbox, Google Maps |
| Geocoding | Self-hosted Nominatim (India extract) for reverse geocoding; Photon or Nominatim for search; admin boundaries from our own PostGIS tables | Avoids per-call cost; boundaries stay under our control | Google Geocoding (paid), Ola Maps |
| LLM | `LLMProvider` interface; default Anthropic Claude; second adapter later | PRD requires replaceable providers | — |
| Embeddings | `EmbeddingProvider` interface; multilingual model (e.g. BGE-M3 or a hosted embedding API) | Hindi/Indic retrieval needs multilingual embeddings | — |
| TTS (Phase 2) | `TTSProvider` interface; candidates: Google Cloud TTS (Indic voices), Azure | Hindi voice quality | — |
| Object storage | S3-compatible (Cloudflare R2 or AWS S3) | Media, audio, offline packs | — |
| Auth | Supabase Auth or Firebase Auth (managed), JWT verified in FastAPI; anonymous sessions allowed | Users should be able to use the app without signing up | Self-built (no) |
| Hosting | Single region in India (e.g. AWS ap-south-1 / Mumbai) on containers (Fly.io, Render or ECS) | Latency and data-residency posture | — |
| CI | GitHub Actions | Repo is on GitHub | — |

Nothing above is locked; each is behind an interface or a config boundary (see ADRs).

## 3. System overview

```mermaid
flowchart LR
  subgraph Client[Expo app]
    UI[Screens] --> Loc[Location service]
    UI --> Store[(SQLite offline cache)]
    UI --> Map[MapLibre]
  end
  Client -- HTTPS JSON --> API
  subgraph API[FastAPI modular monolith]
    LI[location_intel]
    KN[knowledge]
    DS[discovery]
    AI[ai_orchestrator]
    US[users]
    ING[ingestion workers]
  end
  LI --> PG[(Postgres + PostGIS + pgvector)]
  KN --> PG
  DS --> PG
  AI --> KN
  AI --> LLM[[LLM provider]]
  ING --> PG
  ING --> EXT[[OSM / Wikidata / Wikipedia / ASI]]
  LI --> NOM[[Nominatim]]
  API --> R2[(Object storage)]
  API --> RD[(Redis)]
```

### Modules (single deployable, enforced boundaries)

| Module | Owns | Must not |
|---|---|---|
| `location_intel` | GPS validation and confidence, reverse geocode, admin hierarchy resolution, nearby POI search, distance, (P1) route/journey context | Know about articles or LLMs |
| `knowledge` | Entities, knowledge items, sources, relationships, evidence classes, freshness, retrieval by place | Do geocoding |
| `discovery` | Ranking (distance, significance, obscurity), categories, Surprise Me, "Things You Probably Didn't Know Existed" | Generate text |
| `ai_orchestrator` | Build context from `knowledge`, call `LLMProvider`, claim verification, citations, conversation state | Hold facts of its own |
| `users` | Auth binding, preferences, bookmarks, seen-history | Store location trails |
| `ingestion` | Pull → extract → attach source → classify → validate → publish pipeline (PRD §11) | Run inside request path |

Rule: modules talk through Python service interfaces, never by importing each other's tables. Location → Knowledge linkage is by `place_id` only.

## 4. Core design decisions (ADRs)

**ADR-1 Modular monolith.** One FastAPI app, one Postgres. Split later along module lines if load demands.

**ADR-2 Place is the anchor entity.** Every place (village → landmark) is a row in `place` with a PostGIS geometry and a `parent_id` hierarchy. Hierarchy follows PRD §4.1 via `place_type` enum. Knowledge attaches to place IDs, so fallback (§4.2) is a walk up the `parent_id` chain.

**ADR-3 Scope tagging for fallback honesty.** Each knowledge item is linked to a place through `item_place.scope` (`exact`, `district`, `state`, `region`, `nearby`). The API returns that scope, and the UI must label broader-scope items as regional context. This implements PRD Scenario B (no false attribution to a village).

**ADR-4 Structured facts first, prose second.** Primary data is `entity` + `entity_relation` + `knowledge_item` + `claim`. Generated prose is a cached view over claims, stored with the claim IDs it was built from. Free LLM text is never persisted as approved knowledge without passing validation (PRD §11).

**ADR-5 Claim-level provenance.** A `claim` is an atomic statement with a source, evidence class, optional date range and confidence. Prose paragraphs cite claim IDs. The validator rejects paragraphs with uncited factual sentences. See `ai-retrieval.md`.

**ADR-6 Provider abstraction.** `LLMProvider`, `EmbeddingProvider`, `GeocoderProvider`, `TTSProvider`, `TileProvider` are interfaces; choice is config.

**ADR-7 Location privacy by construction.** Coordinates are used per request and not stored by default. Server logs truncate coordinates to ~1 km grid. Journey tracking (P1) is opt-in and server-side trail storage is off by default; processing happens on-device where possible.

**ADR-8 Offline = cached place packs.** Client keeps SQLite with cached `PlacePage` JSON, bookmarks, and optional tile region. Schema of cached JSON equals API response, versioned.

**ADR-9 Multilingual from the start.** Text fields live in `*_translation` tables or a `lang` column on `knowledge_item`; UI strings via i18n catalog; Unicode normalisation (NFC) on ingest; names stored with `name_i18n JSONB`.

**ADR-10 Honest empty states.** If a section has no supported claims it is omitted (PRD §5.1); if the whole page is thin, UI shows what exists plus labelled regional context.

## 5. Location resolution flow

1. Client sends `lat, lng, accuracy_m`.
2. If `accuracy_m` > 100 m, server still resolves to the most specific place whose type is coarser than the accuracy (e.g. 2 km accuracy → locality or town, not a building) and returns `confidence` plus `resolved_level`. If > 5 km, return `needs_manual_selection: true`.
3. PostGIS point-in-polygon on admin boundaries gives state → district → town/village chain. Where polygons are missing (many villages), fall back to nearest populated place within a threshold, flagged `approximate`.
4. Nominatim is used for names and gap-filling, not as sole authority.

## 6. Data sources and integration plan

| Source | Use | Access | Licence / terms to honour | Cost |
|---|---|---|---|---|
| OpenStreetMap (Geofabrik India extract) | POIs, admin boundaries, places, railways | Bulk import via osm2pgsql | ODbL: attribution, share-alike on derived DB | Free |
| Wikidata | Entity IDs, relationships, coordinates, ASI ids, dates | SPARQL + dumps | CC0 | Free |
| Wikipedia (en, hi) | Narrative text for summarisation, with citation | MediaWiki API / dumps | CC BY-SA: attribute and share-alike on reuse of text | Free |
| Archaeological Survey of India | Protected monument lists | Public lists; scraping/reuse needs legal review | Verify terms before ingest | Free |
| State tourism / district portals | Local facts | Manual or assisted curation | Per-site terms; links and facts, not bulk copying | Free |
| Wikimedia Commons | Photos | API | Per-file licence; store licence and author | Free |
| Nominatim (self-hosted) | Reverse geocode, search | Docker, India extract | ODbL | ~1 small VM |
| Map tiles | Basemap | MapTiler or self-hosted PMTiles | MapTiler plan terms / ODbL attribution | Free tier → paid |
| LLM API | Summaries, Q&A | Provider API key (server only) | Provider terms | Dominant variable cost |
| Embeddings | Retrieval | API or self-hosted model | — | Low |
| Managed auth | Login | Supabase/Firebase | — | Free tier |

Credentials required (documented in `.env.example` when code lands): LLM API key, embedding API key (if hosted), tile provider key, auth provider keys, S3 credentials. Missing credentials produce an explicit `503 provider_not_configured` and a clear client message, never stand-in content.

### Cost levers
- Cache generated pages per `(place_id, lang, depth, content_version)`.
- Pre-generate pages for the top ~N places per state; generate long-tail pages on first request, then cache after validation.
- Retrieval narrows context to a few thousand tokens per call.
- Cheap model for classification/ranking, stronger model for page synthesis and Q&A.
- Per-user and per-IP rate limits on `/ask`.

## 7. Content strategy implication (important)

India has millions of villages; OSM/Wikidata/Wikipedia coverage is highly uneven. The product promise ("something meaningful anywhere") depends on the fallback chain (village → district → state) being genuinely good. So the MVP data investment should be: (a) complete state and district context pages with strong sourcing, (b) all Wikidata/Wikipedia-covered towns and ASI monuments, (c) OSM-derived geography facts (rivers, hills, railways, water bodies) for every location. Village-specific depth will be thin by design and labelled as such.

## 8. Risks

| Risk | Impact | Mitigation |
|---|---|---|
| Sparse data outside cities | Empty-feeling app | Scoped fallback (ADR-3), geography facts from OSM for any coordinate, honest labelling |
| LLM hallucination of history/folklore | Trust loss | Claim-level provenance, validator, evidence classes, "unavailable" answers, report-error flow |
| Licence compliance (ODbL, CC BY-SA) | Legal | Attribution screen, per-source licence field, legal review before launch |
| Contested/sensitive history and religion | Reputational | `disputed` evidence class, neutral tone guidelines, editorial review queue for sensitive categories |
| GPS accuracy in dense areas / on trains | Wrong place shown | Confidence handling, manual override, visibility ladder for Journey Mode |
| Background tracking limits (Android/iOS battery, permissions) | Journey Mode reliability (P1) | Defer; prototype early in M5 spike |
| LLM cost growth | Margin | Caching, pre-generation, rate limits, model tiering |
| Unreliable networks | Poor UX | Progressive loading, SQLite cache, retries with backoff |
| DPDP Act (India) compliance | Legal | Minimal retention, consent UX, deletion endpoint, privacy policy reviewed by counsel |
| Ingestion quality (Wikipedia text → claims) | Wrong claims | Human review for top-traffic places, automated checks, correction loop |
