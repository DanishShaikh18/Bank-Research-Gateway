# Bank Research Gateway

A local research assistant for a fictional bank policy corpus. Enter a question
to retrieve matching policy passages with document and section citations.
The web app uses FastAPI and ChromaDB. Gemini and Tavily are optional.

## What it does

- **Internal policies** searches the local index. When configured, Gemini can
  select relevant sentences from the retrieved evidence in one call. The app
  checks the selections and builds the answer and citations from those sentences.
  With no key, on a timeout or quota failure, or if the selection is invalid,
  the app displays candidate excerpts. An empty evidence set or empty valid
  model selection produces an insufficient-evidence response.
- **Public web** is a separate mode. Tavily receives the sanitized search query
  and the app returns public results. The request carries no internal passages.

## How the privacy part works

The HTTP gateway redacts detected identifiers from the question and
evidence immediately before sending either to a provider. Detection combines
structured patterns, spaCy name recognition, and a contact-phrase rule.
Overlapping spans are redacted together. No restoration step is needed for
policy questions. Redaction is best-effort and measured on synthetic fixtures.
Use fictional or public material for this demo.

Ingestion also scans Markdown before indexing.

## Retrieval

Policy chunks retain their full heading path and fit within the embedding
token budget. Lookup uses dense cosine similarity in ChromaDB with a minimum
score of 0.68 for the best match. When a question names one policy code,
lookup prioritizes its sections within the six dense candidates before
returning up to three passages. The [original comparison](evals/PHASE3.md)
documents how dense, lexical, and hybrid retrieval performed, including the
limits of the score cutoff.

Embeddings run entirely locally — **zero Gemini API calls** for search.

## Local policy lookup

From the repository root in Windows PowerShell, use Python 3.13 and a project virtual environment. Initial setup needs internet access to obtain the packages and two public models. The local service accepts queries without a Google or Tavily account. An environment file is optional.

```powershell
python --version  # Use Python 3.13 on PATH
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m scripts.prepare_model
.\.venv\Scripts\python -m scripts.ingest
.\.venv\Scripts\python -m uvicorn server:app --host 127.0.0.1 --port 8000
```

### Two-minute reviewer walkthrough

