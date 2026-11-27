# Khoj — API Specification (v1, MVP)

Base URL: `/v1`. JSON over HTTPS. FastAPI will generate the OpenAPI document from these contracts; this page is the human-readable source until then.

Conventions
- Auth: `Authorization: Bearer <jwt>` from the managed auth provider. Anonymous device sessions are issued by `POST /v1/session` and use the same header. All endpoints except `/health` and `/session` need it.
- Language: `?lang=en` (default from user preference, then `en`).
- Errors: `{ "error": { "code": "string", "message": "string", "retryable": bool } }`.
- Coordinates are never persisted. Server logs round them to ~1 km.
- Every factual object carries `citations` (array of `source_id`s resolvable via `sources`) and, where it matters, `evidence` and `scope`.

## Shared types

```jsonc
// PlaceRef
{ "id": "uuid", "name": "Prayagraj", "type": "city", "lat": 25.43, "lng": 81.84 }

// Source
{ "id": "uuid", "kind": "wikipedia", "title": "...", "url": "https://...", "licence": "CC-BY-SA-4.0",
  "attribution": "...", "retrieved_at": "2026-11-01T00:00:00Z" }

// Block — one unit of content on a page
{ "id": "uuid", "category": "history", "title": "...", "summary": "...",
  "scope": "exact|district|state|region|nearby",
  "evidence": "documented|research_supported|local_tradition|folklore|disputed|contemporary_fact|interpretation",
  "period_label": "Mughal era",
  "citations": ["source-uuid"], "has_more": true }
```

## Location

### `POST /v1/location/resolve`
Resolve a GPS fix to a place chain.

Request
```json
{ "lat": 25.4358, "lng": 81.8463, "accuracy_m": 35 }
```
Response 200
```json
{
  "confidence": "high|medium|low",
  "resolved_level": "locality",
  "approximate": false,
  "needs_manual_selection": false,
  "place": { "id": "...", "name": "Civil Lines", "type": "locality", "lat": 25.44, "lng": 81.83 },
  "hierarchy": [
    { "id": "...", "name": "India", "type": "country" },
    { "id": "...", "name": "Uttar Pradesh", "type": "state" },
    { "id": "...", "name": "Prayagraj", "type": "district" },
    { "id": "...", "name": "Prayagraj", "type": "city" },
    { "id": "...", "name": "Civil Lines", "type": "locality" }
  ]
}
```
Notes: if `accuracy_m` is too coarse for a level, `resolved_level` is the finest level the accuracy supports. If > 5000 m, `needs_manual_selection: true` and `place` may be null. Errors: `422 invalid_coordinates`, `404 outside_coverage` (outside India in the MVP; returns nearest covered region if any).

### `GET /v1/places/search?q=&limit=10&lat=&lng=`
Text search (trigram + full-text over `name_i18n`), optionally biased by location. Returns `{ "results": [PlaceRef + hierarchy_label] }`.

## Place knowledge

### `GET /v1/places/{id}/page?depth=quick|deeper|deep&lang=`
Response 200
```json
{
  "place": { "...PlaceRef" },
  "hierarchy": [ "..." ],
  "coverage": { "level": "rich|partial|regional_only", "note": "Village-specific information is limited; showing district context." },
  "intro": { "text": "...", "citations": ["..."] },
  "why_it_matters": { "text": "...", "citations": ["..."] },
  "quick_facts": [ { "label": "Population", "value": "1.1 million", "citations": ["..."] } ],
  "sections": [
    { "category": "history", "blocks": [ "Block", "..." ] },
    { "category": "geography", "blocks": [ "..." ] }
  ],
  "people": [ { "entity_id": "...", "name": "...", "summary": "...", "citations": ["..."] } ],
  "events": [ { "entity_id": "...", "name": "...", "year": 1930, "citations": ["..."] } ],
  "nearby_preview": [ "DiscoveryItem" ],
  "sources": [ "Source" ],
  "content_version": 7,
  "generated_at": "2026-11-27T00:00:00Z",
  "cache": "hit|generated"
}
```
Rules: sections with no supported blocks are omitted. Blocks with `scope != exact` are returned under sections but flagged so the UI can group them under "Regional context". `depth` controls how much of each block (`summary` only, `summary + body_excerpt`, or full `body`) is returned. A cache miss on a long-tail place triggers generation (may take seconds): the endpoint returns `202 { "status": "generating", "retry_after_ms": 2000 }` for clients that send `Prefer: respond-async`, otherwise it blocks up to 8 s then returns the best available structured content without prose.

