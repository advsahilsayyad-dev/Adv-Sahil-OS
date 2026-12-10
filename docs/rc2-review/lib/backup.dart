import 'dart:convert';
import 'dart:io';
import 'dart:typed_data';

import 'package:cryptography/cryptography.dart';
import 'package:file_picker/file_picker.dart';
import 'package:flutter/material.dart';
import 'package:path/path.dart' as p;
import 'package:sqflite/sqflite.dart';

import 'backup_codec.dart';
import 'backup_validation.dart';
import 'document_store.dart';

export 'backup_validation.dart' show backupTables;

Future<String> _digest(List<int> bytes) async => (await Sha256().hash(
  bytes,
)).bytes.map((b) => b.toRadixString(16).padLeft(2, '0')).join();

Future<Uint8List> encryptedBackup(
  Database database,
  String owner,
  String password, {
  Directory? documentDirectory,
}) async {
  final schema = await database.getVersion();
  final snapshot = await database.transaction((txn) async {
    if (schema != 6 && schema != 7) {
      throw const FormatException(
        'This database version needs a newer backup exporter.',
      );
    }
    final tables = <String, Object?>{};
    for (final table in schema == 6 ? legacyBackupTables : backupTables) {
      if (table == 'sync_base') {
        tables[table] = <Object?>[];
      } else {
        tables[table] = await txn.query(table);
      }
    }
    return <String, Object?>{
      'schema': schema,
      'owner': owner,
      'created': DateTime.now().toUtc().toIso8601String(),
      'tables': tables,
    };
  });
  if (snapshot['schema'] == 7) {
    final tables = snapshot['tables'] as Map<String, Object?>;
    final documents = tables['case_documents'] as List<Map<String, Object?>>;
    final contents = <String, String>{};
    var total = 0;
    for (final document in documents) {
      final name = document['stored_name'] as String;
      final file = documentDirectory == null
          ? await DocumentStore.resolveStoredFile(owner, name)
          : File(p.join(documentDirectory.path, name));
      final bytes = await file.readAsBytes();
      total += bytes.length;
      if (total > maximumBackupBytes) {
        throw const FormatException(
          'Documents exceed the backup size limit. Export the documents separately.',
        );
      }
      if (bytes.length != document['byte_size'] ||
          await _digest(bytes) != document['digest']) {
        throw const FormatException(
          'A managed document is missing or changed. Check your documents before export.',
        );
      }
      contents[document['id'] as String] = base64Encode(bytes);
    }
    snapshot['document_contents'] = contents;
  }
  validateBackupSnapshot(snapshot, owner);
  return encodeEncryptedBackup(snapshot, password);
}

/// Read-only recovery preflight. Authenticates the encrypted file, checks its
/// account and supported schema, and verifies every managed document digest.
/// No database transaction, document staging or cloud synchronization occurs.
Future<Map<String, int>> verifyBackup(
  String owner,
  String password,
  Uint8List bytes, {
  required int targetSchema,
}) async {
  final decoded = await decodeEncryptedBackup(bytes, password);
  final snapshot = validateBackupSnapshot(decoded, owner);
  if (targetSchema < snapshot.schema ||
      (targetSchema != 6 && targetSchema != 7)) {
    throw const FormatException(
      'Update the application before restoring this backup.',
    );
  }
  final documents = snapshot.tables['case_documents']!;
  for (final row in documents) {
    final clear = base64Decode(
      snapshot.documentContents[row['id'] as String]!,
    );
    if (clear.length != row['byte_size'] ||
        await _digest(clear) != row['digest']) {
      throw const FormatException(
        'Document contents do not match the backup manifest.',
      );
    }
  }
  return {
    'schema': snapshot.schema,
    'records': snapshot.tables.values.fold<int>(
      0, (count, rows) => count + rows.length,
    ),
    'documents': documents.length,
  };
}

