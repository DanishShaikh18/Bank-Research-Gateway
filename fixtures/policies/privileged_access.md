# Privileged access

Fictional policy ADM-101. Effective 2026-02-01. Applies to administrative consoles opened from employee workstations.

## Elevation

Use a separate named administrator identity. The change owner must approve the target system and permitted actions before elevation. A ticket covering a database patch does not grant access to the payment console.

## Console inactivity

Lock the administrator console after 5 minutes without input. Background jobs do not reset the idle timer. This control does not change the workstation lock interval in AUTH-SEC-042.

## Elevation expiry

Administrative privileges expire 60 minutes after approval, including time spent waiting to connect. A fresh approval is required to continue. Closing the console ends the grant early.

## Emergency access

During an outage, the incident commander may authorize a 20-minute emergency grant without a change ticket. Record the incident reference before use. Emergency access cannot be renewed or used to approve payments.

## Independent review

A reviewer who did not use the grant must compare the administrative actions with the approved scope by the end of the next business day. Escalate unexplained changes to the security team.
