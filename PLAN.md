# Bank Research Gateway implementation plan

Build a single-turn research assistant that finds the governing passage in a fictional bank policy corpus, cites the section, and acknowledges insufficient evidence. Local policy lookup must work without API keys after initial setup. Gemini can summarize retrieved evidence when free quota is available. Public web research is a secondary capability.

This plan follows a static review. Retrieval quality, privacy performance, latency, token usage, and index reproducibility have yet to be measured. Check off each phase when its acceptance criteria have evidence. Record the corpus revision, configuration, results, and decision when an experiment affects the implementation.

## Phase 1 — Reproduce the first local lookup

**Decision and tradeoff.** Keep FastAPI, Chroma, and the current local embedding model as the baseline. Reusing the stack makes quality comparisons easier. Local inference avoids per-query API charges but requires an initial model download and adequate local memory.

- Add a versioned, explicitly fictional Markdown corpus covering the four policy documents named in the existing evaluation fixtures. Give policies identifiers, effective dates, meaningful headings, and similar sections that a retriever could confuse. Keep private documents outside the fixture directory.
- Make package imports side-effect free. Initialize local resources deliberately and initialize Gemini or Tavily only for paths that use them. Remove the Google key requirement from ingestion, retrieval, and offline evaluation.
- Document a tested Python version, dependency versions, spaCy model, embedding model revision, and setup steps. Align the README and environment example with Chroma and the provider settings actually consumed. Build from the fixture sources in a fresh directory rather than relying on the tracked SQLite snapshot.

**Done when**

- [x] A clean checkout on the documented setup can ingest the corpus and return the passage for a known policy question with both API keys absent.
- [x] After the documented model downloads, that local lookup works offline.
- [x] Missing source files, models, or index produce actionable status messages. A running HTTP process and a ready policy index are distinguishable.

Verified on Windows x64 with Python 3.13.17, a fresh project venv, the pinned BGE revision, and the four source policies. Ingestion produced 12 passages in a new index. With both provider keys empty and Python socket connections blocked during the requests, both HTTP lookup routes returned the workstation inactivity section first. The missing-index check returned 503 while liveness remained healthy.

## Phase 2 — Define quality before tuning

**Decision and tradeoff.** Use a small, human-labeled benchmark. About 40–60 questions is a practical first target. Its value comes from coverage and inspectable failures. Report sample counts so small subsets are interpreted appropriately.

- Cover exact identifiers, paraphrases, exceptions, neighboring sections, questions requiring two sources, and questions outside the corpus. Label answerability, required facts, and acceptable supporting sections. Preserve equivalent valid sources.
- Split development and held-out cases before tuning. Group close paraphrases together to limit leakage between splits. Record the corpus revision with the labels.
- Measure section Hit@3 and MRR@3 on answerable questions. For multi-source questions, also measure the fraction of required evidence sections retrieved. Score unanswerable questions separately. The current evaluator accepts any section of the expected document and can pass with zero hits.
- Isolate test indexes in temporary directories. Separate deterministic unit tests from integration tests that load real embeddings. The existing embedding test labeled as a mock actually loads a model.

**Done when**

- [x] A wrong section of the right document earns no section credit. An empty or deliberately irrelevant result set fails the retrieval quality check.
- [x] A baseline report includes raw counts, per-category results, and inspectable misses. Provisional quality floors and latency budget were recorded after development scoring and before the held-out run.
- [x] Offline tests use no provider credentials and leave the application index untouched.

See [the Phase 2 baseline](evals/BASELINE.md) for results and reproduction commands.

## Phase 3 — Make indexing repeatable and choose the retriever

**Decision and tradeoff.** Rebuild the small index from source into a fresh location, validate it, then activate it. Full rebuilds cost embedding time but simplify edits, deletions, and recovery. The current process uses process-dependent hash IDs and adds records, so repeat ingestion can leave duplicates or stale content.

- Assign reproducible chunk IDs and retain document, revision, and heading path. Embed the heading with each continuation chunk. Bound chunks with the embedding model's tokenizer, including heading overhead. Split long paragraphs and preserve the relationship between a rule and its exceptions.
- Compare three approaches with the same corpus, chunking, questions, and final top-k. Test corpus-wide lexical retrieval, dense cosine retrieval, and reciprocal rank fusion of independently retrieved lexical and dense candidates. The existing lexical boost can reorder only passages dense search already found.
- Use development cases to select chunk size, candidate depth, and a rule for insufficient evidence. Examine exact-code misses, similar sections, and multi-section answers. Keep a more complex approach only if its measured gains justify the latency and maintenance cost.

**Done when**

- [x] Two clean builds produce identical chunk text and IDs. Edited and deleted passages disappear after a rebuild. An interrupted build leaves the previous index usable.
- [x] A long-paragraph fixture and a rule-with-exception fixture verify that relevant evidence survives chunking and encoding.
- [x] A comparison table records section quality, retrieval latency, corpus size, and the chosen configuration. The selected configuration was evaluated on the held-out set with representative errors retained.

