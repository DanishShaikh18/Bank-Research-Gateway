# Phase 4 grounding and outbound verification

Internal requests retrieve locally before consulting Gemini. The model receives a redacted question and numbered, redacted source sentences. It selects up to four IDs. The server validates the IDs and constructs the answer and citations from the corresponding text. This makes fabricated quotations impossible through the response schema. The selected passages can still be incomplete or irrelevant. The instruction asks the model to include exceptions and cover all parts of a question.

An empty selection means insufficient evidence. Missing credentials, an over-budget request, timeout, quota failure, or invalid IDs return candidate excerpts. The request is capped at 8,192 serialized bytes and 512 output tokens. The byte cap bounds input size without a separate counting call. Actual input token measurements are deferred. Public search runs only in explicit public mode and sends the redacted query with no internal passages.

## Outbound checks

Tests run the real HTTP route, redactor, JSON serializer, and response validator. An HTTPX mock transport captures the final wire requests and provides controlled responses. Gemini and Tavily are never contacted during these tests. Identifiers were counted by type using labeled span coverage.

| Identifier type | Detected / labeled |
|---|---:|
| Person | 3/3 |
| Email | 1/1 |
| Account number | 2/2 |
| Employee ID | 1/1 |
| Application ID | 3/3 |
| Phone | 1/1 |
| PAN | 1/1 |
| Aadhaar | 1/1 |

Seven fixtures contained 13 labeled question identifiers. Each fixture was submitted in both modes, with zero raw identifiers across the 26 question-payload checks. A separate retrieved-text fixture checked an additional name and email in the Gemini payload. Four clean questions passed through each mode unchanged, with zero false blocks across eight clean requests. An identifier-only public query produced no external request.

The first run caught two names missed by spaCy. The added contact-phrase rule redacts those names in the fixtures. That rule can redact a capitalized organization name in the same context. This test set does not estimate coverage on arbitrary inputs. Other tests cover overlapping spans, model selection, the configured model name, source instructions with no tools attached, invalid citation fallback, quota and timeout fallback, and context-budget rejection.

## Held-out review sample

The integration test replays reviewed selections against real retrieval from a temporary index. These are scripted choices, so the results check citation plumbing and illustrate expected behavior. They do not measure live Gemini selection accuracy.

| Case | Review |
|---|---|
| rag_025 | The authentication source supports the approved FIDO2 and WebAuthn factors. |
| rag_033 | The session policy supports the eight-hour expiry during active use. |
| rag_040 | Two sources support both claims, the two-session limit and the immediate shared-workstation lock. |
| rag_036 | The expected PII section was missing from the retrieved evidence. The scripted model abstains on an answerable question. |
| rag_044 | The local gate correctly abstains before any provider call. The corpus gives no lost-key contact. |
| rag_045 | The retrieved source describes what ends when a request times out. The scripted model correctly abstains because the duration is absent. |

The replay yields four supported material claims, zero unsupported claims, two correct abstentions, and one unnecessary abstention over six questions. A human review of live Gemini selections remains pending.

Run `python -m pytest tests/test_research.py -q` in the project virtual environment after local model setup.