/// Additive, all-or-nothing record restore. New children of a conflicting local
/// parent are withheld instead of attaching old records to a changed case.
/// Existing sync baselines and conflict decisions are deliberately retained.
Future<Map<String, int>> restoreBackup(
  Database db,
  String owner,
  String password,
  Uint8List bytes, {
  Directory? documentDirectory,
}) async {
  final targetSchema = await db.getVersion();
  final decoded = await decodeEncryptedBackup(bytes, password);
  final snapshot = validateBackupSnapshot(decoded, owner);
  if (targetSchema < snapshot.schema ||
      (targetSchema != 6 && targetSchema != 7)) {
    throw const FormatException(
      'Update the application before restoring this backup.',
    );
  }
  final documents = snapshot.tables['case_documents']!;
  Directory? staging;
  Directory? documentRoot;
  final staged = <String, File>{};
  final created = <File>[];
  try {
    if (documents.isNotEmpty) {
      documentRoot =
          documentDirectory ?? await DocumentStore.directoryForOwner(owner);
      await documentRoot.create(recursive: true);
      staging = await documentRoot.createTemp('.restore-');
      // Authenticate every document before any database writes. filenames are
      // validated by the snapshot parser, and digests are checked here.
      for (final row in documents) {
        final id = row['id'] as String;
        final clear = base64Decode(snapshot.documentContents[id]!);
        if (clear.length != row['byte_size'] ||
            await _digest(clear) != row['digest']) {
          throw const FormatException(
            'Document contents do not match the backup manifest.',
          );
        }
        final file = File(p.join(staging.path, row['stored_name'] as String));
        await file.writeAsBytes(clear, flush: true);
        staged[id] = file;
      }
    }
    return await db.transaction((txn) async {
      var inserted = 0, skipped = 0, conflicts = 0, repaired = 0;
      final blockedMatters = <Object?>{}, blockedClients = <Object?>{};
      for (final table in backupTables.where((t) => t != 'sync_base')) {
        final rows = snapshot.tables[table] ?? const <Map<String, Object?>>[];
        final key = table == 'client_case_links' ? 'matter_id' : 'id';
        for (final source in rows) {
          final row = Map<String, Object?>.of(source);
          if (table == 'legal_drafts' &&
              targetSchema >= 7 &&
              !row.containsKey('rich_json'))
            row['rich_json'] = '';
          if ((table != 'matters' &&
                  blockedMatters.contains(row['matter_id'])) ||
              (table == 'client_case_links' &&
                  blockedClients.contains(row['client_id']))) {
            skipped++;
            conflicts++;
            continue;
          }
          final found = await txn.query(
            table,
            where: '$key = ?',
            whereArgs: [row[key]],
            limit: 1,
          );
          final same =
              found.isNotEmpty &&
              row.entries.every((e) => found.first[e.key] == e.value);
          if (found.isNotEmpty && !same) {
            if (table == 'matters') blockedMatters.add(row[key]);
            if (table == 'client_profiles') blockedClients.add(row[key]);
            skipped++;
            conflicts++;
            continue;
          }
          if (table == 'case_documents') {
            final target = File(
              p.join(documentRoot!.path, row['stored_name'] as String),
            );
            final type = await FileSystemEntity.type(
              target.path,
              followLinks: false,
            );
            if (type == FileSystemEntityType.notFound) {
              await staged[row[key]]!.rename(target.path);
              created.add(target);
              if (found.isNotEmpty) repaired++;
            } else if (type != FileSystemEntityType.file ||
                await target.length() != row['byte_size'] ||
                await _digest(await target.readAsBytes()) != row['digest']) {
              throw const FormatException(
                'An existing document has different contents. Restore was cancelled.',
              );
            }
          }
          if (found.isNotEmpty) {
            skipped++;
          } else {
            await txn.insert(
              table,
              row,
              conflictAlgorithm: ConflictAlgorithm.abort,
            );
            inserted++;
          }
        }
      }
      final broken = await txn.rawQuery('PRAGMA foreign_key_check');
      if (broken.isNotEmpty)
        throw const FormatException(
          'Restore failed the record relationship check.',
        );
      return {
        'inserted': inserted,
        'skipped': skipped,
        'conflicts': conflicts,
        'repaired': repaired,
      };
    });
  } catch (_) {
    // If a transaction fails, remove only files created by this attempt.
    // Previously existing document bytes are never overwritten or deleted.
    for (final file in created) {
      try {
        if (await file.exists()) await file.delete();
      } catch (_) {
        /* A failed cleanup must not hide the database error. */
      }
    }
    rethrow;
  } finally {
    if (staging != null) {
      try {
        if (await staging.exists()) await staging.delete(recursive: true);
      } catch (_) {
        /* Staging cleanup cannot turn a committed restore into a failure. */
      }
    }
  }
}

