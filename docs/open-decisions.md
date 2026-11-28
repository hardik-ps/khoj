# Khoj — Open Product and Technical Decisions

These need an owner's answer (PRD §20 step 2). Each has a recommended default so work can proceed.

| # | Question | Recommended default | Why it matters |
|---|---|---|---|
| 1 | Sign-in requirement | Anonymous device session at first; optional sign-in (phone OTP / Google) to sync bookmarks | Lowest friction in India; sign-in needed for sync across devices |
| 2 | MVP content scope | Start with 3 states (e.g. Uttar Pradesh, Maharashtra, Tamil Nadu) fully curated, whole-India geodata and fallback everywhere | Content quality is the product; going wide at once spreads review effort too thin |
| 3 | Platforms | Android first, iOS from the same codebase shortly after | Android share in India |
| 4 | LLM provider and budget | Claude as default via the provider interface; set a monthly ceiling per active user | Dominant variable cost |
| 5 | Map tiles | MapTiler free tier for beta, move to self-hosted PMTiles if usage grows | Cost and offline tiles |
| 6 | Hosting region and data residency | AWS Mumbai (ap-south-1) | Latency and DPDP posture |
| 7 | Review capacity | At least one editor/reviewer for sensitive categories (religion, communities, disputed history) before public launch | PRD demands respectful, accurate treatment |
| 8 | Licence posture | Accept CC BY-SA/ODbL obligations (attribution screen; share-alike applies to derived datasets); legal review before beta | Affects whether we can publish our knowledge base openly |
| 9 | ASI data reuse | Confirm terms for using protected-monument lists; fall back to Wikidata's ASI identifiers | Source of heritage coverage |
| 10 | Monetisation | Out of scope for MVP; keep ads and tracking SDKs out of the build | Privacy positioning |
| 11 | Name and branding | "Khoj" (Hindi for search/discovery) as working name; check trademark and store availability | Store listing |
| 12 | Analytics | Privacy-preserving event analytics (e.g. PostHog self-hosted) without coordinates | Needed for PRD §19 metrics |
| 13 | Embedding model | Multilingual model (BGE-M3 class); benchmark on Hindi retrieval during M6 | Vector dimension in schema (currently 1024) |
| 14 | Backend language | Python/FastAPI as recommended; change only if the team is TypeScript-only | Hiring and maintainability |
| 15 | District boundary vintage | Census 2011 boundaries (DataMeet) for now; replace with a current dataset (post-2011 districts such as new UP districts) before beta, after checking its licence | Districts created since 2011 are not represented, so some locations resolve to an older, larger district |
| 16 | OSM data access for M1b | Run the OSM import on a machine or GitHub Actions runner with open internet; the development sandbox can only reach GitHub | Geofabrik/Overpass are not reachable from the sandbox |