1. Open [the local app](http://127.0.0.1:8000). **Local policy lookup** is the default and uses no provider even if keys are configured.
2. Click **Workstation inactivity**, then expand **Session Life Cycle & Inactivity Limits**. The passage from `authentication_policy.md` gives the 15-minute workstation lock rule.
3. Click **Request vs. session timeout** to see the distinction between an application operation and a workstation session. Click **Password rotation** to see an insufficient-evidence response.
4. Choose **Policy answer with Gemini** for cited sentences when a key and free quota are available. Open a sentence's citation to see its source. With no key, on a quota error, or on a timeout, the same card keeps the local passages available. The offline provider-failure tests replay all three cases.

The 16 fictional Markdown policies under `fixtures/policies/` produce 84 passages with the default encoder. Try comparing inactivity limits for an employee workstation, a contractor virtual desktop and an administrator console. The publication review in `research_data.md` spans two chunks. This single-turn demo is intended for one trusted local user.

The setup uses the English spaCy pipeline for ingestion and the CPU version of BGE small English v1.5 at revision `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` for embedding. The download step stores the encoder under `.local/models/`. Rerun the ingestion command to rebuild the index. It writes a separate generation under `.local/policy-index/` and switches the active pointer after validation. An interrupted build leaves the previous generation available. The local lookup route follows the active pointer. Old generations remain on disk.

Set `CHROMA_PERSIST_DIRECTORY` for both ingestion and serving to keep a separate index. To ingest an alternative Markdown folder, pass `--source DIRECTORY`. Keep private sources out of the fixture directory.

`GET /health` checks that the web process responds. `GET /ready` checks that it can load the local encoder and open a populated collection. `POST /lookup` always uses local retrieval, including when provider keys are configured. The existing chat page uses the same retrieval path when `GOOGLE_API_KEY` is empty. After model preparation, ingestion and lookup use local files.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/ready
Invoke-RestMethod http://127.0.0.1:8000/lookup -Method Post -ContentType application/json -Body '{"message":"What are the session inactivity limits for employee workstations?"}'
```

To enable cited internal answers, set `GOOGLE_API_KEY`. The demo defaults to `gemini-3.5-flash-lite` with low thinking and a 30-second request timeout. Set `GEMINI_MODEL` to override the model, or set `TAVILY_API_KEY` to enable explicit public web search. Keep keys in the local Git-ignored `.env` and restart the server after changes. See [.env.example](.env.example).

## Testing

```bash
.\.venv\Scripts\python -m pip install pytest==8.4.2
.\.venv\Scripts\python -m pytest -v

# Offline retrieval evaluation
.\.venv\Scripts\python -m evals.run_rag_eval --split heldout --strategy dense --threshold 0.6447
.\.venv\Scripts\python -m evals.run_rag_eval --split heldout --strategy policy --threshold 0.68

# Replay saved Gemini responses offline
.\.venv\Scripts\python -m evals.check_answers
```

See the [retrieval comparison](evals/PHASE3.md) for held-out results and [Phase 4 verification](evals/PHASE4.md) for outbound payload checks. Run pytest with `-m "not integration"` to skip tests that load the real embedding model.

The [request benchmark](evals/PHASE5.md) documents latency, token accounting, and provider fallback traces. It runs locally with a mock provider by default.

## Expanded corpus check

The [72 questions](evals/rag_cases.jsonl) cover 16 fictional policies and 84 passages. Each split has 27 answerable and 9 unsupported questions. Complete evidence requires every labeled sentence in an allowed source among the top three passages. Matching one heading is enough for a section hit. Exact labels may miss other valid evidence.

| Held-out retrieval | Dense, 0.6447 | Policy code priority, 0.68 |
|---|---:|---:|
| Section Hit@3 | 24/27 | 26/27 |
| Complete evidence@3 | 23/27 | 25/27 |
| MRR@3 | 0.815 | 0.889 |
| Unsupported questions returning excerpts (lower is better) | 8/9 | 6/9 |

On development, raising the cutoff reduced unsupported returns from 8 to 5 but lost one recovery question (26 to 25 complete evidence sets). On held-out questions, policy code priority recovered the linkage and logging rules. Retrieval still missed the customer-file prohibition on rag_036 and part of the loan decision evidence on rag_039. The original 24 held-out questions were previously inspected. Treat this as a regression comparison on a small corpus. [Saved retrieval metrics](evals/expanded-retrieval.json)

### Five live Gemini checks

Four answerable questions and one unsupported timeout question went through the real policy answer function. All four answers included the required facts and the timeout question was declined. **4/5 passed strict grading** (all and only the labeled sentences with their expected sources, or a correct refusal). The two-source kiosk answer (rag_068) also advised checking the settlement ledger and holding the payment. Both instructions were supported but outside the exact target.

All **9/9 sentence citations** matched their cited excerpts. The offline tests also verify those excerpts against the fixture sections. This small selected sample does not estimate overall answer accuracy or refusal reliability. [Saved answers and usage](evals/expanded-answers.json). Adding `--live` to the replay command uses up to five Gemini calls and replaces the sample on completion.

## Historical benchmarks on the original four policies

| Held-out retrieval, four policies and 12 passages | Phase 2 baseline | Dense lookup |
|---|---:|---:|
| Correct section in top three | 18/18 | 17/18 |
| Required evidence groups found on multi-section questions | 8/8 | 8/8 |
| Unsupported questions that still returned passages | 6/6 | 3/6 |

The cutoff reduced unsupported returns from six to three on held-out dense retrieval. The dense ranking missed one question the Phase 2 baseline found. When asked whether public AI could receive a customer file, search found AI-usage passages and missed the governing PII section. The interface exposes the evidence and labels key-free results as **excerpts**. [Retrieval comparison](evals/PHASE3.md)

| Request path | Sample size | p50 | p95 |
|---|---:|---:|---:|
| Warm local lookup | 60 | 40.2 ms | 44.4 ms |
| Warm Gemini request path with mock transport | 30 | 128.5 ms | 140.5 ms |

A cold local lookup took 14.29 s with model initialization. Measurements used an AMD Ryzen 5 7535HS on Windows 11, CPU embeddings, and sequential in-process HTTP requests. Local lookup used 13–26 embedding input tokens and zero generation tokens per query. The mocked Gemini numbers measure the app path with a simulated upstream. Live Gemini latency and token counts were outside that benchmark. [Request benchmark](evals/PHASE5.md) · [Raw traces](evals/phase5-benchmark.json)

The outbound tests saw zero raw identifiers in 26 labeled question-payload checks across both modes. These were synthetic examples. [Payload verification](evals/PHASE4.md)

In one live Flash-Lite smoke test, the workstation inactivity question returned the **15-minute lock rule** and correctly cited **Authentication Policy → Session Life Cycle & Inactivity Limits**. Gemini took **2.28 s** and the full in-process request took **3.93 s** with the local index preloaded. Gemini reported **263 input + 20 output = 283 total tokens**. This is one request on the fictional corpus. [Saved live result](evals/gemini-policy-smoke-flash-lite.json)

## Known limitations

- No authentication or access control — one trusted user per session.
- No per-document access rules; anything indexed is retrievable by anyone.
- The synthetic payload suite covers a limited set of identifier formats and names.
- A passage can be topically relevant without answering the question. Gemini's sentence choices can omit context, even when the citations are valid.
- Runs locally. No cloud deployment step.
