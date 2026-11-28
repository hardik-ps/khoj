-- Khoj MVP schema (PostgreSQL 16 + PostGIS + pgvector + pg_trgm)
-- Proposal for review. Migrations will be managed with Alembic once the backend exists.

CREATE EXTENSION IF NOT EXISTS postgis;
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ---------- enums ----------
CREATE TYPE place_type AS ENUM (
  'country','state','region','district','city','town','village',
  'locality','landmark','geo_feature'
);

CREATE TYPE knowledge_category AS ENUM (
  'history','geography','culture','society','people','architecture',
  'economy','nature','events','stories','food','infrastructure','fact'
);

CREATE TYPE evidence_class AS ENUM (
  'documented','research_supported','local_tradition','folklore',
  'disputed','contemporary_fact','interpretation'
);

CREATE TYPE editorial_status AS ENUM ('draft','auto_validated','reviewed','published','retracted');

-- how a knowledge item relates to the place it is shown on
CREATE TYPE item_scope AS ENUM ('exact','district','state','region','nearby');

CREATE TYPE entity_type AS ENUM (
  'person','event','building','institution','geo_feature','cultural_practice',
  'period','organisation','other'
);

CREATE TYPE source_kind AS ENUM (
  'wikipedia','wikidata','osm','asi','government','academic','tourism_portal','local','other'
);

-- ---------- places (location intelligence) ----------
CREATE TABLE place (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  place_type    place_type NOT NULL,
  parent_id     UUID REFERENCES place(id) ON DELETE SET NULL,
  name_i18n     JSONB NOT NULL,                 -- {"en":"Prayagraj","hi":"प्रयागराज"}
  slug          TEXT,
  centroid      GEOGRAPHY(Point,4326) NOT NULL,
  boundary      GEOGRAPHY(MultiPolygon,4326),    -- null for most villages/landmarks
  osm_id        BIGINT,
  osm_type      CHAR(1),                         -- n/w/r
  wikidata_qid  TEXT,
  lgd_code      TEXT,                            -- Local Government Directory code if available
  population    INTEGER,
  confidence    REAL NOT NULL DEFAULT 1.0,       -- data confidence, 0..1
  attrs         JSONB NOT NULL DEFAULT '{}',     -- provenance: dataset, vintage, source_id, aliases
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (osm_type, osm_id)
);
CREATE INDEX place_centroid_gix  ON place USING GIST (centroid);
CREATE INDEX place_boundary_gix  ON place USING GIST (boundary);
CREATE INDEX place_parent_ix     ON place (parent_id);
CREATE INDEX place_wikidata_ix   ON place (wikidata_qid);
CREATE INDEX place_name_trgm_ix  ON place USING GIN ((name_i18n::text) gin_trgm_ops);

-- points of interest (discovery), kept separate from administrative places
CREATE TABLE poi (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  place_id      UUID REFERENCES place(id) ON DELETE CASCADE,   -- landmark place row, if it has a knowledge page
  name_i18n     JSONB NOT NULL,
  discovery_category TEXT NOT NULL,   -- historical, religious_cultural, natural, museum_library, education,
                                      -- government_historic, market, food_heritage, architectural,
                                      -- lesser_known, geo_feature, other
  location      GEOGRAPHY(Point,4326) NOT NULL,
  osm_id        BIGINT,
  osm_type      CHAR(1),
  wikidata_qid  TEXT,
  tags          JSONB NOT NULL DEFAULT '{}',
  significance  REAL NOT NULL DEFAULT 0,   -- historical/cultural significance 0..1
  popularity    REAL NOT NULL DEFAULT 0,   -- separate signal 0..1 (PRD §5.2)
  blurb_item_id UUID,                      -- knowledge_item giving "why interesting" (FK added below)
  UNIQUE (osm_type, osm_id)
);
CREATE INDEX poi_location_gix ON poi USING GIST (location);
CREATE INDEX poi_category_ix  ON poi (discovery_category);

-- ---------- entities and relationships (knowledge graph) ----------
CREATE TABLE entity (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  entity_type   entity_type NOT NULL,
  name_i18n     JSONB NOT NULL,
  description_i18n JSONB,
  wikidata_qid  TEXT UNIQUE,
  place_id      UUID REFERENCES place(id) ON DELETE SET NULL,  -- when the entity is also a place
  start_year    INTEGER,
  end_year      INTEGER
);