### `GET /v1/blocks/{id}?depth=deep`
Full block with `body` (claim markers expanded), `claims[]`, `related_entities[]`, `sources[]`.

### `GET /v1/places/{id}/timeline` (P1)
`{ "events": [ { "year_start", "year_end", "statement", "evidence", "scope", "citations" } ] }` from the `timeline_event` view.

## Discovery

### `GET /v1/discover/nearby?lat=&lng=&radius_m=1000&category=&mode=all|hidden&limit=30`
`radius_m` ∈ {500, 1000, 5000, 10000, 25000}. `mode=hidden` is "Things You Probably Didn't Know Existed".

Response 200
```json
{
  "center": { "lat": 25.43, "lng": 81.84 },
  "radius_m": 5000,
  "items": [
    {
      "poi_id": "uuid", "place_id": "uuid|null",
      "name": "Khusro Bagh", "category": "historical",
      "distance_m": 2310, "lat": 25.44, "lng": 81.86,
      "why_interesting": "One-sentence reason.", "citations": ["..."],
      "significance": 0.82, "popularity": 0.31,
      "has_page": true
    }
  ]
}
```
Default order: distance. `mode=hidden` order: `significance - popularity` blended with distance decay. Categories follow PRD §5.2.

### `GET /v1/discover/surprise?lat=&lng=&category=`
Returns one `Block` (plus its place) chosen by geographic relevance, excluding items in the user's `seen_item`. Marks the item as seen. `404 nothing_new` if everything nearby has been seen, with a suggested wider radius.

## Ask About This Place

### `POST /v1/ask`
Request
```json
{ "place_id": "uuid", "conversation_id": "uuid|null", "question": "Why is Prayagraj historically important?",
  "level": "standard|simple|kid", "lang": "en" }
```
Streaming via `Accept: text/event-stream` (events: `token`, `citation`, `done`) or plain JSON:
```json
{
  "conversation_id": "uuid",
  "answer": "...",
  "citations": [ { "marker": 1, "claim_id": "uuid", "source_id": "uuid" } ],
  "status": "supported|partially_supported|insufficient_sources",
  "evidence_notes": [ "One claim here is local tradition, not documented history." ],
  "suggested_followups": [ "Role in the freedom movement", "Kumbh Mela origins" ],
  "related_places": [ "PlaceRef" ]
}
```
If sources do not cover the question, `status = insufficient_sources` and the answer says so rather than guessing.

### `POST /v1/reports`
`{ "item_id"|"claim_id": "uuid", "reason": "incorrect|offensive|outdated|other", "detail": "..." }` → `201`.

## User data

| Method & path | Purpose |
|---|---|
| `POST /v1/session` | Create anonymous device session → `{ token }` |
| `GET/PUT /v1/me/preferences` | Language, default depth/radius, reading level, interests |
| `GET /v1/me/bookmarks` | List, filter by `target_kind` |
| `PUT /v1/me/bookmarks/{kind}/{id}` | Add bookmark |
| `DELETE /v1/me/bookmarks/{kind}/{id}` | Remove |
| `DELETE /v1/me` | Delete account and all user data (DPDP-aligned) |

## Offline (MVP-lite)

### `GET /v1/places/{id}/pack`
Returns the `page` payload at `deeper` depth plus `nearby` (5 km) and sources, as one cacheable document with an `ETag`. The client stores it in SQLite; Scenario G shows it offline with unavailable features (Ask, live nearby) greyed out. Larger tile/pack downloads are Phase 2.

## Ops

- `GET /health` — liveness; `GET /health/ready` — DB and provider readiness (reports which providers are unconfigured).
- Rate limits: `/ask` 20/min/user and a daily budget; `/location/resolve` and `/discover/*` 60/min/user. Responses include `X-RateLimit-*` headers.
- Provider failures: `503 provider_not_configured` or `503 provider_unavailable` with `retryable` set.

## Journey endpoints (P1, not in MVP)
`POST /v1/journeys`, `POST /v1/journeys/{id}/position`, `GET /v1/journeys/{id}/feed`, `POST /v1/journeys/{id}/pause|resume|stop`. The visibility ladder (`nearby | along_route | potentially_visible | verified_visible`) is part of each feed item; only `verified_visible` may be phrased as "you can see".
