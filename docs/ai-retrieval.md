# Khoj — AI Retrieval and Source Attribution Strategy

Goal: the LLM explains and organises; it never supplies facts, dates, quotes or sources of its own.

## 1. Pipeline (read path)

```mermaid
flowchart TD
  A[Request: place_id + question or page depth] --> B[Cache lookup]
  B -- hit and validated --> Z[Serve]
  B -- miss --> C[Resolve place chain]
  C --> D[Retrieve candidates]
  D --> E[Build evidence pack]
  E --> F[LLM: write only from pack]
  F --> G[Validator]
  G -- pass --> H[Store + serve with citations]
  G -- fail --> I[Repair once, else degrade to structured claims]
```

### Retrieval (step D)
1. **Scope walk.** Collect `item_place` rows for the place, then parent districts/states, tagged by `scope`.
2. **Hybrid search** inside that candidate set: full-text (`tsv`) + vector similarity (`embedding`) on the question, reciprocal-rank fused. Page generation skips the question and pulls by category.
3. **Graph expansion.** One hop through `entity_relation` from top entities (e.g. Anand Bhavan → Nehru family) to pull related claims.
4. **Filter.** Only `editorial >= auto_validated` (sensitive categories: `reviewed`).
5. Cap the pack (target a few thousand tokens), prefer `exact` scope over regional, and keep evidence classes visible.

### Evidence pack (step E)
A numbered list of claims. Each entry: `[n] statement | evidence class | scope | period | source ids`. Source metadata (title, kind) is passed too so the model can phrase attributions naturally ("According to ASI records…").

## 2. Prompt contract (summary)

- Use only claims in the pack. If the pack does not answer the question, say so and suggest what is covered.
- Every factual sentence ends with citation markers `[n]`.
- Preserve evidence class in wording: legends are "according to legend", disputed accounts say "historians disagree", local tradition is attributed to local tradition.
- State scope: regional claims must be introduced as regional ("In the wider Prayagraj district…"), never as facts about the village.
- No dates, names or figures beyond those in the pack. No quotations unless the pack contains a stored quote.
- Reading level is a style parameter (`standard`, `simple`, `kid`); content constraints stay identical.
- Respectful, neutral tone on religion and communities; no assumption of the reader's beliefs.

## 3. Validator (step G)

Deterministic checks first, model checks second:

1. **Marker check.** Every sentence with a factual cue (number, year, proper noun, superlative) has at least one `[n]`; every `[n]` exists in the pack.
2. **Number/entity check.** Years, quantities and named entities in the output must appear in the cited claims (string/lemma match with numeral normalisation, including Devanagari digits).
3. **Evidence-class check.** If a cited claim is `folklore`, `local_tradition` or `disputed`, the sentence must carry hedging language (rule-based list per language) or the validator fails it.
4. **Scope check.** Sentences citing `district`/`state` claims must not use the village name as subject without a regional qualifier.
5. **Entailment check (LLM-as-judge, cheap model).** For each sentence → cited claims: supported / not supported. Unsupported sentences are removed or the answer is regenerated once with feedback.
6. **Outcome.** If still failing, serve the structured claims list (summaries and sources) with no prose, and set `status = partially_supported` or `insufficient_sources`.

Citations resolve markers → `claim_id` → `source_id`. The client shows numbered chips that open the source card (title, publisher, licence, link).

## 4. Write path (ingestion → approved knowledge)

1. **Identify** target place/topic (queue by importance: Wikidata sitelinks, ASI listing, population, traffic).
2. **Retrieve** source material (Wikipedia, Wikidata, OSM tags, ASI lists, gov pages). Store source metadata and content hash, not bulk copies of third-party text.
3. **Extract claims.** LLM extracts atomic claims from each source passage with year, entity links and a proposed evidence class. Each claim keeps its source and locator.
4. **Validate extraction.** Passage-entailment check on each claim; reject claims not supported by the passage; cross-check dates and coordinates against Wikidata where available; flag conflicts between sources as `disputed`.
5. **Classify evidence** (rules + model; humans confirm for folklore/disputed/religion/community categories).
6. **Compose items.** Group claims into `knowledge_item` summary/body with `[claim:id]` markers.
7. **Gate.** `auto_validated` for ordinary content; sensitive categories and top-traffic places go to a review queue (`reviewed`).
8. **Publish/cache.** Embed items, build page cache.
9. **Monitor.** `review_due_at` per freshness policy; user reports reopen items; source hash changes flag stale claims.

LLM answers produced at request time are cached only as conversation history, never promoted to `knowledge_item` automatically.

## 5. Uncertainty and "I don't know"

- `status` field in `/ask` responses is mandatory and drives UI copy.
- Empty retrieval → say what is known at a broader level and offer nearby covered places.
- Never fabricate a source URL: citations are only IDs from the `source` table.

## 6. Provider abstraction

```python
class LLMProvider(Protocol):
    async def generate(self, system: str, messages: list[Message], *, max_tokens: int,
                       temperature: float, stream: bool = False) -> LLMResult: ...

class EmbeddingProvider(Protocol):
    dim: int
    async def embed(self, texts: list[str]) -> list[list[float]]: ...
```
Adapters live in `backend/app/providers/`. Selection by env (`LLM_PROVIDER=anthropic`), with separate model settings for synthesis, extraction and judging.

## 7. Evaluation

- **Golden set:** ~200 questions across 20 places (cities, towns, villages, monuments) with expected supporting claims.
- **Metrics:** citation coverage, unsupported-sentence rate (target < 2%), refusal correctness on questions the data cannot answer, hedging correctness for folklore, latency, cost per page/answer.
- **Red-team set:** leading questions with false premises, requests for fabricated quotes, contested-history prompts.
- Run in CI on prompt or model changes; block merge on regressions.
