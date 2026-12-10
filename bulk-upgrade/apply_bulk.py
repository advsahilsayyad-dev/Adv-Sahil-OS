"""Phase 6: atomic bulk adjournment from dashboard and combined diary."""
from pathlib import Path
import argparse

DART = r"""import 'package:flutter/material.dart';
import 'package:sqflite/sqflite.dart';
import 'package:uuid/uuid.dart';
import 'glass_choice.dart';
import 'interim_relief.dart';
import 'ui.dart';

/// All selected matters must still match the reviewed snapshot. Only the
/// next hearing and stage are changed; relief, notes and links stay untouched.
Future<int> bulkAdjourn(Database database, {
  required List<Map<String, Object?>> selected,
  required String nextDate,
  required String reason,
  String? stage,
}) async {
  final cleanReason = reason.trim();
  final cleanStage = stage?.trim() ?? '';
  if (selected.isEmpty || cleanReason.isEmpty ||
      validReliefDate(nextDate) == null || cleanReason.length > 1000 ||
      cleanStage.length > 200) {
    throw ArgumentError('Select cases, a valid date and a reason.');
  }
  final ids = <String>{};
  for (final row in selected) {
    final id = row['id']?.toString() ?? '';
    final previous = row['next_date']?.toString() ?? '';
    if (id.isEmpty || !ids.add(id) || row['status'] != 'Pending' ||
        validReliefDate(previous) == null || nextDate.compareTo(previous) <= 0) {
      throw ArgumentError('Every selected active case needs a later hearing date.');
    }
  }
  return database.transaction((txn) async {
    // Validate the complete selection before writing any history.
    for (final row in selected) {
      final current = await txn.query('matters', where: 'id=?',
        whereArgs: [row['id']], limit: 1);
      if (current.length != 1 || current.single['status'] != 'Pending' ||
          current.single['next_date'] != row['next_date'] ||
          current.single['stage'] != row['stage'] ||
          current.single['court'] != row['court'] ||
          current.single['notes'] != row['notes']) {
        throw StateError('A selected case changed. Refresh and review it again.');
      }
    }
    for (final row in selected) {
      final oldDate = row['next_date'].toString();
      final nextStage = cleanStage.isEmpty ? row['stage'].toString() : cleanStage;
      await txn.insert('hearings', {
        'id': const Uuid().v4(),
        'matter_id': row['id'],
        'hearing_date': oldDate,
        'proceedings': 'Administrative diary adjournment (previous scheduled date; '
          'not an independent record of attendance). Reason: ' + cleanReason +
          '\nPrevious stage: ' + row['stage'].toString(),
        'next_date': nextDate,
        'stage': nextStage,
      });
      final updated = await txn.update('matters',
        {'next_date': nextDate, 'stage': nextStage},
        where: 'id=?', whereArgs: [row['id']]);
      if (updated != 1) throw StateError('Case update failed.');
    }
    return selected.length;
  });
}

class BulkAdjournPage extends StatefulWidget {
  const BulkAdjournPage({super.key, required this.database,
    required this.initialDate, this.initialDays = 1, this.initialCourt = 'All'});
  final Database database;
  final DateTime initialDate;
  final int initialDays;
  final String initialCourt;
  @override
  State<BulkAdjournPage> createState() => _BulkAdjournPageState();
}
class _BulkAdjournPageState extends State<BulkAdjournPage> {
  late DateTime from;
  late int days;
  late String court;
  DateTime? next;
  final selected = <String>{};
  final reason = TextEditingController();
  final stage = TextEditingController();
  List<Map<String, Object?>> rows = [];
  bool loading = true, busy = false;
  String? error;
  @override
  void initState() {
    super.initState();
    from = widget.initialDate;
    days = widget.initialDays > 0 ? widget.initialDays : 1;
    court = widget.initialCourt;
    load();
  }
  @override
  void dispose() {
    reason.dispose();
    stage.dispose();
    super.dispose();
  }
  String id(Map<String, Object?> row) => row['id'].toString();
  List<Map<String, Object?>> get visible {
    final start = reliefDay(from);
    final end = reliefDay(DateTime(from.year, from.month, from.day + days));
    return rows.where((r) {
      final d = r['next_date']?.toString() ?? '';
      return validReliefDate(d) != null && d.compareTo(start) >= 0 &&
        d.compareTo(end) < 0 && (court == 'All' || r['court'] == court);
    }).toList();
  }
  Future<void> load() async {
    if (!mounted) return;
    setState(() { loading = true; error = null; selected.clear(); });
    try {
      final result = await widget.database.query('matters',
        where: 'status=? AND next_date IS NOT NULL', whereArgs: ['Pending'],
        orderBy: 'next_date, court, number');
      if (mounted) setState(() { rows = result; loading = false; });
    } catch (_) {
      if (mounted) setState(() {
        rows = []; loading = false; error = 'Unable to load the court diary.';
      });
    }
  }
  void changePeriod(DateTime date, int count) {
    setState(() { from = date; days = count; selected.clear(); });
  }
  Future<void> pick(bool newDate) async {
    final result = await showDatePicker(context: context,
      initialDate: newDate ? (next ?? DateTime.now()) : from,
      firstDate: DateTime(1900), lastDate: DateTime(2200, 12, 31));
    if (result == null || !mounted) return;
    if (newDate) {
      setState(() => next = result);
    } else {
      changePeriod(result, 1);
    }
  }
  void message(String value) {
    if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(value)));
  }
  Future<void> save() async {
    if (busy || loading) return;
    final chosen = visible.where((r) => selected.contains(id(r))).toList();
    final newDate = next == null ? '' : reliefDay(next!);
    final why = reason.text.trim();
    final newStage = stage.text.trim();
    if (chosen.isEmpty || newDate.isEmpty || why.isEmpty ||
        chosen.any((r) => newDate.compareTo(r['next_date'].toString()) <= 0)) {
      message('Select cases, enter a reason and choose a date later than every selected date.');
      return;
    }
    setState(() => busy = true);
    try {
      final confirmed = await showDialog<bool>(context: context,
        builder: (ctx) => AlertDialog(
          title: Text('Adjourn ' + chosen.length.toString() + ' case(s)?'),
          content: SizedBox(width: 480, child: SingleChildScrollView(
            child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
              Text('New date: ' + newDate),
              Text('Stage: ' + (newStage.isEmpty ? 'Keep existing stages' : newStage)),
              Text('Reason: ' + why),
              const SizedBox(height: 12),
              for (final r in chosen)
                Padding(padding: const EdgeInsets.only(bottom: 6), child: Text(
                  [r['number'], r['court'], r['next_date']].join(' · '))),
              const Divider(),
              const Text('Previous scheduled dates will be logged in Roznama. '
                'Interim relief and bail expiry dates will NOT be extended.'),
            ]),
          )),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Confirm all')),
          ],
        ));
      if (confirmed != true || !mounted) return;
      final count = await bulkAdjourn(widget.database, selected: chosen,
        nextDate: newDate, reason: why, stage: newStage);
      if (!mounted) return;
      reason.clear(); stage.clear(); next = null;
      await load();
      message(count.toString() + ' case(s) updated. Roznama retained.');
    } catch (_) {
      message('No changes saved. Review the latest case records and retry.');
      await load();
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }
  @override
  Widget build(BuildContext context) {
    final list = visible;
    final courts = {'All': 'All courts', for (final r in rows)
      r['court'].toString(): r['court'].toString()};
    return PopScope(canPop: !busy, child: Scaffold(
      appBar: AppBar(title: const Text('Bulk Adjournment'),
        actions: [IconButton(tooltip: 'Refresh', onPressed: busy || loading ? null : load,
          icon: const Icon(Icons.refresh))]),
      body: loading ? const Center(child: CircularProgressIndicator()) :
        error != null ? Center(child: Text(error!)) :
        ListView(padding: const EdgeInsets.all(16), children: [
          GlassPanel(padding: const EdgeInsets.all(12),
            child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
              const Text('Select scheduled cases / प्रकरणे निवडा'),
              Wrap(spacing: 6, runSpacing: 4, children: [
                OutlinedButton(onPressed: busy ? null : () => changePeriod(DateTime.now(), 1),
                  child: const Text('Today')),
                OutlinedButton(onPressed: busy ? null : () {
                  final now = DateTime.now();
                  changePeriod(DateTime(now.year, now.month, now.day + 1), 1);
                }, child: const Text('Tomorrow')),
                OutlinedButton(onPressed: busy ? null : () => changePeriod(DateTime.now(), 7),
                  child: const Text('Next 7 days')),
                OutlinedButton(onPressed: busy ? null : () => pick(false),
                  child: const Text('Choose date')),
              ]),
              Text(reliefDay(from) + ' · ' + days.toString() + ' day(s)'),
              const SizedBox(height: 8),
              GlassChoiceField<String>(label: 'Court / authority', options: courts,
                value: court, onChanged: busy ? null : (value) => setState(() {
                  court = value; selected.clear();
                })),
              CheckboxListTile(
                title: Text('Select all ' + list.length.toString() + ' visible cases'),
                value: list.isNotEmpty && list.every((r) => selected.contains(id(r))),
                onChanged: busy || list.isEmpty ? null : (value) => setState(() {
                  selected.clear();
                  if (value == true) selected.addAll(list.map(id));
                }),
              ),
            ])),
          if (list.isEmpty) const Padding(padding: EdgeInsets.all(20),
            child: Text('No active scheduled cases for this selection.')),
          for (final row in list)
            Card(child: Column(children: [
              CheckboxListTile(
                value: selected.contains(id(row)),
                onChanged: busy ? null : (value) => setState(() {
                  if (value == true) { selected.add(id(row)); } else { selected.remove(id(row)); }
                }),
                title: Text([row['number'], row['title']].join(' — ')),
                subtitle: Text([row['court'], row['next_date'], row['stage']].join(' · ')),
                controlAffinity: ListTileControlAffinity.leading,
              ),
              ReliefAlerts(row: row, all: true),
            ])),
          if (selected.isNotEmpty)
            GlassPanel(padding: const EdgeInsets.all(12),
              child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
                Text('Update ' + selected.length.toString() + ' selected cases',
                  style: Theme.of(context).textTheme.titleMedium),
                ListTile(
                  title: Text(next == null ? 'Choose new hearing date' : reliefDay(next!)),
                  trailing: const Icon(Icons.calendar_month),
                  onTap: busy ? null : () => pick(true),
                ),
                TextField(controller: stage, enabled: !busy, maxLength: 200,
                  decoration: InputDecoration(labelText: 'New stage (optional)',
                    helperText: 'Leave blank to retain each case stage',
                    suffixIcon: IconButton(
                      tooltip: 'Choose stage',
                      onPressed: busy ? null : () async {
                        final value = await showGlassChoice<String>(context,
                          title: 'Next stage', options: stageSuggestions, selected: stage.text);
                        if (value != null && mounted) stage.text = value;
                      }, icon: const Icon(Icons.keyboard_arrow_down_rounded))),
                ),
                const SizedBox(height: 8),
                TextField(controller: reason, enabled: !busy, maxLength: 1000,
                  maxLines: 3, decoration: const InputDecoration(labelText: 'Adjournment reason',
                    hintText: 'Presiding officer on leave / न्यायालयीन कामकाज नाही')),
                const Text('Stay / bail / status quo dates are not changed.'),
              ])),
          const SizedBox(height: 20),
        ]),
      bottomNavigationBar: SafeArea(top: false, child: Padding(
        padding: const EdgeInsets.all(12), child: FilledButton.icon(
          onPressed: busy || loading || selected.isEmpty ? null : save,
          icon: busy ? const SizedBox(width: 18, height: 18,
            child: CircularProgressIndicator(strokeWidth: 2)) : const Icon(Icons.event_repeat),
          label: Text('Bulk Adjourn Selected (' + selected.length.toString() + ')'),
        ))),
    ));
  }
}
"""