See [the Phase 3 comparison](evals/PHASE3.md). Dense retrieval is the local default. The similarity cutoff reduced unsupported returns but still passed three of six unsupported held-out questions.

## Phase 4 — Ground answers and control outbound data

**Decision and tradeoff.** Use explicit internal and public research modes. For internal questions, retrieve locally first and allow at most one optional Gemini generation call. This bounds quota consumption and makes failures predictable. Users select public research explicitly. Defer additional providers until a measured need emerges.

- Return typed results containing response mode, answer or excerpts, source IDs, section labels, and any fallback reason. Distinguish insufficient evidence from provider failure. Apply the configured Gemini model when creating the provider.
- Assemble generation context from selected passages within a defined token budget. Treat retrieved text as untrusted evidence. Validate every returned citation ID against the retrieved set. If validation fails, show the source excerpts. Review claim support separately because a valid source ID alone cannot establish it.
- Sanitize structured payloads immediately before each external call. Resolve overlapping spans consistently. Redact identifiers for policy lookup. Retain reversible tokens only if a documented workflow needs restoration, and restore them only at final display. Public search receives only the approved query.
- Test missing keys, quota exhaustion, timeouts, invalid citations, unsupported questions, and source text containing instructions. Capture final requests with fake provider and search clients. Include clean examples to detect unnecessary blocking.

**Done when**

- [x] A supported internal question returns inspectable evidence with no key, on timeout, and on quota failure. An unsupported question clearly reports insufficient evidence. Internal lookup makes zero public search calls.
- [x] Captured outbound payloads contain no raw labeled identifiers in the synthetic test suite. Report the tested count, detection recall by entity type, and false blocks. Any regression exposing a labeled identifier fails the suite.
- [ ] A human review records supported and unsupported material claims, correct abstentions, and unnecessary abstentions on a held-out sample. Document limitations found.

See [Phase 4 verification](evals/PHASE4.md) for the synthetic payload results and held-out replay. A human review of live Gemini selections remains pending.

## Phase 5 — Measure latency, tokens, and failure behavior

**Decision and tradeoff.** Start with structured events and a repeatable benchmark. This gives an interviewer inspectable measurements without requiring a hosted observability service.

- Use one request execution path and reuse initialized resources. Replace the per-request thread pool and nested event-loop setup. Apply bounded provider timeouts and input limits.
- Time sanitization, query embedding, retrieval, context assembly, generation, and total request duration with a monotonic clock. Record actual block decisions, fallback reason, provider call count, and model and corpus revisions. Omit raw prompts, personal values, and provider payloads from logs.
- Distinguish embedding-token limits from generation-token consumption. Budget instructions, question, evidence, and output. Record provider-reported input and output usage where available. Label estimates and missing usage explicitly. The excerpt-only path uses zero generation tokens.
- Measure cold start separately from warm queries. Compare local and generated responses. Record hardware, request mix, concurrency, run count, and failures. Report p50 and p95 only with enough observations to interpret them. With limited Gemini quota, show individual timings and sample size.

**Done when**

- [ ] A saved benchmark report ties latency and token figures to a specific configuration. Local and simulated Gemini measurements are saved, including the Phase 2 budget comparison. Live Gemini latency and usage remain pending a configured key.
- [x] A captured trace accounts for a successful lookup, a blocked outbound request, and a provider fallback. Audit fields reflect each actual outcome.
- [x] An internal request stays within the configured generation budget and call limit. A missing usage field remains distinguishable from measured zero.

See [the Phase 5 benchmark](evals/PHASE5.md) and [saved request traces](evals/phase5-benchmark.json).

## Phase 6 — Deliver a reviewer-ready demo

**Decision and tradeoff.** Keep the existing frontend stack and invest in evidence inspection. A single-turn interface matches the backend and keeps conversation memory outside the initial scope.

- Show the answer or excerpts, the active mode, and openable supporting passages with document and section. Offer example questions for supported, ambiguous, and unsupported cases. Render user and model text safely as text. Give unavailable public search and failed requests distinct, readable states.
- Document setup, the request path, index lifecycle, benchmark results, privacy boundaries, and one failure that changed a design decision. Explain the synthetic corpus, trusted-user scope, free-quota dependency, and measured limits.
- Base résumé claims on the recorded experiment. Include denominators for quality figures and the hardware and workload for latency figures.

**Done when**

- [x] From the README, a reviewer can reproduce a cited lookup and the offline evaluation from a clean checkout.
- [x] In a two-minute walkthrough, a reviewer can ask a supported question, inspect the governing passage, see the assistant abstain on an unsupported question, and observe local evidence during a simulated provider outage.
- [x] Every published performance or quality claim has a corresponding report, fixture set, or reproducible measurement. Remaining limitations are visible alongside the results.

Verified a source-only copy with the prepared Windows venv and cached model. The copy built a new 12-passage index and ran key-free lookup and offline evaluation. Chrome verified all three examples, expandable source passages, inline citation navigation, missing credentials, and simulated Gemini quota fallback. A separate live Gemini smoke request timed out and the app returned three local excerpts. That request yielded no live Gemini answer or token usage.