CREATE TABLE entity_relation (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  subject_kind TEXT NOT NULL CHECK (subject_kind IN ('place','entity')),
  subject_id  UUID NOT NULL,
  predicate   TEXT NOT NULL,         -- born_in, located_in, associated_with, part_of, built_by, ...
  object_kind TEXT NOT NULL CHECK (object_kind IN ('place','entity')),
  object_id   UUID NOT NULL,
  source_id   UUID,                  -- FK added below
  UNIQUE (subject_kind, subject_id, predicate, object_kind, object_id)
);
CREATE INDEX entity_relation_subj_ix ON entity_relation (subject_kind, subject_id);
CREATE INDEX entity_relation_obj_ix  ON entity_relation (object_kind, object_id);

-- ---------- sources ----------
CREATE TABLE source (
  id           UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  kind         source_kind NOT NULL,
  title        TEXT NOT NULL,
  author       TEXT,
  publisher    TEXT,
  url          TEXT,
  licence      TEXT,                 -- e.g. CC-BY-SA-4.0, ODbL-1.0, CC0, gov-public
  attribution  TEXT,
  retrieved_at TIMESTAMPTZ,
  published_at DATE,
  content_hash TEXT,
  UNIQUE (url)
);

ALTER TABLE entity_relation
  ADD CONSTRAINT entity_relation_source_fk FOREIGN KEY (source_id) REFERENCES source(id);