class BackupPage extends StatefulWidget {
  final Database database;
  final String owner;
  const BackupPage({super.key, required this.database, required this.owner});
  @override
  State<BackupPage> createState() => _BackupPageState();
}

class _BackupPageState extends State<BackupPage> {
  final password = TextEditingController(), confirm = TextEditingController();
  bool busy = false;
  bool asking = false;
  String status = '';
  @override
  void dispose() {
    password.dispose();
    confirm.dispose();
    super.dispose();
  }

  Future<void> export() async {
    if (busy || asking) return;
    if (password.text.length < 12 ||
        password.text.length > 1024 ||
        password.text != confirm.text) {
      setState(
        () => status = 'Enter matching passphrases of 12 to 1024 characters.',
      );
      return;
    }
    final secret = password.text;
    FocusScope.of(context).unfocus();
    setState(() {
      busy = true;
      status = 'Preparing and encrypting your records and documents…';
    });
    try {
      final bytes = await encryptedBackup(
        widget.database,
        widget.owner,
        secret,
      );
      final path = await FilePicker.platform.saveFile(
        dialogTitle: 'Save encrypted backup',
        fileName:
            'adv-sahil-${DateTime.now().toIso8601String().substring(0, 10)}.advbackup',
        bytes: bytes,
      );
      if (path != null &&
          (Platform.isWindows || Platform.isLinux || Platform.isMacOS)) {
        await File(path).writeAsBytes(bytes, flush: true);
      }
      if (mounted)
        setState(
          () => status = path == null
              ? 'Export cancelled.'
              : 'Encrypted backup exported. Keep its passphrase in a separate safe place.',
        );
    } catch (error) {
      if (mounted)
        setState(
          () => status = error is FormatException
              ? error.message
              : 'Backup export failed. Check that your managed documents are available and the destination is writable.',
        );
    } finally {
      if (mounted) {
        password.clear();
        confirm.clear();
        setState(() => busy = false);
      }
    }
  }

  Future<void> verify() async {
    if (busy || asking) return;
    if (password.text.isEmpty) {
      setState(
        () => status = 'Enter the passphrase used to create this backup.',
      );
      return;
    }
    final secret = password.text;
    FocusScope.of(context).unfocus();
    setState(() {
      busy = true;
      status = 'Selecting a backup to verify without restoring…';
    });
    try {
      final picked = await FilePicker.platform.pickFiles(
        type: FileType.custom,
        allowedExtensions: ['advbackup'],
        withData: false,
      );
      if (picked == null) {
        if (mounted) setState(() => status = 'Verification cancelled.');
        return;
      }
      final path = picked.files.single.path;
      if (path == null) {
        throw const FormatException('The selected file is unavailable.');
      }
      final file = File(path);
      if (await file.length() > maximumBackupBytes) {
        throw const FormatException('Choose a backup of at most 50 MB.');
      }
      if (mounted) {
        setState(() => status = 'Checking account, records and documents…');
      }
      final result = await verifyBackup(
        widget.owner,
        secret,
        await file.readAsBytes(),
        targetSchema: await widget.database.getVersion(),
      );
      if (mounted) {
        setState(
          () => status =
              'Backup verified: schema ${result['schema']}, '
              '${result['records']} records including '
              '${result['documents']} managed documents. '
              'No records or documents were imported. '
              'This is a file-integrity check, not a completed restore test.',
        );
      }
    } catch (_) {
      if (mounted) {
        setState(
          () => status =
              'Verification failed. Check the passphrase, account, application version and backup file. No records or documents were imported.',
        );
      }
    } finally {
      if (mounted) {
        password.clear();
        confirm.clear();
        setState(() => busy = false);
      }
    }
  }

