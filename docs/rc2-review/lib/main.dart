import 'imports.dart';
import 'exports.dart';
import 'reminders.dart';
import 'database.dart';
import 'session_store.dart';
import 'sync_engine.dart';
import 'conflicts.dart';
import 'documents.dart';
import 'ui.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:flutter_quill/flutter_quill.dart'
    show FlutterQuillLocalizations;
import 'portals.dart';
import 'security.dart';
import 'backup.dart';
import 'drafts.dart';
import 'office.dart';
import 'practice_center.dart';
import 'practice_search.dart';
import 'dart:io';
import 'package:local_auth/local_auth.dart';
import 'dart:async';
import 'dart:convert';
import 'dart:typed_data';
import 'package:shared_preferences/shared_preferences.dart';
import 'package:flutter/material.dart';
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';

part 'privacy_gate.dart';

late Database db;
late SharedPreferences prefs;
final privacyLocked = ValueNotifier<bool>(false);
final privacyEnabled = ValueNotifier<bool>(true);
final sessionChanged = ValueNotifier<int>(0);

const uuid = Uuid();
String day(DateTime d) => d.toIso8601String().substring(0, 10);
final navigatorKey = GlobalKey<NavigatorState>();
bool rememberSession = true;
String? startupError;
Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  initializeDatabasePlatform();
  prefs = await SharedPreferences.getInstance();
  appearance.value = ThemeMode.values.firstWhere(
    (m) => m.name == prefs.getString('appearance'),
    orElse: () => ThemeMode.system,
  );
  privacyEnabled.value = prefs.getBool('privacy_enabled') ?? true;
  language.value = prefs.getString('language') ?? 'en';
  glassEffects.value = prefs.getBool('glass_effects') ?? true;
  try {
    final saved = await SessionStore.read();
    if (saved != null) {
      await openOwnerDb(saved.ownerId);
      owner = saved.ownerId;
      token = saved.accessToken;
      refreshToken = saved.refreshToken;
      expiresAt = saved.expiresAt;
      // Never show a remembered workspace before local or account authentication.
      privacyLocked.value = true;
    }
  } catch (_) {
    startupError =
        'The remembered session could not be opened. Sign in again. Saved records are retained.';
  }
  runApp(const App());
}

Future<void> openOwnerDb(String account) async {
  db = await openWorkspaceDatabase(account);
}

const cloudUrl = 'https://hmbcpykqcvsgsbqsopjj.supabase.co';
const publicKey = 'sb_publishable_OhOz3WJm-n2Zq8mU5Dstfw_5dVSYZnw';
String? token;
String? refreshToken;
DateTime? expiresAt;
Future<void>? renewing;
int authGeneration = 0;
bool sessionClosing = false;
Future<void> renewSession() async {
  if (owner == null || refreshToken == null)
    throw StateError('Sign in required');
  if (expiresAt != null &&
      DateTime.now().isBefore(expiresAt!.subtract(const Duration(minutes: 2))))
    return;
  if (renewing != null) return renewing;
  final expected = owner!;
  final generation = authGeneration;
  final future = () async {
    final result = await request(
      'POST',
      '/auth/v1/token?grant_type=refresh_token',
      auth: false,
      body: {'refresh_token': refreshToken},
    );
    if (owner != expected || sessionClosing || generation != authGeneration)
      return;
    if (result['user']['id'] != expected) throw StateError('Account mismatch');
    await setSession(result, expected, generation: generation);
  }();
  renewing = future;
  try {
    await future;
  } finally {
    renewing = null;
  }
}

Future<void> setSession(
  dynamic result,
  String expected, {
  int? generation,
}) async {
  if (sessionClosing ||
      (generation != null && generation != authGeneration) ||
      owner != expected)
    throw StateError('Account changed');
  token = result['access_token'] as String;
  refreshToken = result['refresh_token'] as String;
  expiresAt = DateTime.now().add(
    Duration(seconds: (result['expires_in'] as num?)?.toInt() ?? 3600),
  );
  if (rememberSession) {
    await SessionStore.save(
      SavedSession(
        ownerId: expected,
        accessToken: token!,
        refreshToken: refreshToken!,
        expiresAt: expiresAt!,
      ),
    );
  }
}

String? owner;
bool Function() currentSessionGuard() {
  final expectedOwner = owner;
  final expectedGeneration = authGeneration;
  return () =>
      expectedOwner != null &&
      owner == expectedOwner &&
      authGeneration == expectedGeneration &&
      !sessionClosing;
}

Future<dynamic> request(
  String method,
  String path, {
  Object? body,
  bool auth = true,
  bool representation = false,
}) async {
  final accessToken = token;
  final expectedOwner = owner;
  final expectedGeneration = authGeneration;
  void checkAccount() {
    if (auth &&
        (accessToken == null ||
            expectedOwner == null ||
            owner != expectedOwner ||
            expectedGeneration != authGeneration ||
            sessionClosing)) {
      throw StateError('Account changed or sign in required');
    }
  }

  checkAccount();
  final client = HttpClient()..connectionTimeout = const Duration(seconds: 15);
  try {
    final req = await client
        .openUrl(method, Uri.parse('$cloudUrl$path'))
        .timeout(const Duration(seconds: 20));
    // The connection can finish after sign out/account switching. Never attach
    // a different account's current credentials to an already prepared body.
    checkAccount();
    req.headers.set('apikey', publicKey);
    if (auth) req.headers.set('Authorization', 'Bearer $accessToken');
    req.headers.contentType = ContentType.json;
    if (representation)
      req.headers.set('Prefer', 'return=representation, missing=default');
    if (body != null) req.write(jsonEncode(body));
    final res = await req.close().timeout(const Duration(seconds: 20));
    final raw = await res
        .transform(utf8.decoder)
        .join()
        .timeout(const Duration(seconds: 20));
    checkAccount();
    if (res.statusCode < 200 || res.statusCode >= 300)
      throw Exception('Server response ${res.statusCode}');
    return raw.isEmpty ? null : jsonDecode(raw);
  } finally {
    client.close(force: true);
  }
}

class Login extends StatefulWidget {
  const Login({super.key});
  @override
  State<Login> createState() => _Login();
}

class _Login extends State<Login> {
  final email = TextEditingController(), password = TextEditingController();
  bool busy = false;
  String error = '';
  @override
  void dispose() {
    email.dispose();
    password.dispose();
    super.dispose();
  }

