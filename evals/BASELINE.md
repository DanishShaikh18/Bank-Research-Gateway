# Phase 2 retrieval baseline

## Benchmark and targets

The benchmark has 48 questions over four fictional policies. Development and held-out each contain 18 answerable and six unanswerable questions. Related paraphrases share a family and stay in one split. The splits share the same small corpus, so the results measure question-level generalization on this corpus.

Section Hit@3 requires a matching filename and heading in the first three passages. MRR@3 rewards the first correct section appearing earlier. Multi-source evidence coverage counts required section groups found, with alternatives within a group treated as interchangeable. Required facts are labels for later answer evaluation. On unanswerable cases, count returned passages as retrieval behavior. The current retriever has no abstention rule.

Based on the development run, the provisional Phase 3 targets are at least 17/18 section hits, MRR@3 of at least 0.90, at least 7/8 multi-source evidence groups, and warm retrieval p95 under 50 ms on this machine. Treat these as initial project targets. The main quality opportunity is fewer unsupported queries receiving passages. Compare that improvement alongside any reduction in answerable coverage. These targets were recorded before the held-out run.

## Results

| Metric | Development | Held-out |
|---|---:|---:|
| Section Hit@3 | 18/18 | 18/18 |
| Section Hit@1 | 17/18 | 17/18 |
| Section MRR@3 | 0.972 | 0.972 |
| Multi-source evidence groups found | 8/8 | 8/8 |
| Multi-source questions with all evidence | 4/4 | 4/4 |
| Unanswerable questions that returned passages | 6/6 | 6/6 |
| Warm retrieval p50 / p95, 24 sequential queries | 19.5 / 21.8 ms | 31.8 / 39.2 ms |

| Category | Development Hit@3 / MRR@3 | Held-out Hit@3 / MRR@3 |
|---|---:|---:|
| Exact policy ID | 4/4 · 1.000 | 4/4 · 1.000 |
| Paraphrase | 4/4 · 0.875 | 4/4 · 1.000 |
| Exception | 2/2 · 1.000 | 2/2 · 1.000 |
| Near match | 4/4 · 1.000 | 4/4 · 0.875 |
| Multiple sections | 4/4 · 1.000 | 4/4 · 1.000 |

- **Development, rag_008.** For who decides a loan after an assistant summarizes evidence, the retriever put *Research assistance* first. The decision owner is in *Prohibited AI Activities*, ranked second. Document-level scoring would miss this error.
- **Held-out, rag_036.** For whether public AI can receive a customer file for summarization, the retriever ranked *Prohibited AI Activities* first. The actual rule is in *Handling Sensitive Information & PII*, ranked second.
- **Held-out, rag_045.** The corpus approves some authentication factors but gives no lost-key contact. The retriever still returned three passages. All twelve unanswerable cases across both splits produced results. That makes evidence sufficiency the clearest shortcoming in this benchmark.

## Reproduction

The run used Windows x64, Python 3.13.17, an AMD Ryzen 5 7535HS, CPU BGE small English v1.5 at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a`, and Chroma 1.5.9. Each split used a new index of 12 passages from the four policies effective 2026-01-01. The normalized corpus SHA-256 prefixes are `f1ca029a27af` (AI usage), `202bb04c1bc0` (authentication), `4217d2640497` (employee security), and `9ab657b1b5ff` (engineering). Per-query reports contain the full hashes and rankings.

Timings cover warm query embedding, Chroma search, and the existing lexical boost. They exclude index construction, model load, HTTP, and generation. The held-out run overlapped with the test suite, so the latency difference cannot be attributed to query mix. These timings are local observations on a small corpus.

These commands describe the Phase 2 runner at the time of the baseline. The current runner uses the Phase 3 index and rankers. See [the Phase 3 comparison](PHASE3.md) for updated commands.

```powershell
.\.venv\Scripts\python -m evals.run_rag_eval --split dev --output .local/baseline-dev.json
.\.venv\Scripts\python -m evals.run_rag_eval --split heldout --output .local/baseline-heldout.json
```

The offline tests passed 16/16 with both API keys empty and the application index file hashes unchanged. A spaCy dependency emitted a Click deprecation warning.