TEST = r"""import 'package:flutter_test/flutter_test.dart';
import 'package:sqflite_common_ffi/sqflite_ffi.dart';
import 'package:adv_sahil_os/bulk_adjourn.dart';
import 'package:adv_sahil_os/revenue_record.dart';
import 'package:adv_sahil_os/interim_relief.dart';

void main() {
  setUpAll(() { sqfliteFfiInit(); });
  late Database db;
  setUp(() async {
    db = await databaseFactoryFfiNoIsolate.openDatabase(inMemoryDatabasePath);
    await db.execute('PRAGMA foreign_keys=ON');
    await db.execute('CREATE TABLE matters(id TEXT PRIMARY KEY, court TEXT NOT NULL, stage TEXT NOT NULL, next_date TEXT, status TEXT NOT NULL, notes TEXT NOT NULL)');
    await db.execute('CREATE TABLE hearings(id TEXT PRIMARY KEY, matter_id TEXT NOT NULL REFERENCES matters(id), hearing_date TEXT NOT NULL, proceedings TEXT NOT NULL, next_date TEXT, stage TEXT NOT NULL)');
    for (final id in ['a','b']) {
      await db.insert('matters', {
        'id': id, 'court': 'SDM', 'stage': id == 'a' ? 'Reply' : 'Arguments',
        'next_date': '2026-12-11', 'status': 'Pending',
        'notes': RevenueRecord(notes: 'मूळ नोंद', lifecycle: 'Active',
          fields: writeReliefs({'watch_stay': const ReliefEntry(
            mode: 'next', expiry: '2026-12-11')}), connections: {'peer'}).encode(),
      });
    }
  });
  tearDown(() async { await db.close(); });
  test('bulk update retains separate stages, old dates, relief and metadata', () async {
    final before = await db.query('matters', orderBy: 'id');
    expect(await bulkAdjourn(db, selected: before, nextDate: '2026-12-18',
      reason: 'अधिकारी रजेवर'), 2);
    final after = await db.query('matters', orderBy: 'id');
    for (var i = 0; i < after.length; i++) {
      expect(after[i]['next_date'], '2026-12-18');
      expect(after[i]['stage'], before[i]['stage']);
      expect(after[i]['notes'], before[i]['notes']);
      final record = RevenueRecord.decode(after[i]['notes'] as String, 'Pending');
      expect(readReliefs(record.fields)['watch_stay']!.expiry, '2026-12-11');
    }
    final h = await db.query('hearings');
    expect(h, hasLength(2));
    expect(h.every((r) => r['hearing_date'] == '2026-12-11'), isTrue);
    expect(h.every((r) => (r['proceedings'] as String).contains('अधिकारी रजेवर')), isTrue);
  });
  test('stale or invalid selection causes no partial changes', () async {
    final before = await db.query('matters', orderBy: 'id');
    await db.update('matters', {'status': 'Disposed'}, where: 'id=?', whereArgs: ['b']);
    await expectLater(bulkAdjourn(db, selected: before, nextDate: '2026-12-18',
      reason: 'Leave'), throwsStateError);
    expect(await db.query('hearings'), isEmpty);
    expect((await db.query('matters', where: 'id=?', whereArgs: ['a'])).single['next_date'], '2026-12-11');
    await expectLater(bulkAdjourn(db, selected: [before.first], nextDate: '2026-12-10',
      reason: 'Leave'), throwsArgumentError);
  });
  test('failure after first insert rolls back the entire transaction', () async {
    final before = await db.query('matters', orderBy: 'id');
    await db.execute("CREATE TRIGGER fail_second BEFORE INSERT ON hearings WHEN NEW.matter_id='b' BEGIN SELECT RAISE(ABORT,'test failure'); END");
    await expectLater(bulkAdjourn(db, selected: before, nextDate: '2026-12-18',
      reason: 'Leave', stage: 'Arguments'), throwsA(anything));
    expect(await db.query('hearings'), isEmpty);
    expect(await db.query('matters', orderBy: 'id'), before);
  });
}
"""