  Future<void> signIn() async {
    if (busy) return;
    setState(() {
      busy = true;
      error = '';
    });
    final loginGeneration = ++authGeneration;
    sessionClosing = false;
    var databaseOpened = false;
    var loginStage = 'Authentication';
    try {
      final result = await request(
        'POST',
        '/auth/v1/token?grant_type=password',
        auth: false,
        body: {'email': email.text.trim(), 'password': password.text},
      );
      final id = result['user']['id'] as String;
      if (!accountIdPattern.hasMatch(id)) throw Exception('Invalid account');
      if (!mounted || loginGeneration != authGeneration) return;
      loginStage = 'Local database';
      await openOwnerDb(id);
      databaseOpened = true;
      owner = id;
      loginStage = 'Secure session storage';
      if (!rememberSession) await SessionStore.clear();
      await setSession(result, id, generation: loginGeneration);
      loginStage = 'Workspace preferences';
      await prefs.setString('account_email_$id', email.text.trim());
      final lifecycle = WidgetsBinding.instance.lifecycleState;
      privacyLocked.value =
          lifecycle != null && lifecycle != AppLifecycleState.resumed;
      startupError = null;
      sessionChanged.value++;
      password.clear();
      loginStage = 'Workspace navigation';
      if (mounted)
        Navigator.of(
          context,
        ).pushReplacement(MaterialPageRoute(builder: (_) => const Home()));
    } catch (e) {
      if (databaseOpened) {
        try {
          await SessionStore.clear();
        } catch (_) {}
        try {
          await db.close();
        } catch (_) {}
      }
      token = null;
      refreshToken = null;
      expiresAt = null;
      owner = null;
      // Do not display raw exceptions: they may contain credentials or data.
      final message = loginStage == 'Authentication'
          ? 'Authentication failed. Check credentials and internet.'
          : 'Authentication succeeded, but $loginStage failed. Saved records were not cleared.';
      if (mounted)
        setState(() => error = '$message (${e.runtimeType})');
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    body: WorkspaceBackground(
      child: Center(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 460),
            child: GlassPanel(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  const Icon(Icons.balance_rounded, size: 54),
                  const SizedBox(height: 20),
                  Text(
                    'Adv.Sahil.OS',
                    textAlign: TextAlign.center,
                    style: Theme.of(context).textTheme.headlineMedium,
                  ),
                  Text(
                    tr('Private legal workspace'),
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 28),
                  TextField(
                    controller: email,
                    autocorrect: false,
                    keyboardType: TextInputType.emailAddress,
                    autofillHints: const [AutofillHints.username],
                    decoration: InputDecoration(labelText: tr('Email')),
                  ),
                  const SizedBox(height: 14),
                  TextField(
                    controller: password,
                    obscureText: true,
                    autofillHints: const [AutofillHints.password],
                    onSubmitted: (_) => signIn(),
                    decoration: InputDecoration(labelText: tr('Password')),
                  ),
                  CheckboxListTile(
                    contentPadding: EdgeInsets.zero,
                    value: rememberSession,
                    onChanged: busy
                        ? null
                        : (v) => setState(() => rememberSession = v ?? true),
                    title: const Text('Keep me signed in on this device'),
                  ),
                  FilledButton(
                    onPressed: busy ? null : signIn,
                    child: Text(busy ? 'Signing in…' : tr('Sign in')),
                  ),
                  if (error.isNotEmpty || startupError != null)
                    Padding(
                      padding: const EdgeInsets.symmetric(vertical: 12),
                      child: Text(
                        error.isNotEmpty ? error : startupError!,
                        style: TextStyle(
                          color: Theme.of(context).colorScheme.error,
                        ),
                      ),
                    ),
                  const SizedBox(height: 18),
                  const Text(
                    'First sign-in requires internet. Set a workspace PIN or enable device authentication to unlock a remembered workspace offline.',
                    textAlign: TextAlign.center,
                  ),
                  const SizedBox(height: 12),
                  const Text(appVersion, textAlign: TextAlign.center),
                ],
              ),
            ),
          ),
        ),
      ),
    ),
  );
}

final appearance = ValueNotifier<ThemeMode>(ThemeMode.system);

class App extends StatelessWidget {
  const App({super.key});
  ThemeData design(Brightness brightness) {
    final dark = brightness == Brightness.dark;
    final scheme = ColorScheme.fromSeed(
      seedColor: const Color(0xff276b8c),
      brightness: brightness,
    );
    return ThemeData(
      useMaterial3: true,
      colorScheme: scheme,
      fontFamily: 'NotoSans',
      fontFamilyFallback: const ['NotoDevanagari'],
      scaffoldBackgroundColor: dark
          ? const Color(0xff0e1928)
          : const Color(0xffedf3fa),
      cardTheme: CardThemeData(
        elevation: 0,
        margin: const EdgeInsets.symmetric(vertical: 5),
        color: dark ? const Color(0xff1c2c3e) : const Color(0xfff9fcff),
        shape: RoundedRectangleBorder(
          borderRadius: BorderRadius.circular(20),
          side: BorderSide(color: scheme.outlineVariant.withValues(alpha: 0.4)),
        ),
      ),
      inputDecorationTheme: InputDecorationTheme(
        filled: true,
        border: OutlineInputBorder(borderRadius: BorderRadius.circular(16)),
      ),
      navigationBarTheme: NavigationBarThemeData(
        backgroundColor: scheme.surface,
        indicatorColor: scheme.secondaryContainer,
      ),
      navigationRailTheme: NavigationRailThemeData(
        backgroundColor: scheme.surface,
      ),
      appBarTheme: AppBarTheme(
        backgroundColor: scheme.surface,
        surfaceTintColor: Colors.transparent,
        elevation: 0,
      ),
    );
  }

  @override
  Widget build(BuildContext context) => AnimatedBuilder(
    animation: Listenable.merge([appearance, language]),
    builder: (context, _) => MaterialApp(
      navigatorKey: navigatorKey,
      debugShowCheckedModeBanner: false,
      title: 'Adv.Sahil.OS',
      theme: design(Brightness.light),
      darkTheme: design(Brightness.dark),
      themeMode: appearance.value,
      locale: Locale(language.value),
      supportedLocales: const [Locale('en'), Locale('hi'), Locale('mr')],
      localizationsDelegates: const [
        GlobalMaterialLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        FlutterQuillLocalizations.delegate,
      ],
      builder: (context, child) => PrivacyGate(child: child!),
      home: owner == null ? const Login() : const Home(),
    ),
  );
}

class Home extends StatefulWidget {
  final bool enableAutoSync;
  const Home({super.key, this.enableAutoSync = true});
  @override
  State<Home> createState() => _Home();
}

class _Home extends State<Home> with WidgetsBindingObserver {
  Timer? poll;
  bool editing = false, foreground = true, leaving = false;
  String syncStatus = "Waiting for sync";
  List<String> lastConflicts = [];
  void unlocked() {
    if (!privacyLocked.value) autoSync();
  }

  void autoSync() {
    if (widget.enableAutoSync &&
        mounted &&
        !privacyLocked.value &&
        foreground &&
        !editing &&
        !syncing &&
        !leaving)
      unawaited(cloudSync(automatic: true));
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    foreground = state == AppLifecycleState.resumed;
    if (foreground) autoSync();
  }

