# Adv.Sahil.OS — development starter 0.1
This is source code, not an installer or production release. Flutter SDK is unavailable in the authoring environment; compilation and runtime tests have not been performed. Use fictional data only: local SQLite is not encrypted yet.

## Build on Windows
Install Flutter stable, Android SDK, and Visual Studio with Desktop development with C++. In this directory run:

```
flutter doctor
flutter create --platforms=windows,android --project-name adv_sahil_os .
flutter pub get
flutter analyze
flutter run -d windows
flutter build windows
flutter build apk --debug
```
If flutter create modifies existing files, restore lib/main.dart and pubspec.yaml from the archive before pub get. Android debug APK is for testing only. Windows build output is not an installer.

## Implemented in source
Local SQLite case registration/editing, manual court/authority names, search, daily combined diary, date-awaited count, case details, transactional hearing history and next-date updates, system light/dark theme. No external network calls.

## Not implemented
Supabase sync/auth/RLS, encrypted database and backup, biometric lock, office permissions, document storage, Word, browser, court portal integrations, notifications, PDF tools, WhatsApp, AI, multilingual UI, full glass design, import/export, signed installers. Do not use for real client data until security and recovery are implemented and verified.

## Next milestones
1. Build/analyze on both targets and test local workflows with synthetic data.
2. Add encrypted storage, authentication, office RLS, sync outbox and conflict review; test backup/restore.
3. Add browser and verify court portal access; integrate Microsoft OAuth and document storage.
4. Add drafting, PDF, sharing, notifications, research and optional AI.
5. Security and performance tests; sign and package releases.