-- ---------- knowledge ----------
CREATE TABLE knowledge_item (
  id            UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  category      knowledge_category NOT NULL,
  subcategory   TEXT,
  lang          TEXT NOT NULL DEFAULT 'en',
  title         TEXT NOT NULL,
  summary       TEXT NOT NULL,                 -- Quick Discovery level
  body          TEXT,                          -- Explore Deeper / Deep Dive markdown with [claim:ID] markers
  period_label  TEXT,                          -- "Mughal era", "1857"
  period_start  INTEGER,
  period_end    INTEGER,
  evidence      evidence_class NOT NULL,
  editorial     editorial_status NOT NULL DEFAULT 'draft',
  generated_by  TEXT,                          -- model id or 'human'
  version       INTEGER NOT NULL DEFAULT 1,
  verified_at   TIMESTAMPTZ,
  freshness_policy TEXT NOT NULL DEFAULT 'historical', -- historical|infrastructure|business|event
  review_due_at TIMESTAMPTZ,
  embedding     VECTOR(1024),
  tsv           TSVECTOR GENERATED ALWAYS AS
                (to_tsvector('simple', coalesce(title,'') || ' ' || coalesce(summary,''))) STORED,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX knowledge_item_cat_ix ON knowledge_item (category, editorial);
CREATE INDEX knowledge_item_tsv_ix ON knowledge_item USING GIN (tsv);
CREATE INDEX knowledge_item_emb_ix ON knowledge_item USING hnsw (embedding vector_cosine_ops);

ALTER TABLE poi
  ADD CONSTRAINT poi_blurb_fk FOREIGN KEY (blurb_item_id) REFERENCES knowledge_item(id) ON DELETE SET NULL;

-- which places an item is shown on, and how directly it applies there
CREATE TABLE item_place (
  item_id   UUID NOT NULL REFERENCES knowledge_item(id) ON DELETE CASCADE,
  place_id  UUID NOT NULL REFERENCES place(id) ON DELETE CASCADE,
  scope     item_scope NOT NULL,
  PRIMARY KEY (item_id, place_id)
);
CREATE INDEX item_place_place_ix ON item_place (place_id, scope);

CREATE TABLE item_entity (
  item_id   UUID NOT NULL REFERENCES knowledge_item(id) ON DELETE CASCADE,
  entity_id UUID NOT NULL REFERENCES entity(id) ON DELETE CASCADE,
  PRIMARY KEY (item_id, entity_id)
);

-- atomic, individually sourced statements
CREATE TABLE claim (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  item_id     UUID NOT NULL REFERENCES knowledge_item(id) ON DELETE CASCADE,
  statement   TEXT NOT NULL,
  evidence    evidence_class NOT NULL,
  year_start  INTEGER,
  year_end    INTEGER,
  date_precision TEXT,                -- exact|year|decade|century|approx
  confidence  REAL NOT NULL DEFAULT 0.8,
  quote_hash  TEXT                    -- hash of the supporting passage, for audit (no long quotes stored)
);
CREATE INDEX claim_item_ix ON claim (item_id);

CREATE TABLE claim_source (
  claim_id  UUID NOT NULL REFERENCES claim(id) ON DELETE CASCADE,
  source_id UUID NOT NULL REFERENCES source(id),
  locator   TEXT,                      -- page, section, or anchor
  PRIMARY KEY (claim_id, source_id)
);

-- timeline entries are claims with a date; this view serves them
CREATE VIEW timeline_event AS
SELECT c.id AS claim_id, ip.place_id, ip.scope, c.year_start, c.year_end,
       c.statement, c.evidence, ki.title AS item_title
FROM claim c
JOIN knowledge_item ki ON ki.id = c.item_id AND ki.editorial IN ('auto_validated','reviewed','published')
JOIN item_place ip ON ip.item_id = c.item_id
WHERE c.year_start IS NOT NULL;

-- ---------- media ----------
CREATE TABLE media (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  kind       TEXT NOT NULL CHECK (kind IN ('image','audio')),
  url        TEXT NOT NULL,
  source_id  UUID REFERENCES source(id),
  licence    TEXT NOT NULL,
  author     TEXT,
  caption_i18n JSONB,
  place_id   UUID REFERENCES place(id) ON DELETE SET NULL,
  item_id    UUID REFERENCES knowledge_item(id) ON DELETE SET NULL,
  taken_year INTEGER,
  is_reconstruction BOOLEAN NOT NULL DEFAULT FALSE
);

-- ---------- cached generated pages ----------
CREATE TABLE place_page_cache (
  place_id        UUID NOT NULL REFERENCES place(id) ON DELETE CASCADE,
  lang            TEXT NOT NULL,
  depth           TEXT NOT NULL CHECK (depth IN ('quick','deeper','deep')),
  content_version INTEGER NOT NULL,
  payload         JSONB NOT NULL,        -- the exact PlacePage API response
  generated_by    TEXT,
  validated       BOOLEAN NOT NULL DEFAULT FALSE,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (place_id, lang, depth, content_version)
);

-- ---------- users ----------
CREATE TABLE app_user (
  id          UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  auth_subject TEXT UNIQUE,              -- from managed auth; null for anonymous device users
  device_id   TEXT UNIQUE,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  deleted_at  TIMESTAMPTZ
);

CREATE TABLE user_preference (
  user_id   UUID PRIMARY KEY REFERENCES app_user(id) ON DELETE CASCADE,
  lang      TEXT NOT NULL DEFAULT 'en',
  default_depth TEXT NOT NULL DEFAULT 'quick',
  default_radius_m INTEGER NOT NULL DEFAULT 1000,
  reading_level TEXT NOT NULL DEFAULT 'standard',   -- standard|simple|kid
  discovery_frequency TEXT NOT NULL DEFAULT 'normal',
  interests TEXT[] NOT NULL DEFAULT '{}'
);

CREATE TABLE bookmark (
  id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id   UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  target_kind TEXT NOT NULL CHECK (target_kind IN ('place','poi','item')),
  target_id UUID NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (user_id, target_kind, target_id)
);

-- what a user has already been shown, to avoid repeats (no coordinates stored)
CREATE TABLE seen_item (
  user_id  UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  item_id  UUID NOT NULL REFERENCES knowledge_item(id) ON DELETE CASCADE,
  seen_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  PRIMARY KEY (user_id, item_id)
);

CREATE TABLE conversation (
  id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id   UUID NOT NULL REFERENCES app_user(id) ON DELETE CASCADE,
  place_id  UUID REFERENCES place(id),
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE message (
  id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  conversation_id UUID NOT NULL REFERENCES conversation(id) ON DELETE CASCADE,
  role      TEXT NOT NULL CHECK (role IN ('user','assistant')),
  content   TEXT NOT NULL,
  citations JSONB,                       -- [{claim_id, source_id}]
  unsupported_flag BOOLEAN NOT NULL DEFAULT FALSE,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE content_report (
  id        UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  user_id   UUID REFERENCES app_user(id) ON DELETE SET NULL,
  item_id   UUID REFERENCES knowledge_item(id) ON DELETE CASCADE,
  claim_id  UUID REFERENCES claim(id) ON DELETE CASCADE,
  reason    TEXT NOT NULL,
  detail    TEXT,
  status    TEXT NOT NULL DEFAULT 'open',
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------- ingestion bookkeeping ----------
CREATE TABLE ingestion_run (
  id         UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  pipeline   TEXT NOT NULL,
  scope      TEXT,
  started_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at TIMESTAMPTZ,
  stats      JSONB
);