  @override
  void dispose() {
    poll?.cancel();
    privacyLocked.removeListener(unlocked);
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  int tab = 0;
  int diaryDays = 1;
  String courtFilter = 'All';
  Future<void> configurePin() async {
    if (syncing || editing || leaving || owner == null) return;
    final expected = owner!;
    final expectedGeneration = authGeneration;
    editing = true;
    final pass = TextEditingController(),
        pin = TextEditingController(),
        confirm = TextEditingController();
    try {
      final action = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Offline workspace PIN'),
          content: SingleChildScrollView(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                const Text(
                  'Verify your account password online to set or remove the local PIN.',
                ),
                TextField(
                  controller: pass,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: 'Account password',
                  ),
                ),
                TextField(
                  controller: pin,
                  obscureText: true,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(
                    labelText: 'New PIN (6–12 digits)',
                  ),
                ),
                TextField(
                  controller: confirm,
                  obscureText: true,
                  keyboardType: TextInputType.number,
                  decoration: const InputDecoration(labelText: 'Confirm PIN'),
                ),
              ],
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancel'),
            ),
            TextButton(
              onPressed: () => Navigator.pop(ctx, 'remove'),
              child: const Text('Remove PIN'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, 'set'),
              child: const Text('Save PIN'),
            ),
          ],
        ),
      );
      if (action == null) return;
      if (action == 'set' && pin.text != confirm.text)
        throw StateError('PIN mismatch');
      final result = await request(
        'POST',
        '/auth/v1/token?grant_type=password',
        auth: false,
        body: {
          'email': prefs.getString('account_email_$expected'),
          'password': pass.text,
        },
      );
      if (result['user']['id'] != expected ||
          owner != expected ||
          authGeneration != expectedGeneration ||
          sessionClosing)
        throw StateError('Account mismatch');
      if (action == 'remove') {
        await WorkspacePin.remove(expected);
      } else {
        await WorkspacePin.set(expected, pin.text);
      }
      if (mounted)
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(const SnackBar(content: Text('PIN settings updated')));
    } catch (_) {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'Unable to update PIN. Check password, PIN format and connection.',
            ),
          ),
        );
    } finally {
      pass.dispose();
      pin.dispose();
      confirm.dispose();
      editing = false;
      autoSync();
    }
  }

  Future<void> settings() async {
    if (syncing || editing || leaving) return;
    editing = true;
    try {
      await showDialog<void>(
        context: context,
        builder: (ctx) => StatefulBuilder(
          builder: (ctx, update) => AlertDialog(
            title: Text(tr('Workspace settings')),
            content: SizedBox(
              width: 440,
              child: SingleChildScrollView(
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    DropdownButtonFormField<ThemeMode>(
                      initialValue: appearance.value,
                      decoration: InputDecoration(labelText: tr('Appearance')),
                      items: [
                        for (final m in ThemeMode.values)
                          DropdownMenuItem(
                            value: m,
                            child: Text(
                              tr(m.name[0].toUpperCase() + m.name.substring(1)),
                            ),
                          ),
                      ],
                      onChanged: (v) async {
                        if (v != null) {
                          appearance.value = v;
                          await prefs.setString('appearance', v.name);
                          update(() {});
                        }
                      },
                    ),
                    const SizedBox(height: 16),
                    DropdownButtonFormField<String>(
                      initialValue: language.value,
                      decoration: InputDecoration(labelText: tr('Language')),
                      items: const [
                        DropdownMenuItem(value: 'en', child: Text('English')),
                        DropdownMenuItem(value: 'hi', child: Text('हिन्दी')),
                        DropdownMenuItem(value: 'mr', child: Text('मराठी')),
                      ],
                      onChanged: (v) async {
                        if (v != null) {
                          language.value = v;
                          await prefs.setString('language', v);
                          update(() {});
                        }
                      },
                    ),
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Liquid glass effects'),
                      subtitle: const Text(
                        'Turn off blur for a lighter interface.',
                      ),
                      value: glassEffects.value,
                      onChanged: (v) async {
                        glassEffects.value = v;
                        await prefs.setBool('glass_effects', v);
                        update(() {});
                      },
                    ),
                    SwitchListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Lock when leaving the app'),
                      value: privacyEnabled.value,
                      onChanged: (v) async {
                        privacyEnabled.value = v;
                        await prefs.setBool('privacy_enabled', v);
                        update(() {});
                      },
                    ),
                    const Text(
                      'Automatic lock: 5 minutes of inactivity. Device/PIN unlock can work offline. Password unlock needs internet.',
                    ),
                    const SizedBox(height: 12),
                    const Text(
                      'The local case database and document files are not encrypted by this app. Encrypted backups and securely stored sign-in tokens are separate protections.',
                    ),
                  ],
                ),
              ),
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.pop(ctx),
                child: Text(tr('Done')),
              ),
            ],
          ),
        ),
      );
    } finally {
      editing = false;
      if (mounted) setState(() {});
      autoSync();
    }
  }

  Future<void> branding() async {
    if (owner == null || editing || syncing) return;
    final k = 'branding_$owner';
    final c = TextEditingController(text: prefs.getString(k) ?? 'Adv.Sahil.OS');
    editing = true;
    try {
      final value = await showDialog<String>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Workspace branding'),
          content: TextField(
            controller: c,
            maxLength: 60,
            decoration: const InputDecoration(
              labelText: 'Chamber display name',
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Cancel'),
            ),
            FilledButton(
              onPressed: () => Navigator.pop(ctx, c.text.trim()),
              child: const Text('Save'),
            ),
          ],
        ),
      );
      if (value != null && value.isNotEmpty) {
        await prefs.setString(k, value);
        if (mounted) setState(() {});
      }
    } finally {
      c.dispose();
      editing = false;
      autoSync();
    }
  }

  Future<void> clients() async {
    if (syncing || editing || leaving) return;
    editing = true;
    try {
      await Navigator.push(
        context,
        MaterialPageRoute(builder: (_) => ClientDirectory(rows: rows)),
      );
    } finally {
      editing = false;
      autoSync();
    }
  }

  String query = '';
  String filter = 'All';
  DateTime date = DateTime.now();
  List<Map<String, Object?>> rows = [];
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    privacyLocked.addListener(unlocked);
    refresh();
    if (widget.enableAutoSync)
      poll = Timer.periodic(const Duration(seconds: 30), (_) => autoSync());
    WidgetsBinding.instance.addPostFrameCallback((_) => autoSync());
  }

  Future<void> refresh() async {
    if (!mounted || owner == null || sessionClosing) return;
    final isCurrent = currentSessionGuard();
    final database = db;
    List<Map<String, Object?>> r;
    try {
      r = await database.query(
        'matters',
        orderBy: 'next_date IS NULL, next_date, title',
      );
    } catch (_) {
      if (!mounted || !isCurrent()) return;
      setState(
        () => syncStatus = 'Could not load saved records. Reopen the app.',
      );
      return;
    }
    if (!mounted || !isCurrent()) return;
    setState(() => rows = r);
    final expected = owner;
    if (expected != null && widget.enableAutoSync)
      unawaited(
        ReminderService.instance.refresh(database, expected, prefs, isCurrent),
      );
  }

  Future<void> edit([Map<String, Object?>? row]) async {
    if (syncing || editing || leaving) return;
    editing = true;
    try {
      await Navigator.push(
        context,
        MaterialPageRoute(builder: (_) => MatterForm(row: row)),
      );
      await refresh();
    } finally {
      editing = false;
      autoSync();
    }
  }

  Future<void> detail(Map<String, Object?> row) async {
    if (syncing || editing || leaving) return;
    editing = true;
    try {
      await Navigator.push(
        context,
        MaterialPageRoute(builder: (_) => Detail(id: row['id'] as String)),
      );
      await refresh();
    } finally {
      editing = false;
      autoSync();
    }
  }

  bool syncing = false;
  ExtendedSyncEngine engine() {
    final expected = owner!;
    final generation = authGeneration;
    return ExtendedSyncEngine(
      database: db,
      ownerId: expected,
      request: request,
      isSessionCurrent: () =>
          owner == expected &&
          generation == authGeneration &&
          !sessionClosing &&
          !privacyLocked.value &&
          mounted &&
          !leaving,
    );
  }

  Future<void> reviewConflicts() async {
    if (editing || syncing || leaving || owner == null) return;
    editing = true;
    try {
      await Navigator.of(context).push(
        MaterialPageRoute(builder: (_) => ConflictReviewPage(engine: engine())),
      );
      await refresh();
    } finally {
      editing = false;
      autoSync();
    }
  }

  Future<void> cloudSync({bool automatic = false}) async {
    if (syncing ||
        editing ||
        leaving ||
        !mounted ||
        privacyLocked.value ||
        owner == null)
      return;
    setState(() {
      syncing = true;
      syncStatus = 'Synchronizing…';
    });
    String message;
    var failed = false;
    final conflicts = <String>[];
    final isCurrent = currentSessionGuard();
    try {
      final syncEngine = engine();
      await renewSession();
      final report = await syncEngine.sync(includeCore: true);
      conflicts.addAll(report.conflicts.map((c) => c.summary));
      failed = report.issues.isNotEmpty;
      message =
          '${report.uploaded} uploaded · ${report.downloaded} downloaded\n${conflicts.length} conflicts retained for review';
      if (report.issues.isNotEmpty) message += '\n${report.issues.join('\n')}';
    } catch (_) {
      failed = true;
      message =
          'Cloud connection unavailable. Changes are saved on this device and will be retried. If your session has expired, sign in again.';
    }
    if (!mounted || !isCurrent()) return;
    try {
      if (owner != null && !sessionClosing) {
        final stored = await engine().loadConflicts();
        conflicts
          ..clear()
          ..addAll(stored.map((c) => c.summary));
      }
      await refresh();
    } catch (_) {
      failed = true;
    }
    if (!mounted) return;
    setState(() {
      syncing = false;
      lastConflicts = conflicts;
      syncStatus = failed
          ? 'Saved on device · sync pending'
          : conflicts.isNotEmpty
          ? '${conflicts.length} conflicts to review'
          : 'Synced at ${TimeOfDay.now().format(context)}';
    });
    if (!automatic && mounted && !privacyLocked.value) {
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Sync report'),
          content: SingleChildScrollView(child: Text(message)),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Close'),
            ),
          ],
        ),
      );
    }
  }

  Future<void> logout() async {
    if (syncing || editing || leaving) return;
    leaving = true;
    sessionClosing = true;
    authGeneration++;
    poll?.cancel();
    // The server session can expire independently; always clear local credentials.
    try {
      await SessionStore.clear();
    } catch (_) {
      leaving = false;
      sessionClosing = false;
      if (widget.enableAutoSync) {
        poll = Timer.periodic(const Duration(seconds: 30), (_) => autoSync());
      }
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text(
              'Unable to clear saved credentials. Please retry sign out.',
            ),
          ),
        );
      return;
    }
    token = null;
    refreshToken = null;
    expiresAt = null;
    owner = null;
    privacyLocked.value = true;
    sessionChanged.value++;
    try {
      await ReminderService.instance.clear();
    } catch (_) {}
    await db.close();
    navigatorKey.currentState?.pushAndRemoveUntil(
      PageRouteBuilder<void>(
        pageBuilder: (_, _, _) => const Login(),
        transitionDuration: Duration.zero,
      ),
      (_) => false,
    );
    privacyLocked.value = false;
  }

  Future<void> importCases() async {
    if (editing || syncing || leaving) return;
    editing = true;
    try {
      await Navigator.of(
        context,
      ).push(MaterialPageRoute(builder: (_) => ImportCasesPage(database: db)));
      await refresh();
    } finally {
      editing = false;
      autoSync();
    }
  }

  Future<void> notifications() async {
    if (editing || syncing || leaving || owner == null) return;
    final expected = owner!;
    final isCurrent = currentSessionGuard();
    editing = true;
    try {
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => ReminderSettingsPage(
            database: db,
            owner: expected,
            preferences: prefs,
            isCurrent: isCurrent,
          ),
        ),
      );
    } finally {
      editing = false;
      autoSync();
    }
  }

  Future<void> exportData() async {
    if (editing || syncing || leaving) return;
    editing = true;
    try {
      final action = await showDialog<String>(
        context: context,
        builder: (ctx) => SimpleDialog(
          title: const Text('Export records'),
          children: [
            SimpleDialogOption(
              onPressed: () => Navigator.pop(ctx, 'csv'),
              child: const Text('Case register · Excel-compatible CSV'),
            ),
            SimpleDialogOption(
              onPressed: () => Navigator.pop(ctx, 'ics'),
              child: const Text('Court diary · Calendar ICS'),
            ),
            const Padding(
              padding: EdgeInsets.all(16),
              child: Text(
                'Exports contain your case data. Choose where to save them. Calendar export includes pending hearings with saved dates.',
              ),
            ),
          ],
        ),
      );
      if (action == null) return;
      final all = await db.query('matters');
      final Uint8List bytes = action == 'csv'
          ? exportCasesCsv(all)
          : exportCalendar(all);
      await saveExport(
        bytes,
        action == 'csv' ? 'Adv-Sahil-OS-cases' : 'Adv-Sahil-OS-diary',
        action,
      );
    } catch (_) {
      if (mounted)
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(
            content: Text('Export could not finish. Please retry.'),
          ),
        );
    } finally {
      editing = false;
      autoSync();
    }
  }

  Future<void> documents() async {
    if (editing || syncing || leaving || owner == null) return;
    final isCurrent = currentSessionGuard();
    final expectedOwner = owner!;
    final database = db;
    editing = true;
    try {
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => DocumentsPage(
            db: database,
            owner: expectedOwner,
            isCurrent: isCurrent,
          ),
        ),
      );
    } finally {
      editing = false;
      autoSync();
    }
  }

  Future<void> portals() async {
    if (editing || syncing || leaving || owner == null) return;
    final isCurrent = currentSessionGuard();
    final expectedOwner = owner!;
    final database = db;
    editing = true;
    try {
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => PortalPage(
            db: database,
            owner: expectedOwner,
            privacyLock: privacyLocked,
            isCurrent: isCurrent,
          ),
        ),
      );
    } finally {
      editing = false;
      autoSync();
    }
  }

  String readableDate(Object? value) {
    final d = DateTime.tryParse(value?.toString() ?? '');
    return d == null
        ? tr('Date awaited')
        : MaterialLocalizations.of(context).formatMediumDate(d);
  }

  @override
  Widget build(BuildContext context) {
    final today = day(DateTime.now());
    final active = rows.where((r) => r['status'] == 'Pending').toList();
    final filtered = rows
        .where(
          (r) =>
              r.values.join(' ').toLowerCase().contains(query.toLowerCase()) &&
              (filter == 'All' || r['status'] == filter) &&
              (courtFilter == 'All' || r['court'] == courtFilter),
        )
        .toList();
    final end = day(DateTime(date.year, date.month, date.day + diaryDays));
    final board = active.where((r) {
      final d = r['next_date'] as String?;
      return d != null && d.compareTo(day(date)) >= 0 && d.compareTo(end) < 0;
    }).toList();
    final items = tab == 2
        ? board
        : tab == 1
        ? filtered
        : active.where((r) => r['next_date'] == today).toList();
    final wide = MediaQuery.sizeOf(context).width >= 800;
    final blocked = syncing || editing || leaving;
    return Scaffold(
      appBar: AppBar(
        title: const Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('Adv.Sahil.OS', maxLines: 1, overflow: TextOverflow.ellipsis),
            Text(appVersion, style: TextStyle(fontSize: 11)),
          ],
        ),
        actions: [
          IconButton(
            tooltip: tr('Sync now'),
            onPressed: blocked ? null : () => cloudSync(),
            icon: Icon(syncing ? Icons.sync : Icons.cloud_sync_outlined),
          ),
          IconButton(
            tooltip: tr('Search workspace'),
            onPressed: blocked ? null : () => practiceCenter(initialTab: 1),
            icon: const Icon(Icons.manage_search),
          ),
          PopupMenuButton<String>(
            tooltip: tr('Workspace settings'),
            onSelected: (v) {
              switch (v) {
                case 'lock':
                  FocusManager.instance.primaryFocus?.unfocus();
                  privacyLocked.value = true;
                case 'pin':
                  configurePin();
                case 'settings':
                  settings();
                case 'branding':
                  branding();
                case 'conflicts':
                  reviewConflicts();
                case 'logout':
                  logout();
              }
            },
            itemBuilder: (_) => [
              PopupMenuItem(value: 'lock', child: Text(tr('Lock workspace'))),
              PopupMenuItem(
                value: 'pin',
                enabled: !blocked,
                child: Text(tr('Offline PIN')),
              ),
              PopupMenuItem(
                value: 'settings',
                enabled: !blocked,
                child: Text(tr('Workspace settings')),
              ),
              PopupMenuItem(
                value: 'branding',
                enabled: !blocked,
                child: Text(tr('Chamber branding')),
              ),
              PopupMenuItem(
                value: 'conflicts',
                enabled: !blocked,
                child: Text(tr('Review conflicts')),
              ),
              PopupMenuItem(
                value: 'logout',
                enabled: !blocked,
                child: Text(tr('Sign out')),
              ),
            ],
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: blocked ? null : () => edit(),
        icon: const Icon(Icons.add),
        label: Text(tr('New case')),
      ),
      bottomNavigationBar: wide
          ? null
          : NavigationBar(
              selectedIndex: tab,
              onDestinationSelected: (i) => setState(() => tab = i),
              destinations: [
                NavigationDestination(
                  icon: const Icon(Icons.home_outlined),
                  label: tr('Home'),
                ),
                NavigationDestination(
                  icon: const Icon(Icons.work_outline),
                  label: tr('Cases'),
                ),
                NavigationDestination(
                  icon: const Icon(Icons.calendar_month_outlined),
                  label: tr('Diary'),
                ),
              ],
            ),
      body: WorkspaceBackground(
        child: Row(
          children: [
            if (wide)
              NavigationRail(
                extended: MediaQuery.sizeOf(context).width >= 1100,
                selectedIndex: tab,
                onDestinationSelected: (i) => setState(() => tab = i),
                destinations: [
                  NavigationRailDestination(
                    icon: const Icon(Icons.home_outlined),
                    label: Text(tr('Home')),
                  ),
                  NavigationRailDestination(
                    icon: const Icon(Icons.work_outline),
                    label: Text(tr('Cases')),
                  ),
                  NavigationRailDestination(
                    icon: const Icon(Icons.calendar_month_outlined),
                    label: Text(tr('Diary')),
                  ),
                ],
              ),
            Expanded(
              child: CustomScrollView(
                slivers: [
                  SliverPadding(
                    padding: EdgeInsets.all(wide ? 24 : 16),
                    sliver: SliverToBoxAdapter(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          GlassPanel(
                            padding: const EdgeInsets.symmetric(
                              horizontal: 16,
                              vertical: 10,
                            ),
                            child: Row(
                              children: [
                                Icon(
                                  syncing ? Icons.sync : Icons.cloud_outlined,
                                ),
                                const SizedBox(width: 12),
                                Expanded(
                                  child: Column(
                                    crossAxisAlignment:
                                        CrossAxisAlignment.start,
                                    children: [
                                      Text(syncStatus),
                                      const Text(
                                        'Automatic sync while the app is open',
                                        style: TextStyle(fontSize: 11),
                                      ),
                                    ],
                                  ),
                                ),
                                if (lastConflicts.isNotEmpty)
                                  TextButton(
                                    onPressed: blocked ? null : reviewConflicts,
                                    child: Text(
                                      '${lastConflicts.length} conflicts',
                                    ),
                                  ),
                              ],
                            ),
                          ),
                          const SizedBox(height: 22),
                          if (tab == 0) ...[
                            Text(
                              prefs.getString('branding_$owner') ??
                                  tr('Your digital chamber'),
                              style: Theme.of(context).textTheme.headlineSmall,
                            ),
                            Text(
                              MaterialLocalizations.of(
                                context,
                              ).formatFullDate(DateTime.now()),
                              style: Theme.of(context).textTheme.bodyMedium,
                            ),
                            const SizedBox(height: 18),
                            LayoutBuilder(
                              builder: (context, box) => GridView.count(
                                shrinkWrap: true,
                                physics: const NeverScrollableScrollPhysics(),
                                crossAxisCount: box.maxWidth > 700 ? 4 : 2,
                                crossAxisSpacing: 10,
                                mainAxisSpacing: 10,
                                childAspectRatio:
                                    (box.maxWidth -
                                        (box.maxWidth > 700 ? 30 : 10)) /
                                    ((box.maxWidth > 700 ? 4 : 2) * 94),
                                children: [
                                  metric(tr('Active cases'), active.length),
                                  metric(tr('Today'), items.length),
                                  metric(
                                    tr('Date awaited'),
                                    active
                                        .where((r) => r['next_date'] == null)
                                        .length,
                                  ),
                                  metric(
                                    'Past dates',
                                    active
                                        .where(
                                          (r) =>
                                              r['next_date'] != null &&
                                              r['next_date']
                                                      .toString()
                                                      .compareTo(today) <
                                                  0,
                                        )
                                        .length,
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(height: 20),
                            LayoutBuilder(
                              builder: (context, box) => GridView.count(
                                shrinkWrap: true,
                                physics: const NeverScrollableScrollPhysics(),
                                crossAxisCount: box.maxWidth > 700 ? 4 : 2,
                                crossAxisSpacing: 10,
                                mainAxisSpacing: 10,
                                childAspectRatio:
                                    (box.maxWidth -
                                        (box.maxWidth > 700 ? 30 : 10)) /
                                    ((box.maxWidth > 700 ? 4 : 2) * 106),
                                children: [
                                  moduleTile(
                                    'Practice center',
                                    Icons.manage_search,
                                    () => practiceCenter(),
                                  ),
                                  moduleTile(
                                    'Client directory',
                                    Icons.people_outline,
                                    clients,
                                  ),
                                  moduleTile(
                                    'Drafting studio',
                                    Icons.edit_document,
                                    drafting,
                                  ),
                                  moduleTile(
                                    'Documents',
                                    Icons.folder_open_outlined,
                                    documents,
                                  ),
                                  moduleTile(
                                    'Court browser',
                                    Icons.language,
                                    portals,
                                  ),
                                  moduleTile(
                                    'Office tasks and accounts',
                                    Icons.business_center_outlined,
                                    office,
                                  ),
                                  moduleTile(
                                    'Hearing alerts',
                                    Icons.notifications_outlined,
                                    hearingAlerts,
                                  ),
                                  moduleTile(
                                    'Encrypted backup',
                                    Icons.backup_outlined,
                                    backup,
                                  ),
                                  moduleTile(
                                    'Review conflicts',
                                    Icons.compare_arrows,
                                    reviewConflicts,
                                  ),
                                  moduleTile(
                                    'Import cases',
                                    Icons.file_upload_outlined,
                                    importCases,
                                  ),
                                  moduleTile(
                                    'Export records',
                                    Icons.file_download_outlined,
                                    exportData,
                                  ),
                                  moduleTile(
                                    'Notifications',
                                    Icons.notifications_active_outlined,
                                    notifications,
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(height: 24),
                            Text(
                              tr('Today’s court board'),
                              style: Theme.of(context).textTheme.titleLarge,
                            ),
                          ],
                          if (tab == 1) ...[
                            Text(
                              tr('My cases'),
                              style: Theme.of(context).textTheme.headlineSmall,
                            ),
                            const SizedBox(height: 12),
                            TextField(
                              decoration: InputDecoration(
                                prefixIcon: const Icon(Icons.search),
                                labelText: tr('Search cases'),
                              ),
                              onChanged: (v) => setState(() => query = v),
                            ),
                            const SizedBox(height: 12),
                            Wrap(
                              spacing: 8,
                              children: [
                                for (final f in [
                                  'All',
                                  'Pending',
                                  'Disposed',
                                  'Archived',
                                ])
                                  ChoiceChip(
                                    label: Text(tr(f)),
                                    selected: filter == f,
                                    onSelected: (_) =>
                                        setState(() => filter = f),
                                  ),
                              ],
                            ),
                            const SizedBox(height: 12),
                            DropdownButtonFormField<String>(
                              initialValue:
                                  {
                                    'All',
                                    ...rows.map((r) => r['court'].toString()),
                                  }.contains(courtFilter)
                                  ? courtFilter
                                  : 'All',
                              decoration: InputDecoration(
                                labelText: tr('Court / authority'),
                              ),
                              isExpanded: true,
                              items: [
                                for (final c in {
                                  'All',
                                  ...rows.map((r) => r['court'].toString()),
                                })
                                  DropdownMenuItem(
                                    value: c,
                                    child: Text(
                                      tr(c),
                                      overflow: TextOverflow.ellipsis,
                                    ),
                                  ),
                              ],
                              onChanged: (v) =>
                                  setState(() => courtFilter = v ?? 'All'),
                            ),
                            const SizedBox(height: 12),
                            Text('${filtered.length} cases'),
                          ],
                          if (tab == 2) ...[
                            Text(
                              tr('Combined court diary'),
                              style: Theme.of(context).textTheme.headlineSmall,
                            ),
                            Wrap(
                              spacing: 8,
                              children: [
                                for (final n in [1, 7, 30])
                                  ChoiceChip(
                                    label: Text(
                                      tr(
                                        n == 1
                                            ? 'Day'
                                            : n == 7
                                            ? '7 days'
                                            : '30 days',
                                      ),
                                    ),
                                    selected: diaryDays == n,
                                    onSelected: (_) =>
                                        setState(() => diaryDays = n),
                                  ),
                              ],
                            ),
                            Row(
                              children: [
                                IconButton(
                                  tooltip: 'Previous period',
                                  onPressed: () => setState(
                                    () => date = DateTime(
                                      date.year,
                                      date.month,
                                      date.day - diaryDays,
                                    ),
                                  ),
                                  icon: const Icon(Icons.chevron_left),
                                ),
                                Expanded(
                                  child: TextButton(
                                    onPressed: () =>
                                        setState(() => date = DateTime.now()),
                                    child: Text(tr('Today')),
                                  ),
                                ),
                                IconButton(
                                  tooltip: 'Next period',
                                  onPressed: () => setState(
                                    () => date = DateTime(
                                      date.year,
                                      date.month,
                                      date.day + diaryDays,
                                    ),
                                  ),
                                  icon: const Icon(Icons.chevron_right),
                                ),
                              ],
                            ),
                            Center(
                              child: ConstrainedBox(
                                constraints: const BoxConstraints(
                                  maxWidth: 480,
                                ),
                                child: Card(
                                  child: CalendarDatePicker(
                                    key: ValueKey(day(date)),
                                    initialDate: date,
                                    firstDate: DateTime(1900),
                                    lastDate: DateTime(2200),
                                    onDateChanged: (d) =>
                                        setState(() => date = d),
                                  ),
                                ),
                              ),
                            ),
                            const SizedBox(height: 12),
                            Text(
                              '${readableDate(day(date))} · ${board.length} matters',
                            ),
                          ],
                        ],
                      ),
                    ),
                  ),
                  if (items.isEmpty)
                    SliverToBoxAdapter(
                      child: Padding(
                        padding: const EdgeInsets.all(24),
                        child: Text(
                          tab == 2
                              ? 'No hearings saved for this period.'
                              : 'No cases to display.',
                        ),
                      ),
                    ),
                  SliverPadding(
                    padding: EdgeInsets.symmetric(horizontal: wide ? 24 : 16),
                    sliver: SliverList.builder(
                      itemCount: items.length,
                      itemBuilder: (context, index) {
                        final r = items[index];
                        return Card(
                          child: ListTile(
                            contentPadding: const EdgeInsets.symmetric(
                              horizontal: 16,
                              vertical: 7,
                            ),
                            title: Text(
                              '${r['number']} — ${r['title']}',
                              maxLines: 2,
                              overflow: TextOverflow.ellipsis,
                            ),
                            subtitle: Text(
                              '${r['court']} · ${r['stage']}\n${readableDate(r['next_date'])} · ${tr(r['status'].toString())}',
                            ),
                            isThreeLine: true,
                            onTap: blocked ? null : () => detail(r),
                            trailing: IconButton(
                              tooltip: 'Edit case',
                              icon: const Icon(Icons.edit_outlined),
                              onPressed: blocked ? null : () => edit(r),
                            ),
                          ),
                        );
                      },
                    ),
                  ),
                  const SliverToBoxAdapter(child: SizedBox(height: 100)),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget moduleTile(
    String label,
    IconData icon,
    Future<void> Function() action,
  ) => Card(
    child: InkWell(
      borderRadius: BorderRadius.circular(20),
      onTap: syncing || editing || leaving ? null : action,
      child: Padding(
        padding: const EdgeInsets.all(14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, color: Theme.of(context).colorScheme.primary, size: 26),
            const Spacer(),
            Text(
              tr(label),
              maxLines: 2,
              overflow: TextOverflow.ellipsis,
              style: Theme.of(context).textTheme.labelLarge,
            ),
          ],
        ),
      ),
    ),
  );
  Future<void> backup() async {
    if (editing || syncing || leaving || owner == null) return;
    editing = true;
    try {
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => BackupPage(database: db, owner: owner!),
        ),
      );
      await refresh();
    } finally {
      editing = false;
      autoSync();
    }
  }

  Future<void> practiceCenter({int initialTab = 0}) async {
    if (editing || syncing || leaving || owner == null) return;
    final expected = owner!;
    final database = db;
    final isCurrent = currentSessionGuard();
    editing = true;
    try {
      await Navigator.of(context).push<void>(
        MaterialPageRoute(
          builder: (_) => PracticeCenterPage(
            database: database, initialTab: initialTab, isCurrent: isCurrent,
            openHit: (hit) async {
              if (!mounted || !isCurrent() || privacyLocked.value) return;
              final chamber = prefs.getString('branding_$expected') ?? 'Adv. Sahil Sayyad';
              final Widget page = switch (hit.kind) {
                PracticeKind.caseRecord || PracticeKind.hearing => Detail(id: hit.caseId ?? hit.id),
                PracticeKind.client => ClientDirectory(rows: rows),
                PracticeKind.draft => DraftPage(database: database, chamber: chamber, initialMatterId: hit.caseId),
                PracticeKind.document => DocumentsPage(db: database, owner: expected, initialMatterId: hit.caseId, isCurrent: isCurrent),
                PracticeKind.task || PracticeKind.account => OfficePage(database: database, chamber: chamber),
              };
              await Navigator.of(context).push<void>(MaterialPageRoute(builder: (_) => page));
              await refresh();
            },
          ),
        ),
      );
    } finally {
      editing = false;
      autoSync();
    }
  }

  Future<void> drafting() async {
    if (editing || syncing || leaving) return;
    editing = true;
    try {
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => DraftPage(
            database: db,
            chamber: prefs.getString('branding_$owner') ?? 'Adv. Sahil Sayyad',
          ),
        ),
      );
    } finally {
      editing = false;
      autoSync();
    }
  }

  Future<void> office() async {
    if (editing || syncing || leaving) return;
    editing = true;
    try {
      await Navigator.of(context).push(
        MaterialPageRoute(
          builder: (_) => OfficePage(
            database: db,
            chamber: prefs.getString('branding_$owner') ?? 'Adv. Sahil Sayyad',
          ),
        ),
      );
    } finally {
      editing = false;
      autoSync();
    }
  }

  Future<void> hearingAlerts() async {
    if (editing || syncing || leaving) return;
    editing = true;
    try {
      final now = DateTime.now();
      final today = day(now);
      final limit = day(DateTime(now.year, now.month, now.day + 7));
      final pending = rows.where((r) => r['status'] == 'Pending').toList();
      final dated = pending.where((r) => r['next_date'] != null).toList()
        ..sort(
          (a, b) =>
              a['next_date'].toString().compareTo(b['next_date'].toString()),
        );
      final overdue = dated
          .where((r) => r['next_date'].toString().compareTo(today) < 0)
          .toList();
      final upcoming = dated
          .where(
            (r) =>
                r['next_date'].toString().compareTo(today) >= 0 &&
                r['next_date'].toString().compareTo(limit) < 0,
          )
          .toList();
      final awaited = pending.where((r) => r['next_date'] == null).toList();
      await showDialog<void>(
        context: context,
        builder: (ctx) => AlertDialog(
          title: const Text('Hearing alerts'),
          content: SizedBox(
            width: 480,
            child: SingleChildScrollView(
              child: Column(
                mainAxisSize: MainAxisSize.min,
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  const Text(
                    'Based on saved diary dates. Verify dates with the court. No background notifications.',
                  ),
                  for (final group in <String, List<Map<String, Object?>>>{
                    'Past dates — review required': overdue,
                    'Today and next 6 days': upcoming,
                    'Date awaited': awaited,
                  }.entries) ...[
                    const SizedBox(height: 16),
                    Text(
                      '${group.key} (${group.value.length})',
                      style: Theme.of(ctx).textTheme.titleMedium,
                    ),
                    if (group.value.isEmpty) const Text('None'),
                    for (final r in group.value)
                      ListTile(
                        contentPadding: EdgeInsets.zero,
                        title: Text('${r['number']} — ${r['title']}'),
                        subtitle: Text(
                          "${r['court']} · ${r['next_date'] ?? 'Awaited'}",
                        ),
                      ),
                  ],
                ],
              ),
            ),
          ),
          actions: [
            TextButton(
              onPressed: () => Navigator.pop(ctx),
              child: const Text('Close'),
            ),
          ],
        ),
      );
    } finally {
      editing = false;
      autoSync();
    }
  }

  Widget metric(String label, int n) => Card(
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
      child: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        children: [
          Text(
            '$n',
            style: const TextStyle(fontSize: 24, fontWeight: FontWeight.bold),
          ),
          Text(label, maxLines: 1, overflow: TextOverflow.ellipsis),
        ],
      ),
    ),
  );
}

class MatterForm extends StatefulWidget {
  final Map<String, Object?>? row;
  const MatterForm({super.key, this.row});
  @override
  State<MatterForm> createState() => _MatterForm();
}

class _MatterForm extends State<MatterForm> {
  final key = GlobalKey<FormState>();
  late Map<String, TextEditingController> c;
  String? next;
  String status = 'Pending';
  bool saving = false;
  @override
  void initState() {
    super.initState();
    c = {
      for (final f in ['court', 'number', 'title', 'client', 'stage', 'notes'])
        f: TextEditingController(text: widget.row?[f]?.toString() ?? ''),
    };
    next = widget.row?['next_date'] as String?;
    status = widget.row?['status'] as String? ?? 'Pending';
  }

  @override
  void dispose() {
    for (final x in c.values) {
      x.dispose();
    }
    super.dispose();
  }

  Future<void> save() async {
    if (saving || !key.currentState!.validate()) return;
    setState(() => saving = true);
    try {
      final values = <String, Object?>{
        for (final e in c.entries) e.key: e.value.text.trim(),
        'next_date': next,
        'status': status,
      };
      if (widget.row == null) {
        await db.insert('matters', {'id': uuid.v4(), ...values});
      } else {
        await db.update(
          'matters',
          values,
          where: 'id=?',
          whereArgs: [widget.row!['id']],
        );
      }
      if (mounted) Navigator.pop(context);
    } catch (e) {
      if (mounted) {
        setState(() => saving = false);
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Save failed. Please retry.')),
        );
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.row == null ? 'New case' : 'Edit case')),
    body: Form(
      key: key,
      child: ListView(
        padding: const EdgeInsets.all(20),
        children: [
          for (final f in c.keys)
            Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: TextFormField(
                controller: c[f],
                decoration: InputDecoration(
                  labelText: {
                    'court': 'Court / authority (Civil, SDM, Tahsil, etc.)',
                    'number': 'Case number / year',
                    'title': 'Parties / case title',
                    'client': 'Client',
                    'stage': 'Current stage',
                    'notes': 'Notes',
                  }[f],
                  border: const OutlineInputBorder(),
                ),
                maxLines: f == 'notes' ? 4 : 1,
                validator: (v) =>
                    ['court', 'number', 'title', 'stage'].contains(f) &&
                        (v ?? '').trim().isEmpty
                    ? 'Required'
                    : null,
              ),
            ),
          DropdownButtonFormField<String>(
            initialValue: status,
            items: [
              'Pending',
              'Disposed',
              'Archived',
            ].map((s) => DropdownMenuItem(value: s, child: Text(s))).toList(),
            onChanged: (v) => setState(() => status = v!),
          ),
          ListTile(
            title: Text(next ?? 'Next date awaited'),
            onTap: () async {
              final d = await showDatePicker(
                context: context,
                initialDate: DateTime.tryParse(next ?? '') ?? DateTime.now(),
                firstDate: DateTime(1900),
                lastDate: DateTime(2200),
              );
              if (d != null && mounted) setState(() => next = day(d));
            },
            trailing: IconButton(
              onPressed: () => setState(() => next = null),
              icon: const Icon(Icons.clear),
            ),
          ),
          FilledButton(
            onPressed: saving ? null : save,
            child: const Text('Save case'),
          ),
        ],
      ),
    ),
  );
}

class Detail extends StatefulWidget {
  final String id;
  const Detail({super.key, required this.id});
  @override
  State<Detail> createState() => _Detail();
}

class _Detail extends State<Detail> {
  Map<String, Object?>? matter;
  List<Map<String, Object?>> history = [];
  bool loading = true;
  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    final r = await db.query('matters', where: 'id=?', whereArgs: [widget.id]);
    final h = await db.query(
      'hearings',
      where: 'matter_id=?',
      whereArgs: [widget.id],
      orderBy: 'hearing_date DESC',
    );
    if (mounted)
      setState(() {
        matter = r.isEmpty ? null : r.first;
        history = h;
        loading = false;
      });
  }

  String displayDate(Object? date) {
    final d = DateTime.tryParse(date?.toString() ?? '');
    return d == null
        ? 'Date awaited'
        : MaterialLocalizations.of(context).formatMediumDate(d);
  }

  Future<void> hearing() async {
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) =>
            HearingForm(id: widget.id, stage: matter!['stage'] as String),
      ),
    );
    await load();
  }

  Future<void> share() async {
    final m = matter!;
    final body = StringBuffer()
      ..writeln('Case: ${m['number']}')
      ..writeln('Parties: ${m['title']}')
      ..writeln('Court / authority: ${m['court']}')
      ..writeln('Status: ${m['status']}')
      ..writeln('Stage: ${m['stage']}')
      ..writeln('Next date: ${displayDate(m['next_date'])}')
      ..writeln('\nPersonal hearing diary');
    for (final h in history.take(20)) {
      body
        ..writeln('\n${displayDate(h['hearing_date'])} — ${h['stage']}')
        ..writeln(h['proceedings'])
        ..writeln('Next: ${displayDate(h['next_date'])}');
    }
    body.writeln(
      '\nPrepared from saved office records. Verify dates and orders with the court.',
    );
    await Navigator.push(
      context,
      MaterialPageRoute(
        builder: (_) => ReportPreviewPage(
          title: 'Case update · ${m['number']}',
          body: body.toString(),
          chamber: prefs.getString('branding_$owner') ?? 'Adv. Sahil Sayyad',
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('Case workspace'),
      actions: [
        if (matter != null)
          IconButton(
            tooltip: 'Review and share update',
            onPressed: share,
            icon: const Icon(Icons.ios_share),
          ),
      ],
    ),
    body: loading
        ? const Center(child: CircularProgressIndicator())
        : matter == null
        ? const Center(child: Text('Case not available on this device.'))
        : ListView(
            padding: const EdgeInsets.all(20),
            children: [
              Text(
                '${matter!['number']} — ${matter!['title']}',
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              const SizedBox(height: 14),
              Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  FilledButton.icon(
                    onPressed: hearing,
                    icon: const Icon(Icons.event_note),
                    label: const Text('Record hearing'),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => DocumentsPage(
                          db: db,
                          owner: owner!,
                          initialMatterId: widget.id,
                          isCurrent: currentSessionGuard(),
                        ),
                      ),
                    ),
                    icon: const Icon(Icons.folder_open),
                    label: const Text('Documents'),
                  ),
                  OutlinedButton.icon(
                    onPressed: () => Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => DraftPage(
                          database: db,
                          chamber:
                              prefs.getString('branding_$owner') ??
                              'Adv. Sahil Sayyad',
                          initialMatterId: widget.id,
                        ),
                      ),
                    ),
                    icon: const Icon(Icons.edit_document),
                    label: const Text('Drafts'),
                  ),
                ],
              ),
              const SizedBox(height: 14),
              for (final entry in {
                'Court / authority': 'court',
                'Client': 'client',
                'Stage': 'stage',
                'Status': 'status',
                'Next hearing': 'next_date',
                'Private notes': 'notes',
              }.entries)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(entry.key),
                  subtitle: Text(
                    entry.value == 'next_date'
                        ? displayDate(matter![entry.value])
                        : '${matter![entry.value] ?? ''}',
                  ),
                ),
              const SizedBox(height: 16),
              Text(
                'Personal Roznama',
                style: Theme.of(context).textTheme.titleLarge,
              ),
              if (history.isEmpty)
                const Padding(
                  padding: EdgeInsets.symmetric(vertical: 12),
                  child: Text('No hearing recorded yet.'),
                ),
              for (final h in history)
                Card(
                  child: ListTile(
                    title: Text(
                      '${displayDate(h['hearing_date'])} · ${h['stage']}',
                    ),
                    subtitle: Text(
                      '${h['proceedings']}\nNext: ${displayDate(h['next_date'])}',
                    ),
                  ),
                ),
            ],
          ),
  );
}

