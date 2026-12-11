# Adv.Sahil.OS — release candidate handover

Verified build: [43](https://github.com/advsahilsayyad-dev/Adv-Sahil-OS/actions/runs/48716565459), commit 92490b66a728874c8ab4f9e445f029b4668a0795. Both CI jobs passed. This is a release candidate, not a verified stable signed release. Android artifact uses a temporary debug key. Windows is unsigned.

## One-time signing setup
Before changing identity, export an encrypted backup and verify recovery in a separate safe test environment. Never uninstall the only copy of your workspace. Existing temporary certificates cannot be recovered from an APK. A new key requires a one-time migration if the old certificate differs.

On a trusted computer, download release-tools/setup_android_signing.py. Install Python 3.10+, a JDK with keytool, and optionally GitHub CLI. Run the script from the download location with a new private directory outside Git and cloud-synced folders. For Windows PowerShell:
```powershell
gh auth login
python .\setup_android_signing.py --directory "$env:LOCALAPPDATA\AdvSahilSigning" --upload
```
The script checks existing signing secrets before generating a new key. Keep the private key and JSON bundle in a separate encrypted backup. Do not share either in chat, commits, or screenshots. The public certificate fingerprint is not secret. If using manual setup, configure ADV_ANDROID_SIGNING_BUNDLE as an Actions secret and ADV_ANDROID_CERT_SHA256 as an Actions variable. Do not rerun the generator if upload fails; use the existing files to complete configuration.

A fresh CI run must verify the pinned certificate and application ID in.advsahil.adv_sahil_os, with increasing version code. Then test a second signed build over the first without clearing data. Confirm that both builds use the same certificate. Do not label a temporary-key artifact stable.

## Device acceptance checklist
- [ ] Create test civil, criminal and revenue matters and verify persistence after restart.
- [ ] Confirm court filters, connected matters, conflict warnings and independent relief dates.
- [ ] Test bulk adjournment and inspect Roznama.
- [ ] Test Marathi, Hindi and English speech recognition with non-confidential sample text.
- [ ] Index sample scanned PDFs and verify OCR search against original pages.
- [ ] Compare legal calculator results with current authoritative statutes.
- [ ] Compile sample annexures; inspect pagination, watermark and Marathi index.
- [ ] Test Word export and user-selected OneDrive folder export.
- [ ] Use a test account to verify Android-Windows sync, conflict handling, manual sync and offline editing.
- [ ] Verify encrypted backup and recovery with sample data; original documents are local.
- [ ] Test installed APK update with same pinned signing certificate and higher version code.
- [ ] Verify local file checksums, privacy PIN and device encryption.

## Remaining scope
Live SQLite and document files are not application-encrypted. Original documents and OCR indexes are local only. Windows OCR needs Tesseract installed. Device speech recognition depends on OS language support and privacy settings. Direct OneDrive account integration, full criminal law mapping, additional court-fee schedules, graphical family tree and dedicated background interim-relief notifications remain unfinished. Supabase leaked-password protection warning remains. CI passing does not establish device acceptance or complete legal accuracy.
