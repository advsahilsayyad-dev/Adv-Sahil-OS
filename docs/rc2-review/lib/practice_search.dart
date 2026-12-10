import 'package:sqflite/sqflite.dart';

enum PracticeKind { caseRecord, hearing, client, draft, document, task, account }

extension PracticeKindLabel on PracticeKind {
  String get label => switch (this) {
    PracticeKind.caseRecord => 'Case',
    PracticeKind.hearing => 'Hearing',
    PracticeKind.client => 'Client',
    PracticeKind.draft => 'Draft',
    PracticeKind.document => 'Document',
    PracticeKind.task => 'Task',
    PracticeKind.account => 'Account',
  };
}

class PracticeHit {
  const PracticeHit({
    required this.kind,
    required this.id,
    required this.title,
    required this.detail,
    this.caseId,
    this.due,
  });
  final PracticeKind kind;
  final String id, title, detail;
  final String? caseId, due;

  factory PracticeHit.fromRow(PracticeKind kind, Map<String, Object?> row) =>
      PracticeHit(
        kind: kind,
        id: row['record_id'] as String,
        title: row['title'] as String,
        detail: row['detail'] as String,
        caseId: row['case_id'] as String?,
        due: row['due'] as String?,
      );
}

class PracticeResults {
  const PracticeResults(this.hits, {this.truncated = false});
  final List<PracticeHit> hits;
  final bool truncated;
}

const practiceCategoryLimit = 50;
const practiceDeadlineLimit = 100;

List<String> practiceSearchTerms(String query) => query
    .trim().toLowerCase().split(RegExp(r'\s+'))
    .where((term) => term.isNotEmpty).take(8).toList(growable: false);

String practiceDate(DateTime date) =>
    '${date.year.toString().padLeft(4, '0')}-${date.month.toString().padLeft(2, '0')}-${date.day.toString().padLeft(2, '0')}';

String practiceDeadlineLabel(String? value, DateTime today) {
  if (value == null) return 'Date awaited';
  final parsed = DateTime.tryParse(value);
  if (parsed == null || practiceDate(parsed) != value) return 'Check date';
  final comparison = value.compareTo(practiceDate(today));
  return comparison < 0 ? 'Overdue' : comparison == 0 ? 'Today' : 'Upcoming';
}

// SQL fragments are fixed. User search terms are always bound parameters.
const _sources = <(PracticeKind, String)>[
  (PracticeKind.caseRecord, '''SELECT id AS record_id, id AS case_id, title,
    number || ' · ' || court || ' · ' || status || ' · ' || stage AS detail,
    next_date AS due,
    number || ' ' || title || ' ' || court || ' ' || client || ' ' ||
      stage || ' ' || status || ' ' || notes AS search_text FROM matters'''),
  (PracticeKind.hearing, '''SELECT h.id AS record_id, h.matter_id AS case_id,
    m.title AS title, m.number || ' · ' || h.hearing_date || ' · ' || h.stage AS detail,
    NULL AS due, m.number || ' ' || m.title || ' ' || h.hearing_date || ' ' ||
      h.proceedings || ' ' || h.stage AS search_text
    FROM hearings h JOIN matters m ON h.matter_id = m.id'''),
  (PracticeKind.client, '''SELECT id AS record_id, NULL AS case_id, name AS title,
    phone AS detail, NULL AS due,
    name || ' ' || phone || ' ' || address || ' ' || notes AS search_text
    FROM client_profiles'''),
  (PracticeKind.draft, '''SELECT d.id AS record_id, d.matter_id AS case_id,
    d.title, COALESCE(m.number || ' · ', '') || d.updated_at AS detail, NULL AS due,
    d.title || ' ' || d.body || ' ' || COALESCE(m.number, '') AS search_text
    FROM legal_drafts d LEFT JOIN matters m ON d.matter_id = m.id'''),
  (PracticeKind.document, '''SELECT d.id AS record_id, d.matter_id AS case_id,
    d.title, d.category || ' · ' || d.original_name AS detail, NULL AS due,
    d.title || ' ' || d.original_name || ' ' || d.category || ' ' ||
      d.notes || ' ' || COALESCE(m.number, '') AS search_text
    FROM case_documents d LEFT JOIN matters m ON d.matter_id = m.id
    WHERE d.archived = 0'''),
  (PracticeKind.task, '''SELECT id AS record_id, NULL AS case_id, title,
    CASE WHEN done = 1 THEN 'Completed' ELSE 'Pending' END AS detail,
    due, title || ' ' || due AS search_text FROM office_tasks'''),
  (PracticeKind.account, '''SELECT id AS record_id, NULL AS case_id, title,
    kind || ' · ' || entry_date AS detail, NULL AS due,
    title || ' ' || kind || ' ' || entry_date AS search_text FROM office_ledger'''),
];

Future<PracticeResults> searchPracticeRecords(DatabaseExecutor database, String query) async {
  final terms = practiceSearchTerms(query);
  if (terms.isEmpty) return const PracticeResults([]);
  final hits = <PracticeHit>[];
  var truncated = false;
  final condition = terms.map((_) => 'instr(lower(search_text), ?) > 0').join(' AND ');
  for (final (kind, source) in _sources) {
    final rows = await database.rawQuery(
      'SELECT record_id, case_id, title, detail, due FROM ($source) '
      'WHERE $condition ORDER BY title COLLATE NOCASE, record_id LIMIT ${practiceCategoryLimit + 1}',
      terms,
    );
    truncated = truncated || rows.length > practiceCategoryLimit;
    hits.addAll(rows.take(practiceCategoryLimit).map((row) => PracticeHit.fromRow(kind, row)));
  }
  return PracticeResults(List.unmodifiable(hits), truncated: truncated);
}

Future<PracticeResults> practiceDeadlines(
  DatabaseExecutor database, DateTime today, {int daysAhead = 7}
) async {
  if (daysAhead < 0 || daysAhead > 31) throw ArgumentError.value(daysAhead);
  final until = practiceDate(DateTime(today.year, today.month, today.day + daysAhead));
  final cases = await database.rawQuery(
    '''SELECT id AS record_id, id AS case_id, title,
      number || ' · ' || court || ' · ' || stage AS detail, next_date AS due
      FROM matters WHERE status = 'Pending' AND next_date IS NOT NULL
      AND next_date != '' AND next_date <= ?
      ORDER BY next_date, title, id LIMIT ${practiceDeadlineLimit + 1}''', [until],
  );
  final tasks = await database.rawQuery(
    '''SELECT id AS record_id, NULL AS case_id, title, 'Pending task' AS detail, due
      FROM office_tasks WHERE done = 0 AND due != '' AND due <= ?
      ORDER BY due, title, id LIMIT ${practiceDeadlineLimit + 1}''', [until],
  );
  final hits = [
    ...cases.take(practiceDeadlineLimit).map((row) => PracticeHit.fromRow(PracticeKind.caseRecord, row)),
    ...tasks.take(practiceDeadlineLimit).map((row) => PracticeHit.fromRow(PracticeKind.task, row)),
  ]..sort((a, b) {
      final byDate = (a.due ?? '').compareTo(b.due ?? '');
      return byDate == 0 ? a.title.compareTo(b.title) : byDate;
    });
  return PracticeResults(List.unmodifiable(hits),
    truncated: cases.length > practiceDeadlineLimit || tasks.length > practiceDeadlineLimit);
}
