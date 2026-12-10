# Adv.Sahil.OS 1.0 RC2 — Preview 1

Base: Build #22, commit 6d78dceb53b89c574984713ad8d2d3b05ec9a019. This is a consolidated **development preview**, not a tested production release.

## Implemented in this source package
- Practice center: local read-only search across cases, hearings, clients, drafts, non-archived document metadata, office tasks and ledger descriptions.
- Deadline board: pending dated hearings and open tasks, including overdue dates through the next seven days; capped results and explicit date-verification warning.
- Navigation from hits to the corresponding case or module, with linked-case filtering for drafts and documents.
- 14 additional English, Marathi and Hindi drafting outlines (19 total), with searchable template picker; no fabricated legal authorities or filing-ready assertions.
- Client directory search now includes address, notes and linked case identifiers.
- Refined glass gradient and reduced blur; opaque surfaces when glass effects are disabled.
- New automated search, deadline and template regression tests.
- Version and ZIP validation guard updated together; branch auto-build disabled to avoid repeated CI runs.

## Validation
Source ZIP member integrity and round-trip checks performed before commit. New Dart tests are included, but Flutter analysis, native Android/Windows compilation and device testing are NOT yet run for this preview. Baseline Build #22 remains on main. No production Supabase migration, data changes, key creation or secrets changes.

## Still pending
Permanent Android signing (owner-controlled keystore and repository secrets); encryption of live database and managed documents with verified migration/recovery; OneDrive Graph authentication and file synchronization; native Word integration beyond export/opening; direct authorized court-service automation; custom graphical letterhead/logo/watermark; office staff authorization; AI assistant; automated app updates; device/performance validation. Existing RC1 capabilities are preserved, not represented as newly finished RC2 features.

The authoritative build input is Adv-Sahil-OS-1.0-RC2-source.zip. Files under docs/rc2-review are review copies of new/modified source. Do not install an unverified preview or uninstall the existing APK. Do not merge until the remaining intended scope and verification are ready. Use one consolidated Windows/Android build at that point.

Package SHA-256: `8e61de0b108be20c9f01a65a787f859e47cd82765e7150628d9e96aa8d5e25b8`