class HearingForm extends StatefulWidget {
  final String id, stage;
  const HearingForm({super.key, required this.id, required this.stage});
  @override
  State<HearingForm> createState() => _HearingForm();
}

class _HearingForm extends State<HearingForm> {
  DateTime heard = DateTime.now();
  DateTime? next;
  final notes = TextEditingController();
  late final TextEditingController stage;
  bool saving = false;
  @override
  void initState() {
    super.initState();
    stage = TextEditingController(text: widget.stage);
  }

  @override
  void dispose() {
    notes.dispose();
    stage.dispose();
    super.dispose();
  }

  Future<void> pick(bool future) async {
    final d = await showDatePicker(
      context: context,
      initialDate: future ? (next ?? heard) : heard,
      firstDate: DateTime(1900),
      lastDate: DateTime(2200),
    );
    if (d != null && mounted) setState(() => future ? next = d : heard = d);
  }

  Future<void> save() async {
    if (saving || stage.text.trim().isEmpty) return;
    if (next != null && day(next!).compareTo(day(heard)) < 0) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Next date cannot precede hearing.')),
      );
      return;
    }
    setState(() => saving = true);
    try {
      await db.transaction((t) async {
        await t.insert('hearings', {
          'id': uuid.v4(),
          'matter_id': widget.id,
          'hearing_date': day(heard),
          'proceedings': notes.text,
          'next_date': next == null ? null : day(next!),
          'stage': stage.text,
        });
        await t.update(
          'matters',
          {'next_date': next == null ? null : day(next!), 'stage': stage.text},
          where: 'id=?',
          whereArgs: [widget.id],
        );
      });
      if (mounted) Navigator.pop(context);
    } catch (e) {
      if (mounted) {
        setState(() => saving = false);
        ScaffoldMessenger.of(
          context,
        ).showSnackBar(const SnackBar(content: Text('Hearing save failed.')));
      }
    }
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Record hearing')),
    body: ListView(
      padding: const EdgeInsets.all(20),
      children: [
        ListTile(
          title: Text('Hearing: ${day(heard)}'),
          onTap: () => pick(false),
        ),
        TextField(
          controller: notes,
          maxLines: 5,
          decoration: const InputDecoration(labelText: 'Proceedings'),
        ),
        TextField(
          controller: stage,
          decoration: const InputDecoration(labelText: 'Next stage'),
        ),
        ListTile(
          title: Text(next == null ? 'Next date awaited' : day(next!)),
          onTap: () => pick(true),
          trailing: IconButton(
            onPressed: () => setState(() => next = null),
            icon: const Icon(Icons.clear),
          ),
        ),
        FilledButton(
          onPressed: saving ? null : save,
          child: const Text('Save hearing'),
        ),
      ],
    ),
  );
}

