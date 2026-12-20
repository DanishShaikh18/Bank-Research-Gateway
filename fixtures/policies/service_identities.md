# Service identities

Fictional policy SVC-218. Effective 2026-01-15. Governs unattended workloads and scheduled integrations.

## Identity ownership

Assign a distinct identity to each workload and environment. Record a primary and backup owner in the service register. Human operators must not sign in interactively using workload credentials.

## Access token lifetime

Issue workload access tokens for at most 15 minutes. A long batch job must obtain a fresh token through workload identity. Token expiry does not cancel an operation already accepted by the receiving service.

## Rotation of client certificates

For integrations that cannot use workload identity, rotate client certificates every 90 days. Permit both certificates for a maximum of 24 hours during planned rollover. Revoke a compromised certificate immediately without an overlap period.

## Failed requests

After a request timeout, look up the operation reference before retrying a write. If the receiver cannot confirm the outcome, queue the operation for reconciliation. Do not infer failure from expiry of the access token.

## Diagnostic records

Record the service identity alias and outcome code for denied access. Follow ENG-OPS-008 for prohibited log content. A token fingerprint must never be used as a substitute for the operation reference.
