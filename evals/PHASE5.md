# Phase 5 latency, token usage, and fallback benchmark

Measured on Windows 11, Python 3.13.17, and an AMD Ryzen 5 7535HS. The local run used CPU BGE small English v1.5 at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` and the 12-passage Phase 3 index. The [saved traces](phase5-benchmark.json) include index generation, corpus manifest fingerprint, dependency versions, and per-request measurements. Requests ran sequentially through the FastAPI test client. HTTP timings include request dispatch and serialization inside the process.

| Path | Requests | HTTP p50 | HTTP p95 | Largest measured stage |
|---|---:|---:|---:|---|
| Cold first local lookup | 1 | — | — | Index opening and local model initialization, 14.23 s of 14.29 s |
| Warm local lookup | 60 | 40.2 ms | 44.4 ms | Query embedding, 30.1 ms p50 |
| Warm Gemini path with mock transport | 30 | 128.5 ms | 140.5 ms | Sanitization, 88.9 ms p50 |
| Live Gemini | 0 | — | — | No Gemini API key was configured |

The warm local mix repeats five held-out questions twelve times each, covering exact policy lookup, an exception, multi-section evidence, and two questions without answers in the corpus. There were 48 excerpt returns and 12 insufficient-evidence responses. One unsupported question still retrieves topically related passages, as shown in Phase 3.

Query embedding plus the Chroma query measured **38.5 ms p95**, below the provisional Phase 2 retrieval budget of 50 ms on this machine. Local HTTP p95 includes additional in-process overhead. Cold lookup excludes initial package installation, model download, and index building. The simulated Gemini run repeats three answerable queries. Its 0.47 ms median provider stage reflects only the mock transport, so the 128.5 ms median is a measurement of this app's path with simulated upstream behavior.

## Tokens and provider calls

- Local lookup used **13–26 embedding input tokens** per query, including special tokens, and **zero generation tokens**. The recorded embedding count comes from the local encoder tokenizer with its truncation limit. This adds a tokenizer pass included in the measured embedding stage. The ingestion chunk cap remains 256 embedding tokens.
- Every simulated generation made one call and sent 1,527–1,553 JSON bytes under the 8,192-byte input budget. Request traces list the instruction, question, and evidence byte sizes separately. These are payload sizes. The API output bound is 512 generation tokens.
- The mock returned 300 input tokens, 12 output tokens, zero thought tokens, and 312 total tokens, which the audit recorded as provider-reported within the simulation. These values exercise parsing. Live prompt, output, thought, and total token counts remain unmeasured.
- Successful responses without usage data and simulated failures record unknown token counts. Paths that make no generation call record measured zero generation usage.

## Fallback and blocking traces

| Check | Response | Provider calls | Recorded reason |
|---|---|---:|---|
| Key-free chat | Policy excerpts | 0 | `gemini_disabled` |
| Request above an intentionally lowered byte budget | Policy excerpts | 0 | `context_budget_exceeded`, outbound blocked |
| Simulated timeout | Policy excerpts | 1 | `provider_timeout` |
| Simulated HTTP 429 | Policy excerpts | 1 | `provider_quota` |
| Simulated invalid citation | Policy excerpts | 1 | `invalid_citations` |

The timeout was injected immediately to verify fallback logic. It does not measure provider timeout duration. The benchmark also asserts no retries and checks usage fields on a successful response without usage metadata. Request IDs link HTTP responses to structured audit events, which contain no prompts, evidence text, API keys, or upstream bodies.

## Reproduce

After the [local setup](../README.md#local-policy-lookup), run from the repository root:

```powershell
.\.venv\Scripts\python -m evals.benchmark_requests --output .local/request-benchmark.json
```

With a configured key and model, add `--live-requests 5` to opt in to up to five real Gemini calls. The benchmark stops the live sequence on the first fallback and saves individual timings and returned usage. The [Gemini API response reference](https://aistudio.google.com/api-reference/generate-content) documents the usage fields.
