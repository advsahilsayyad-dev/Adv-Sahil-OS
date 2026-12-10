import 'package:adv_sahil_os/database.dart';
import 'package:adv_sahil_os/draft_codec.dart';
import 'package:adv_sahil_os/practice_search.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';

void main() {
  late Database database;
  setUpAll(() {
    sqfliteFfiInit();
    databaseFactory = databaseFactoryFfiNoIsolate;
  });
  setUp(() async {
    database = await openWorkspaceDatabase(
      '11111111-1111-4111-8111-111111111111', path: inMemoryDatabasePath);
    Future<void> addCase(String id, String title, String status, String? date) async {
      await database.insert('matters', {
        'id': id, 'court': 'Civil Court', 'number': 'RCS $id',
        'title': title, 'client': 'Sample client', 'stage': 'Evidence',
        'next_date': date, 'status': status, 'notes': 'Private note',
      });
    }
    await addCase('1', 'Property 100% share', 'Pending', '2026-12-09');
    await addCase('2', 'Disposed case', 'Disposed', '2026-12-09');
    await addCase('3', 'Awaited case', 'Pending', null);
    await addCase('4', 'Far future', 'Pending', '2026-12-18');
    await database.insert('hearings', {
      'id': 'h1', 'matter_id': '1', 'hearing_date': '2026-12-01',
      'proceedings': 'Recorded evidence', 'next_date': '2026-12-09', 'stage': 'Evidence',
    });
    await database.insert('client_profiles', {
      'id': 'p1', 'name': 'Sample Advocate Client', 'phone': '12345',
      'address': 'Sangamner', 'notes': '',
    });
    await database.insert('legal_drafts', {
      'id': 'd1', 'title': 'Written submission', 'body': 'Boundary dispute',
      'matter_id': '1', 'updated_at': '2026-12-10T12:00:00',
    });
    await database.insert('case_documents', {
      'id': 'doc1', 'matter_id': '1', 'title': 'Registered deed',
      'original_name': 'deed.pdf', 'stored_name': 'sample.pdf', 'byte_size': 10,
      'digest': 'sample', 'category': 'Deed', 'notes': '',
      'created_at': '2026-12-10', 'updated_at': '2026-12-10', 'archived': 0,
    });
    await database.insert('case_documents', {
      'id': 'doc2', 'matter_id': '1', 'title': 'Archived deed',
      'original_name': 'old.pdf', 'stored_name': 'old.pdf', 'byte_size': 10,
      'digest': 'sample2', 'category': 'Deed', 'notes': '',
      'created_at': '2026-12-10', 'updated_at': '2026-12-10', 'archived': 1,
    });
    await database.insert('office_tasks', {
      'id': 't1', 'title': 'Prepare application', 'due': '2026-12-10', 'done': 0,
    });
    await database.insert('office_tasks', {
      'id': 't2', 'title': 'Completed application', 'due': '2026-12-09', 'done': 1,
    });
    await database.insert('office_ledger', {
      'id': 'a1', 'title': 'Professional fees', 'amount_paise': 100000,
      'kind': 'Income', 'entry_date': '2026-12-10',
    });
  });
  tearDown(() async => database.close());

  test('literal multi-field search preserves case links', () async {
    final result = await searchPracticeRecords(database, 'property evidence');
    expect(result.hits.any((hit) => hit.kind == PracticeKind.caseRecord && hit.id == '1'), isTrue);
    final literal = await searchPracticeRecords(database, '%');
    expect(literal.hits.where((hit) => hit.kind == PracticeKind.caseRecord).map((hit) => hit.id), ['1']);
    expect((await searchPracticeRecords(database, 'boundary dispute')).hits.single.caseId, '1');
    expect((await searchPracticeRecords(database, '  ')).hits, isEmpty);
  });

  test('search includes seven modules and excludes archived document metadata', () async {
    expect((await searchPracticeRecords(database, 'Sangamner')).hits.single.kind, PracticeKind.client);
    expect((await searchPracticeRecords(database, 'deed')).hits.single.id, 'doc1');
    expect((await searchPracticeRecords(database, 'recorded evidence')).hits.single.kind, PracticeKind.hearing);
    expect((await searchPracticeRecords(database, 'professional fees')).hits.single.kind, PracticeKind.account);
    expect((await searchPracticeRecords(database, 'prepare application')).hits.single.kind, PracticeKind.task);
  });

  test('deadline window excludes closed, awaited and distant future records', () async {
    final now = DateTime(2026, 12, 10);
    final result = await practiceDeadlines(database, now);
    expect(result.hits.map((hit) => hit.id), ['1', 't1']);
    expect(practiceDeadlineLabel(result.hits.first.due, now), 'Overdue');
    expect(practiceDeadlineLabel(result.hits.last.due, now), 'Today');
    expect(practiceDeadlineLabel('2026-02-30', now), 'Check date');
    expect(practiceDeadlineLabel(null, now), 'Date awaited');
  });

  test('multilingual outlines are distinct and searchable', () {
    expect(draftTemplates.length, 20);
    expect(draftTemplates.map((t) => t.title).toSet().length, 20);
    expect(filterDraftTemplates('मराठी कायदेशीर').map((t) => t.title), contains('मराठी कायदेशीर नोटीस'));
    expect(filterDraftTemplates('हिंदी लिखित').map((t) => t.title), contains('हिंदी लिखित तर्क'));
    expect(filterDraftTemplates('cheque dishonour').map((t) => t.title), contains('Cheque dishonour notice outline'));
    expect(filterDraftTemplates('no-match-zzzz'), isEmpty);
  });
}
