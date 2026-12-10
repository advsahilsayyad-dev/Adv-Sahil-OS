# Android signing and update safety

Baseline: successful RC1 build 22, commit 6d78dceb53b89c574984713ad8d2d3b05ec9a019. Preserve main and installed records.

Build 22 uses a temporary debug certificate. A new permanent certificate cannot update an installed APK signed by a different certificate. Before any transition, identify the installed signing certificate, finish cloud sync, export an encrypted backup, and verify restoration on a separate test device or profile. Local documents may not be cloud synchronized. Do not uninstall or clear data until recovery is verified.

Generate a durable release keystore on an owner-controlled computer. Keep an encrypted offline backup and password recovery information separately. Never commit the keystore, passwords or base64 key contents, or paste them into chat. The existing build workflow accepts repository Actions secrets ANDROID_KEYSTORE_BASE64, ANDROID_KEYSTORE_PASSWORD, ANDROID_KEY_ALIAS and ANDROID_KEY_PASSWORD. Configure all four together. The application ID must remain unchanged. Verify certificate fingerprint against the expected release certificate and verify APK installation, login, database migration, offline records, documents and sync before release. A new key requires a planned one-time migration if the existing key cannot be recovered.

Do not treat temporary debug builds as stable releases. No production changes are authorized by this document alone.
