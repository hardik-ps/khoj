# Khoj — User Journeys, Navigation and Wireframes

## 1. Navigation

Bottom tabs: **Discover · Explore · Journeys · Saved**. Journeys shows a "coming soon" state in the MVP and becomes functional in Phase 2.

```mermaid
flowchart TD
  Discover --> PlacePage[Place page]
  Discover --> Surprise[Surprise Me card]
  Discover --> Ask[Ask about this place]
  Explore --> PlacePage
  Explore --> POIPage[POI page = place page]
  PlacePage --> Block[Block detail / Deep Dive]
  PlacePage --> Ask
  PlacePage --> Sources[Sources sheet]
  PlacePage --> Report[Report issue]
  Saved --> PlacePage
  Settings[Settings: language, radius, depth, privacy] --- Discover
```

## 2. Journey diagrams

### A. First open in a new city (Scenario A)
```mermaid
sequenceDiagram
  participant U as User
  participant App
  participant API
  U->>App: Opens app, taps "Explore where I am"
  App->>U: Explains why location is needed
  U->>App: Grants permission
  App->>API: POST /location/resolve (lat,lng,accuracy)
  API-->>App: place + hierarchy + confidence
  App->>API: GET /places/{id}/page?depth=quick
  API-->>App: page (cached or generated)
  App->>U: Quick Discovery, sections, nearby preview
  U->>App: Taps section / "Explore deeper"
```

### B. Poor GPS or permission denied (Scenario E)
```mermaid
flowchart LR
  A[Tap Explore where I am] --> B{Permission?}
  B -- denied --> M[Manual search screen]
  B -- granted --> C{Accuracy ok?}
  C -- no --> D[Show coarse area + banner: location is approximate] --> M
  C -- yes --> E[Place page]
  M --> E
```

### C. Village with thin data (Scenario B)
Place page shows a coverage banner ("Village-specific information is limited"), village facts first, then a clearly separated "About Prayagraj district" and "About Uttar Pradesh" regional context, then geography facts from map data.

### D. Ask a question (Scenario D)
User opens Ask from a place page → question auto-bound to that place → streamed answer with citation chips → follow-up chips → tap a chip to open the source card. If sources are missing, the answer says so.

### E. Surprise Me (Scenario F)
Tap button → one card (title, hook, place, evidence badge) → "Explore this" opens block/place page; "Save"; "Another" requests the next unseen discovery.

### F. Offline (Scenario G)
Open Saved/Recent → cached page renders with an "Offline — showing saved version" banner; Ask and live Nearby are disabled with explanatory text.

## 3. Wireframes (text)

### Discover (home)
```
┌──────────────────────────────┐
│ 📍 Civil Lines, Prayagraj  ⌄ │  ← tap to change / search location
│  accuracy: good              │
├──────────────────────────────┤
│ [ Explore where I am       ] │  primary action
│ [ ✨ Surprise me           ] │
├──────────────────────────────┤
│ Discovery of the day         │
│ ┌──────────────────────────┐ │
│ │ Title                    │ │
│ │ one-line hook            │ │
│ │ [History · Documented]   │ │
│ └──────────────────────────┘ │
│ Nearby discoveries   500m 1k▾│
│ ▫ Khusro Bagh · 2.3 km       │
│ ▫ …                          │
│ Topics for you  (chips)      │
│ Journey mode ›  (Phase 2)    │
├──────────────────────────────┤
│ Discover  Explore  Journeys  Saved │
└──────────────────────────────┘
```

### Place page
```
┌──────────────────────────────┐
│ ‹  Prayagraj          ♡  ⋯   │
│ India › Uttar Pradesh › Prayagraj district
│ [ Quick | Deeper | Deep dive ]│  depth control
├──────────────────────────────┤
│ Short introduction           │
│ Why this place matters       │
│ Quick facts (grid)           │
├──────────────────────────────┤
│ History   ▸ Block cards      │
│   [Documented] [Legend] chips│
│ Geography ▸                  │
│ Culture   ▸   (empty sections hidden)
│ ── Regional context ──       │  only if non-exact scope items
│ People & events carousel     │
│ Nearby discoveries (3) →map  │
│ [ 💬 Ask about this place ]  │
│ Sources & references (n) ›   │
│ Report a problem             │
└──────────────────────────────┘
```

### Explore (map)
```
┌──────────────────────────────┐
│ 🔍 Search a place            │
│ [500m][1km][5km][10km][25km] │
│ [All][Historical][Religious][Natural]… scroll
│  ┌────────── MapLibre ─────┐ │
│  │ pins by category        │ │
│  └─────────────────────────┘ │
│ ─ bottom sheet (draggable) ─ │
│ ☐ Things you probably didn't know existed
│ ▫ Name · 1.2 km · why interesting · ♡
└──────────────────────────────┘
```

### Ask
```
┌──────────────────────────────┐
│ ‹ Ask about Prayagraj        │
│ (user bubble)                │
│ (answer text with [1][2])    │
│  note: "Legend, not documented history"
│ Level: Standard ▾            │
│ chips: Freedom movement · Kumbh │
│ [ Type a question…        ➤ ]│
└──────────────────────────────┘
```

### Saved
Tabs: Places · Discoveries · (Audio · Journeys in Phase 2) · Offline packs. Each row shows an offline badge when cached.

## 4. Design principles applied
- Always show the current place and hierarchy at the top of every content screen.
- Evidence badges appear only when they change how a claim is read (legend, disputed, tradition).
- Progressive disclosure: depth toggle plus expandable blocks; no infinite scroll as the main model.
- 48 dp touch targets, WCAG AA contrast, dynamic type, screen-reader labels on map pins and chips.
- Distinct empty, loading (skeleton), offline and error states for every data-bound screen.
- Locale-aware: Devanagari-capable fonts bundled, text expansion tolerated, i18n catalog from day one.
