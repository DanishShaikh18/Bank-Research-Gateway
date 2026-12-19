# Phase 3 retrieval comparison

The comparison uses the Phase 2 questions and the same four fictional policies. Every Phase 3 strategy sees the same rebuilt index of 12 passages and returns at most three candidates. The Phase 2 row is the previously recorded baseline. The new heading-prefixed chunks also differ from Phase 2, so the three Phase 3 strategies provide the controlled ranking comparison.

The index uses a 256-token cap including heading and special tokens. The fixture sections fit well below the cap, so the question set cannot distinguish smaller reasonable caps. A long paragraph with an exception tests the cap and the overlap using the actual encoder.

## Settings chosen on development

The lexical ranker uses BM25 over the whole corpus with exact tokens, retaining hyphenated policy codes. The dense ranker uses cosine similarity from Chroma. Hybrid uses reciprocal rank fusion with a constant of 60 and separate candidate lists. Hybrid confidence uses the best dense similarity because the fused rank score has no direct comparison across queries.

The cutoff sweep prioritized fewer unsupported returns among configurations meeting the Phase 2 development floors. Lock lexical at BM25 ≥ 1.6848 and both dense-based variants at cosine ≥ 0.6447 before scoring held-out. These are corpus-specific cutoffs. Select dense because it retains all development evidence and the hybrid comparison gives no ranking gain over dense at the tested depth of six. Use six candidates and return up to three.

## Results

Each split has 18 answerable questions, six unsupported questions, and eight evidence groups across four multi-section questions. Unsupported returns are shown before and after applying the cutoff.

| Split and strategy | Section Hit@3 | MRR@3 | Multi-section groups | Unsupported returns | Warm retrieval p95 |
|---|---:|---:|---:|---:|---:|
| Dev, Phase 2 baseline | 18/18 | 0.972 | 8/8 | 6/6 | 21.8 ms |
| Dev, lexical | 17/18 | 0.917 | 8/8 | 5/6 → 4/6 | 0.22 ms |
| Dev, dense | 18/18 | 0.972 | 8/8 | 6/6 → 2/6 | 36.2 ms |
| Dev, hybrid | 18/18 | 0.963 | 8/8 | 6/6 → 2/6 | 35.0 ms |
| Held-out, Phase 2 baseline | 18/18 | 0.972 | 8/8 | 6/6 | 39.2 ms |
| Held-out, lexical | 17/18 | 0.861 | 8/8 | 6/6 → 5/6 | 0.15 ms |
| Held-out, dense | 17/18 | 0.917 | 8/8 | 6/6 → 3/6 | 34.5 ms |
| Held-out, hybrid | 17/18 | 0.880 | 8/8 | 6/6 → 3/6 | 31.2 ms |

The cutoff did not change answerable Hit@3 or MRR on these runs. Hybrid candidate depths of four, six, and eight gave the same development quality metrics. The dense default meets the provisional development and held-out floors. It ranks held-out evidence higher on average than the other new strategies. Dense and hybrid tie on unsupported questions because they use the same confidence signal.

- **Held-out rag_036.** The question about sending a customer file to a public AI assistant ranked three *Approved AI usage* passages ahead of the governing PII section. Its 0.692 cosine score passed the cutoff. Phase 2 retrieved the governing section at rank two.
- **Held-out rag_045, rag_046, and rag_048.** The corpus mentions request timeouts, tokenization, and loan decisions, but supplies no requested duration, retention deadline, or loan amount. Dense still returned passages for all three. Similarity measures topical relevance and cannot establish that the requested fact is present.
- **Held-out rag_034.** Lexical retrieval missed the active workstation expiry rule when asked if activity could extend a login past the “eight-hour limit.” Dense retrieved it.

Timing covers 24 sequential warm retrievals per row, including query encoding for dense and hybrid. Runs used the Phase 2 hardware and model. Some runs overlapped other verification, and the sub-millisecond lexical measurement uses a warm in-memory index. Small latency differences between dense and hybrid are inconclusive.

## Reproduction and rebuild verification

```powershell
.\.venv\Scripts\python -m evals.run_rag_eval --split dev --strategy dense --output .local/phase3-dev-dense-6.json
.\.venv\Scripts\python -m evals.run_rag_eval --split heldout --strategy lexical --threshold 1.6848 --output .local/phase3-heldout-lexical.json
.\.venv\Scripts\python -m evals.run_rag_eval --split heldout --strategy dense --threshold 0.6447 --output .local/phase3-heldout-dense.json
.\.venv\Scripts\python -m evals.run_rag_eval --split heldout --strategy hybrid --threshold 0.6447 --output .local/phase3-heldout-hybrid.json
```

The matching index manifest SHA-256 across clean builds was `8f1eec0aef7132162d220f5b368034c17c43bd11bb4ce7d1ffd01f2beadc0201`. The manifest covers IDs, passage text, and metadata. The rebuild test verifies replacement after an edit and deletion, then simulates interruption and reopens the previously active index. The real embedding test verifies that the rule and its exception are retrieved together from a long paragraph.

All 18 offline tests passed. An HTTP smoke test against the newly activated local index with both provider keys empty returned the cited 15-minute workstation rule and declined the password rotation interval question.
