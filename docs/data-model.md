# Khoj — Data Model (ERD)

Executable DDL: [`db/schema.sql`](../db/schema.sql). This page explains the shape.

```mermaid
erDiagram
  place ||--o{ place : "parent_id"
  place ||--o{ poi : "landmark page"
  place ||--o{ item_place : "shown on"
  knowledge_item ||--o{ item_place : ""
  knowledge_item ||--o{ claim : "made of"
  claim ||--o{ claim_source : ""
  source ||--o{ claim_source : ""
  knowledge_item ||--o{ item_entity : ""
  entity ||--o{ item_entity : ""
  entity ||--o{ entity_relation : "subject/object"
  place ||--o{ entity_relation : "subject/object"
  source ||--o{ entity_relation : "evidence"
  place ||--o{ media : ""
  knowledge_item ||--o{ media : ""
  place ||--o{ place_page_cache : "generated pages"
  app_user ||--|| user_preference : ""
  app_user ||--o{ bookmark : ""
  app_user ||--o{ seen_item : ""
  app_user ||--o{ conversation : ""
  conversation ||--o{ message : ""
  place ||--o{ conversation : "context"
  knowledge_item ||--o{ content_report : ""
  claim ||--o{ content_report : ""

  place { uuid id PK
          enum place_type
          uuid parent_id FK
          jsonb name_i18n
          geography centroid
          geography boundary
          text wikidata_qid }
  poi { uuid id PK
        text discovery_category
        geography location
        real significance
        real popularity }
  entity { uuid id PK
           enum entity_type
           jsonb name_i18n
           text wikidata_qid }
  knowledge_item { uuid id PK
                   enum category
                   text lang
                   text summary
                   text body
                   enum evidence
                   enum editorial
                   vector embedding }
  claim { uuid id PK
          text statement
          enum evidence
          int year_start
          real confidence }
  source { uuid id PK
           enum kind
           text url
           text licence }
```

## Key modelling points

- **Hierarchy.** `place.parent_id` encodes India → state → district → city/town/village → locality → landmark. Fallback pages walk this chain.
- **Honest scope.** `item_place.scope` says whether an item is `exact` for a place or inherited context (`district`, `state`, `region`, `nearby`). The API exposes it; the UI labels non-exact content as regional context.
- **Two ranking signals.** `poi.significance` and `poi.popularity` are separate columns; "Things You Probably Didn't Know Existed" ranks by high significance and low popularity.
- **Provenance at claim level.** Items have a summary and body; the facts inside are `claim` rows, each with one or more `claim_source` rows and its own `evidence` class. Body text carries `[claim:<uuid>]` markers that the API expands into citations.
- **Evidence classification** mirrors PRD §6.1 (`documented`, `research_supported`, `local_tradition`, `folklore`, `disputed`, `contemporary_fact`, `interpretation`).
- **Freshness.** `freshness_policy` + `review_due_at` implement per-category review cadence (historical: ~12 months, infrastructure: ~3 months, business: ~1 month, event: time-bound).
- **Knowledge graph.** `entity` + `entity_relation` (subject–predicate–object over places and entities) give paths like Prayagraj → Anand Bhavan → Nehru family → independence movement. Wikidata QIDs anchor identity.
- **Multilingual.** Names are `name_i18n` JSONB; knowledge items carry `lang` and are generated or authored per language, linked by shared claims where possible. Embedding dimension 1024 assumes a multilingual model; revisit when the model is chosen.
- **Privacy.** No table stores a user's coordinates or trails. `seen_item` stores item IDs only.
- **Cache.** `place_page_cache.payload` stores the exact API response keyed by `(place, lang, depth, content_version)`; only `validated` rows are served.
- **Editorial states.** `draft → auto_validated → reviewed → published`, or `retracted`. The MVP serves `auto_validated` and above for ordinary content; categories flagged sensitive (religion, disputed history, communities) require `reviewed`.
