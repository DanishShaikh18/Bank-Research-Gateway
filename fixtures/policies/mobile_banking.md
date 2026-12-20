# Retail mobile banking

Fictional policy MOB-110. Effective 2026-03-01. Covers retail customers using the mobile app.

## Device enrollment

A customer may register two devices. A device replacement requires identity verification and removal of the old registration when the limit has been reached. Reinstalling the app requires fresh enrollment.

## App inactivity

The mobile banking app locks after 3 minutes of inactivity. Returning from the background requires authentication immediately if a transfer was awaiting confirmation.

## Session expiry

Customer mobile sessions end after 30 minutes even with continuous use. Unlocking the device does not restart that period. Session expiry discards an unconfirmed transfer but does not reverse a submitted payment.

## Lost devices

After verifying the caller, customer support must revoke the missing device registration and terminate its sessions. Other registered devices remain active unless the customer reports account compromise.

## New payees

For 12 hours after enrolling a replacement device, customers may pay existing payees only. A transfer to a newly added payee must wait until the restriction expires. Support cannot shorten this interval.