  Future<void> restore() async {
    if (busy || asking) return;
    if (password.text.isEmpty) {
      setState(
        () => status = 'Enter the passphrase used to create this backup.',
      );
      return;
    }
    asking = true;
    final accepted = await showDialog<bool>(
      context: context,
      builder: (ctx) => AlertDialog(
        title: const Text('Restore missing records'),
        content: const Text(
          'Existing records remain unchanged. If a case or client differs, its dependent backup records are also withheld. Restored records may synchronize to the cloud. Document files are checked before import.',
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(ctx, false),
            child: const Text('Cancel'),
          ),
          FilledButton(
            onPressed: () => Navigator.pop(ctx, true),
            child: const Text('Restore'),
          ),
        ],
      ),
    );
    asking = false;
    if (accepted != true || !mounted) return;
    final secret = password.text;
    FocusScope.of(context).unfocus();
    setState(() {
      busy = true;
      status = 'Selecting backup…';
    });
    try {
      final picked = await FilePicker.platform.pickFiles(
        type: FileType.custom,
        allowedExtensions: ['advbackup'],
        withData: false,
      );
      if (picked == null) {
        if (mounted) setState(() => status = 'Restore cancelled.');
        return;
      }
      final path = picked.files.single.path;
      if (path == null)
        throw const FormatException('The selected file is unavailable.');
      final file = File(path);
      if (await file.length() > maximumBackupBytes) {
        throw const FormatException('Choose a backup of at most 50 MB.');
      }
      if (mounted)
        setState(
          () =>
              status = 'Decrypting, validating and restoring missing records…',
        );
      final result = await restoreBackup(
        widget.database,
        widget.owner,
        secret,
        await file.readAsBytes(),
      );
      if (mounted)
        setState(
          () => status =
              'Restored ${result['inserted']} records; retained ${result['skipped']} existing or withheld records. '
              '${result['conflicts']} records differed or depended on a differing parent. '
              'Recovered ${result['repaired']} missing document files.',
        );
    } catch (_) {
      if (mounted)
        setState(
          () => status =
              'Restore failed. Check the backup passphrase, account and file. No partial database import was committed. Existing documents were retained.',
        );
    } finally {
      if (mounted) {
        password.clear();
        confirm.clear();
        setState(() => busy = false);
      }
    }
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !busy,
    child: Scaffold(
      appBar: AppBar(title: const Text('Encrypted backup')),
      body: ListView(
        padding: const EdgeInsets.all(24),
        children: [
          const Text(
            'Save your local records and managed documents in one encrypted file (up to 50 MB). An older version 6 backup can also be restored. The live database is not encrypted by this feature.',
          ),
          const SizedBox(height: 16),
          TextField(
            controller: password,
            enabled: !busy,
            obscureText: true,
            enableSuggestions: false,
            autocorrect: false,
            decoration: const InputDecoration(labelText: 'Backup passphrase'),
          ),
          TextField(
            controller: confirm,
            enabled: !busy,
            obscureText: true,
            enableSuggestions: false,
            autocorrect: false,
            decoration: const InputDecoration(
              labelText: 'Confirm passphrase (export only)',
            ),
          ),
          const SizedBox(height: 16),
          if (busy) const LinearProgressIndicator(),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: busy ? null : export,
            child: const Text('Export encrypted backup'),
          ),
          OutlinedButton(
            onPressed: busy ? null : verify,
            child: const Text('Verify backup without restoring'),
          ),
          OutlinedButton(
            onPressed: busy ? null : restore,
            child: const Text('Restore missing records'),
          ),
          const SizedBox(height: 12),
          Text(status),
        ],
      ),
    ),
  );
}