class ClientDirectory extends StatefulWidget {
  final List<Map<String, Object?>> rows;
  const ClientDirectory({super.key, required this.rows});
  @override
  State<ClientDirectory> createState() => _ClientDirectory();
}

class _ClientDirectory extends State<ClientDirectory> {
  String query = '';
  List<Map<String, Object?>> profiles = [];
  List<Map<String, Object?>> links = [];
  bool loading = true;
  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    final p = await db.query('client_profiles', orderBy: 'name');
    final l = await db.query('client_case_links');
    if (mounted)
      setState(() {
        profiles = p;
        links = l;
        loading = false;
      });
  }

  Future<void> edit([Map<String, Object?>? row]) async {
    final fields = ['name', 'phone', 'address', 'notes'];
    final c = {
      for (final f in fields)
        f: TextEditingController(text: row?[f]?.toString() ?? ''),
    };
    final result = await showDialog<Map<String, Object?>>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: Text(row == null ? 'New client' : 'Edit client'),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              for (final f in fields)
                TextField(
                  controller: c[f],
                  decoration: InputDecoration(labelText: f),
                ),
            ],
          ),
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () {
              if (c['name']!.text.trim().isEmpty) return;
              Navigator.pop(ctx, {
                for (final f in fields) f: c[f]!.text.trim(),
              });
            },
            child: const Text('Save'),
          ),
        ],
      ),
    );
    for (final x in c.values) {
      x.dispose();
    }
    if (result == null) return;
    if (row == null) {
      await db.insert('client_profiles', {'id': uuid.v4(), ...result});
    } else {
      await db.update(
        'client_profiles',
        result,
        where: 'id=?',
        whereArgs: [row['id']],
      );
    }
    await load();
  }

  Future<void> linkCase(Map<String, Object?> profile) async {
    final id = await showDialog<String>(
      context: context,
      builder: (ctx) => SimpleDialog(
        title: const Text('Select unlinked case'),
        children: [
          for (final r in widget.rows.where(
            (r) => !links.any(
              (l) => l['matter_id'] == r['id'] && l['client_id'] != null,
            ),
          ))
            SimpleDialogOption(
              onPressed: () => Navigator.pop(ctx, r['id'] as String),
              child: Text('${r['number']} — ${r['title']}'),
            ),
        ],
      ),
    );
    if (id == null) return;
    await db.insert('client_case_links', {
      'matter_id': id,
      'client_id': profile['id'],
    }, conflictAlgorithm: ConflictAlgorithm.replace);
    await load();
  }

  Future<void> unlinkCase(
    Map<String, Object?> r,
    Map<String, Object?> profile,
  ) async {
    final id = r['id'];
    if (!mounted) return;
    final yes = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Unlink case?'),
        content: Text(
          'Remove ${r['number']} from ${profile['name']}? The case, hearing history and client profile will remain.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Unlink'),
          ),
        ],
      ),
    );
    if (yes != true) return;
    await db.update(
      'client_case_links',
      {'client_id': null},
      where: 'matter_id=? AND client_id=?',
      whereArgs: [id, profile['id']],
    );
    await load();
  }

  @override
  Widget build(BuildContext context) {
    final q = query.toLowerCase();
    return Scaffold(
      appBar: AppBar(title: const Text('Client directory')),
      floatingActionButton: FloatingActionButton(
        onPressed: () => edit(),
        child: const Icon(Icons.person_add),
      ),
      body: loading
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(20),
              children: [
                const Text(
                  'Client profiles and links synchronize with your account. Existing case names are retained.',
                ),
                TextField(
                  decoration: const InputDecoration(
                    labelText: 'Search clients or cases',
                  ),
                  onChanged: (v) => setState(() => query = v),
                ),
                for (final p in profiles.where(
                  (p) => ['name', 'phone', 'address', 'notes'].any(
                    (field) => (p[field]?.toString() ?? '').toLowerCase().contains(q),
                  ) || widget.rows.any(
                    (r) => links.any(
                      (l) => l['client_id'] == p['id'] && l['matter_id'] == r['id'],
                    ) && ['number', 'title', 'court', 'client'].any(
                      (field) => (r[field]?.toString() ?? '').toLowerCase().contains(q),
                    ),
                  ),
                ))
                  Card(
                    child: ExpansionTile(
                      title: Text(p['name'].toString()),
                      subtitle: Text(p['phone'].toString()),
                      children: [
                        ListTile(
                          title: Text(p['address'].toString()),
                          subtitle: Text(p['notes'].toString()),
                        ),
                        TextButton(
                          onPressed: () => edit(p),
                          child: const Text('Edit profile'),
                        ),
                        TextButton(
                          onPressed: () => linkCase(p),
                          child: const Text('Link case'),
                        ),
                        for (final r in widget.rows.where(
                          (r) => links.any(
                            (l) =>
                                l['client_id'] == p['id'] &&
                                l['matter_id'] == r['id'],
                          ),
                        ))
                          ListTile(
                            title: Text('${r['number']} — ${r['title']}'),
                            onTap: () => Navigator.push(
                              context,
                              MaterialPageRoute(
                                builder: (_) => Detail(id: r['id'] as String),
                              ),
                            ),
                            trailing: IconButton(
                              tooltip: 'Unlink case from client',
                              icon: const Icon(Icons.link_off),
                              onPressed: () => unlinkCase(r, p),
                            ),
                          ),
                      ],
                    ),
                  ),
                const Padding(
                  padding: EdgeInsets.all(12),
                  child: Text('Unlinked existing cases'),
                ),
                for (final r in widget.rows.where(
                  (r) =>
                      !links.any(
                        (l) =>
                            l['matter_id'] == r['id'] && l['client_id'] != null,
                      ) &&
                      ('${r['client']} ${r['number']} ${r['title']}')
                          .toLowerCase()
                          .contains(q),
                ))
                  ListTile(
                    title: Text('${r['client']} — ${r['number']}'),
                    subtitle: Text(r['title'].toString()),
                    onTap: () => Navigator.push(
                      context,
                      MaterialPageRoute(
                        builder: (_) => Detail(id: r['id'] as String),
                      ),
                    ),
                  ),
              ],
            ),
    );
  }
}
