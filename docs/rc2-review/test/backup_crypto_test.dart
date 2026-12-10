import 'dart:convert';
import 'dart:typed_data';

import 'package:adv_sahil_os/backup.dart';
import 'package:adv_sahil_os/backup_codec.dart';
import 'package:flutter_test/flutter_test.dart';

import 'backup_fixtures.dart';

Map<String, Object?> verificationFixture({bool invalidDigest = false}) {
  final fixture = backupFixture(schema: 7);
  fixtureRows(fixture, 'case_documents').add({
    'id': backupDocumentId,
    'matter_id': backupCaseId,
    'title': 'Sample document',
    'original_name': 'sample.pdf',
    'stored_name': '$backupDocumentId.pdf',
    'byte_size': 3,
    'digest': invalidDigest
        ? '0000000000000000000000000000000000000000000000000000000000000000'
        : 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad',
    'category': 'Other',
    'notes': '',
    'created_at': '2026-12-10T00:00:00.000Z',
    'updated_at': '2026-12-10T00:00:00.000Z',
    'archived': 0,
  });
  fixture['document_contents'] = {backupDocumentId: 'YWJj'};
  return fixture;
}

void main() {
  test('read-only backup verification checks schema, owner and document bytes',
      () async {
    final bytes = await encodeEncryptedBackup(
      verificationFixture(), backupPassphrase,
    );
    final result = await verifyBackup(
      backupOwner, backupPassphrase, bytes, targetSchema: 7,
    );
    expect(result, {'schema': 7, 'records': 8, 'documents': 1});
    await expectLater(
      verifyBackup(backupOwner, backupPassphrase, bytes, targetSchema: 6),
      throwsFormatException,
    );
    await expectLater(
      verifyBackup(backupClientId, backupPassphrase, bytes, targetSchema: 7),
      throwsFormatException,
    );
  }, timeout: const Timeout(Duration(minutes: 2)));

  test('read-only verification rejects authenticated but damaged documents',
      () async {
    final bytes = await encodeEncryptedBackup(
      verificationFixture(invalidDigest: true), backupPassphrase,
    );
    await expectLater(
      verifyBackup(backupOwner, backupPassphrase, bytes, targetSchema: 7),
      throwsFormatException,
    );
  }, timeout: const Timeout(Duration(minutes: 2)));

  test(
    'AES-GCM backup round-trips unicode and rejects tampering or wrong passphrase',
    () async {
      final input = backupFixture();
      final encrypted = await encodeEncryptedBackup(input, backupPassphrase);
      expect(await decodeEncryptedBackup(encrypted, backupPassphrase), input);
      final envelope =
          jsonDecode(utf8.decode(encrypted)) as Map<String, dynamic>;
      final ciphertext = base64Decode(envelope['ciphertext'] as String);
      ciphertext[0] ^= 1;
      envelope['ciphertext'] = base64Encode(ciphertext);
      final changed = Uint8List.fromList(utf8.encode(jsonEncode(envelope)));
      await expectLater(
        decodeEncryptedBackup(changed, backupPassphrase),
        throwsA(anything),
      );
      await expectLater(
        decodeEncryptedBackup(encrypted, 'Another incorrect long passphrase'),
        throwsA(anything),
      );
    },
    timeout: const Timeout(Duration(minutes: 2)),
  );

  test(
    'encryption enforces passphrase length and rejects malformed envelopes',
    () async {
      await expectLater(
        encodeEncryptedBackup(backupFixture(), 'short'),
        throwsFormatException,
      );
      await expectLater(
        decodeEncryptedBackup(
          Uint8List.fromList(utf8.encode('{"format":"adv-backup-1"}')),
          backupPassphrase,
        ),
        throwsFormatException,
      );
    },
  );
}