def once(s, a, b):
    if s.count(a) != 1:
        raise SystemExit('Unexpected Phase 6 anchor: ' + a.strip()[:120])
    return s.replace(a, b, 1)

def apply(root):
    main = root / 'lib/main.dart'
    s = main.read_text(encoding='utf-8')
    s = once(s, "import 'interim_relief.dart';", "import 'interim_relief.dart';\nimport 'bulk_adjourn.dart';")
    s = once(s, """                                  moduleTile(
                                    'Hearing alerts',""", """                                  moduleTile(
                                    'Bulk adjournment',
                                    Icons.event_repeat,
                                    bulkAdjournment,
                                  ),
                                  moduleTile(
                                    'Hearing alerts',""")
    s = once(s, """                                label: const Text('Tomorrow / उद्या'),
                              ),
                            ),""", """                                label: const Text('Tomorrow / उद्या'),
                              ),
                            ),
                            OutlinedButton.icon(
                              onPressed: blocked ? null : bulkAdjournment,
                              icon: const Icon(Icons.event_repeat),
                              label: const Text('Bulk Adjourn Selected'),
                            ),""")
    s = once(s, "  Future<void> backup() async {", """  Future<void> bulkAdjournment() async {
    if (editing || syncing || leaving) return;
    editing = true;
    try {
      await Navigator.of(context).push(MaterialPageRoute(
        builder: (_) => BulkAdjournPage(database: db,
          initialDate: tab == 2 ? date : DateTime.now(),
          initialDays: tab == 2 ? diaryDays : 1,
          initialCourt: tab == 2 ? diaryCourt : 'All'),
      ));
      if (mounted) await refresh();
    } finally {
      editing = false;
      if (mounted) autoSync();
    }
  }

  Future<void> backup() async {""")
    main.write_text(s, encoding='utf-8')
    (root / 'lib/bulk_adjourn.dart').write_text(DART, encoding='utf-8')
    (root / 'test/bulk_adjourn_test.dart').write_text(TEST, encoding='utf-8')
    print('Phase 6 bulk adjournment: dashboard, diary, atomic updates and tests.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    apply(parser.parse_args().source)
