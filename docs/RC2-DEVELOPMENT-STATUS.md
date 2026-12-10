# Adv.Sahil.OS 1.0 RC2 — Recovery verification preview

Stable base: Build #22 (`6d78dceb53b89c574984713ad8d2d3b05ec9a019`). Build #26 (`807ed6dc792634f9856d86ec069589e9307f4c2d`) passed Windows and Android Actions, including the corrected template regressions. Device installation has not been tested.

## New in this revision
- Backup screen now offers read-only verification of encrypted backup files without importing records or staging documents.
- Checks authenticated decryption, account ownership, compatible schema, record relationships, and every managed document's size and SHA-256 digest. Reports record/document counts; not a guarantee of successful restore on a particular device.
- Adds regression tests for valid verification, incompatible schema, wrong account and damaged document content.
- Consolidates Build #26's 20-template count and multi-match search assertions directly into the authoritative ZIP; removes the temporary CI-only patch. Retains all existing templates and tests.
- Source ZIP changed members checked for CRC and readback; unchanged members retain identical compressed bytes.

## RC2 features previously compiled in Build #26
Local practice search (seven modules), deadline board, linked module navigation, 20 multilingual drafting templates, improved client search and glass UI.

## Pending verification and scope
New recovery feature requires Windows/Android CI and physical-device validation. Permanent Android signing requires the owner's correct existing signing identity or a recovery-tested migration. Live database and managed document encryption, custom branding, OneDrive, native Word integration, court services, staff authorization, AI, automatic updates and device/performance validation remain pending. No production database or secrets changed. Do not uninstall existing APK before recovery and signing are verified.

Authoritative source ZIP Git blob: `26ed12735365649179ed43a9d100cb39898fb481`. The CI records its SHA-256 in build metadata. Keep stable main unchanged until release validation.
