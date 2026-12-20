# Payment reconciliation

Fictional policy OPS-PAY-402. Effective 2026-04-01. Covers corporate transfer investigations after submission.

## Uncertain submission

A payment request timeout leaves the settlement outcome unknown. Check the original instruction reference in the settlement ledger before taking further action. Keep the payment on hold during the investigation.

## Confirmed settlement

If the ledger shows a settled instruction matching the amount, currency and beneficiary, close the investigation as paid. Do not submit a replacement even when the customer interface shows a failed request.

## Confirmed rejection

A final rejection permits preparation of a replacement instruction with a new reference linked to the original. Obtain approvals under PAY-401 before release. Never reuse a rejected instruction's approvals.

## Missing ledger entry

Absence of a ledger entry is not confirmation of rejection. Ask the settlement operator for a final status. If the status remains unresolved at daily close, carry the hold forward and notify the next shift.

## Duplicate settlement

Escalate two matching settlements to the payments supervisor immediately. Only the recovery team may initiate a recall. Do not debit the beneficiary directly to correct the duplicate.
