# Khoj — Development Milestones and Testing Strategy

## 1. Milestones (MVP = Phase 1)

Each milestone is independently testable and ends with a merged, deployable state.

| # | Milestone | Outcome | Exit test |
|---|---|---|---|
| M0 | Repo & foundations | Monorepo (`backend/`, `mobile/`, `db/`, `docs/`), CI, lint/format, docker-compose (Postgres+PostGIS+pgvector, Redis), `.env.example`, health endpoints | CI green; `docker compose up` gives ready API |
| M1 | Geodata load | osm2pgsql import of India extract; admin hierarchy (country → state → district → town/village) built; POI table populated; Wikidata IDs linked | Point-in-polygon returns correct chain for 30 reference coordinates across metro, town, village, forest, coast |
| M2 | Location intelligence API | `/location/resolve`, `/places/search`, accuracy/confidence logic, manual selection | Contract tests; Scenario E logic; latency p95 < 300 ms |
| M3 | Knowledge store + ingestion v1 | Entities, sources, claims, items; Wikipedia/Wikidata/ASI ingestion for top places; validator v1; page assembler with scope fallback | Scenario B on a real village; every block has ≥1 source; licence fields populated |
| M4 | Place page API + mobile shell | Expo app: navigation, location permission flow, Discover home, Place page (quick/deeper/deep), sources sheet | Scenario A on device; offline cache of viewed pages |
| M5 | Nearby discovery + map | `/discover/nearby`, radius/category filters, hidden-gems ranking, MapLibre screen, bookmarks | Scenario C; ranking unit tests; map a11y checks |
| M6 | AI retrieval & Ask | Hybrid retrieval, `LLMProvider`, evidence pack, validator, `/ask`, streaming, citation UI, report flow | Scenario D; golden-set metrics meet targets |
| M7 | Surprise Me, preferences, search, saved | `/discover/surprise`, seen-history, settings, search screen, Saved tab | Scenario F; no repeats across 50 consecutive requests |
| M8 | Hardening & offline | Offline pack endpoint, retries/backoff, rate limits, privacy controls, account deletion, analytics events, attribution screen, perf pass on throttled 3G | Scenario G; all acceptance scenarios A–G pass on a mid-range Android device |
| M9 | Beta | Closed beta in 2–3 states, feedback loop, content QA, legal review of licences and privacy policy | Metrics dashboard live; open P0 bugs = 0 |

Phase 2 spike to run alongside M8: a one-day prototype of background location on Android and iOS to de-risk Train Journey Mode.

Suggested order of attention: M0–M3 are the critical path because content and geodata quality decide whether the product promise holds.

## 2. Testing strategy

### Layers
| Layer | Tooling | What it covers |
|---|---|---|
| Unit | pytest; Jest | Ranking, scope fallback, accuracy→level mapping, validator rules, claim marker parsing, i18n |
| Geospatial | pytest + PostGIS test container with fixture coordinates | Point-in-polygon, nearest-place fallback, distance and radius queries |
| Contract / API | pytest + schemathesis against the OpenAPI doc | Schema conformance, error shapes, auth, rate limits |
| Integration | Docker compose in CI | Ingestion → DB → page assembler → API |
| AI evaluation | Golden and red-team sets with scripted judge | Citation coverage, unsupported-sentence rate, correct refusals, hedging for folklore |
| Mobile component | Jest + React Native Testing Library | Screens, empty/loading/error states, a11y labels |
| Mobile E2E | Maestro (or Detox) | Scenarios A–G on emulator, with mocked GPS |
| Device | Manual matrix: Android 10–15 (mid/low RAM), recent iOS | Permissions, GPS drift, slow network (throttled 3G), offline |
| Performance | k6 for API; Lighthouse-style timings in app | Location page time-to-first-content target < 2 s on cached pages |
| Security / privacy | Dependency audit, secret scanning, manual review | No keys in client bundle, log redaction of coordinates, deletion endpoint works |
| Data quality | Scripted checks + human sampling | Every claim has a source, licences present, no orphaned scope, hierarchy completeness per state |

### Acceptance scenarios mapped to automated tests
- **A**: E2E with mocked GPS in a covered city → page renders with sections and sources.
- **B**: Integration test on a village fixture with only district-level items → response has `coverage.level = regional_only` and no regional item has `scope = exact`.
- **C**: API test for each radius value; assert distance ordering, category, non-empty `why_interesting`.
- **D**: Ask integration test with fake `LLMProvider` returning scripted outputs through the real validator; plus golden-set run against the real provider outside CI gating.
- **E**: Accuracy 3 km and 8 km fixtures → `resolved_level` coarsens, then `needs_manual_selection`.
- **F**: Repeated Surprise calls never repeat for a user until pool exhausted.
- **G**: E2E with network disabled after caching a place.

### CI gates
Lint, type check (mypy, tsc), unit and contract tests on every PR; integration and E2E on main and nightly; AI evaluation on prompt/model changes.

## 3. Definition of done (per milestone)
Code merged with tests, docs updated, ADR added if a decision was made, no secrets in code, migration reversible, acceptance test for the milestone passing in CI.
