"""Phase 4: connected matters and conflict screening on top of Phase 3."""
from pathlib import Path
import argparse

DART = r"""import 'package:flutter/material.dart';
import 'package:sqflite/sqflite.dart';
import 'glass_choice.dart';
import 'revenue_record.dart';
import 'ui.dart';

String normalized(String s) => s.toLowerCase().trim().replaceAll(RegExp(r'\s+'), ' ');
String phoneDigits(String s) {
  final d = s.replaceAll(RegExp(r'[^0-9]'), '');
  if (d.length == 12 && d.startsWith('91')) return d.substring(2);
  if (d.length == 11 && d.startsWith('0')) return d.substring(1);
  return d;
}
RevenueRecord matterRecord(Map<String, Object?> row) => RevenueRecord.decode(
  row['notes']?.toString() ?? '', row['status']?.toString() ?? 'Pending',
);
String matterId(Map<String, Object?> row) => row['id'].toString();
String matterLabel(Map<String, Object?> row) =>
  [row['number'], row['title'], row['court']].join(' · ');

Set<String> conflictReasons({
  required Map<String, Object?> row,
  required List<String> names,
  required String phone,
  required Map<String, String> property,
  String linkedPhone = '',
}) {
  final record = matterRecord(row);
  final oldNames = [
    row['client']?.toString() ?? '', row['title']?.toString() ?? '',
    record.fields['petitioner'] ?? '', record.fields['respondent'] ?? '',
  ].map(normalized).toList();
  final result = <String>{};
  for (final name in names.map(normalized)) {
    if (name.length < 3) continue;
    final pattern = RegExp(r'(^|[\s,;:/()\-])' + RegExp.escape(name) + r'($|[\s,;:/()\-])');
    if (oldNames.any((old) => old == name || pattern.hasMatch(old))) {
      result.add('Possible party-name match');
    }
  }
  final digits = phoneDigits(phone);
  if (digits.length >= 10 && [linkedPhone, record.fields['client_phone'] ?? '']
      .any((old) => phoneDigits(old) == digits)) result.add('Matching phone');
  final village = normalized(property['village'] ?? '');
  final gat = normalized(property['gat'] ?? '').replaceAll(' ', '');
  if (village.isNotEmpty && gat.isNotEmpty &&
      normalized(record.fields['village'] ?? '') == village &&
      normalized(record.fields['gat'] ?? '').replaceAll(' ', '') == gat) {
    final sameLocation = ['district', 'taluka'].every((key) {
      final a = normalized(property[key] ?? '');
      final b = normalized(record.fields[key] ?? '');
      return a.isEmpty || b.isEmpty || a == b;
    });
    if (sameLocation) result.add('Possible property match — village and Gat/Survey');
  }
  return result;
}

Set<String> connectedComponent(List<Map<String, Object?>> rows, String start) {
  final graph = <String, Set<String>>{for (final row in rows) matterId(row): {}};
  if (!graph.containsKey(start)) return {};
  for (final row in rows) {
    final id = matterId(row);
    for (final other in matterRecord(row).connections) {
      if (other != id && graph.containsKey(other)) {
        graph[id]!.add(other);
        graph[other]!.add(id);
      }
    }
  }
  final seen = <String>{start};
  final queue = <String>[start];
  for (var i = 0; i < queue.length; i++) {
    for (final next in graph[queue[i]]!) {
      if (seen.add(next)) queue.add(next);
    }
  }
  return seen;
}

class ConflictPreview extends StatefulWidget {
  const ConflictPreview({super.key, required this.database, required this.core,
    required this.revenue, this.excludeId});
  final Database database;
  final Map<String, TextEditingController> core, revenue;
  final String? excludeId;
  @override
  State<ConflictPreview> createState() => _ConflictPreviewState();
}
class _ConflictPreviewState extends State<ConflictPreview> {
  late final Future<List<Map<String, Object?>>> records;
  @override
  void initState() {
    super.initState();
    records = widget.database.rawQuery(
      'SELECT m.*, c.phone AS linked_phone FROM matters m '
      'LEFT JOIN client_case_links l ON l.matter_id=m.id '
      'LEFT JOIN client_profiles c ON c.id=l.client_id',
    );
  }
  @override
  Widget build(BuildContext context) => FutureBuilder<List<Map<String, Object?>>>(
    future: records,
    builder: (context, snapshot) {
      if (snapshot.hasError) return const Text('Conflict screening unavailable.');
      if (!snapshot.hasData) return const SizedBox.shrink();
      return AnimatedBuilder(
        animation: Listenable.merge([...widget.core.values, ...widget.revenue.values]),
        builder: (context, _) {
          final found = <MapEntry<Map<String, Object?>, Set<String>>>[];
          for (final row in snapshot.data!) {
            if (matterId(row) == widget.excludeId) continue;
            final reasons = conflictReasons(
              row: row,
              names: [
                widget.core['client']?.text ?? '',
                widget.core['title']?.text ?? '',
                widget.revenue['petitioner']?.text ?? '',
                widget.revenue['respondent']?.text ?? '',
              ],
              phone: widget.revenue['client_phone']?.text ?? '',
              property: widget.revenue.map((k, v) => MapEntry(k, v.text)),
              linkedPhone: row['linked_phone']?.toString() ?? '',
            );
            if (reasons.isNotEmpty) found.add(MapEntry(row, reasons));
          }
          if (found.isEmpty) return const SizedBox.shrink();
          return Semantics(
            liveRegion: true,
            child: Card(
              color: Theme.of(context).colorScheme.errorContainer,
              child: ListTile(
                leading: const Icon(Icons.warning_amber_rounded),
                title: Text('Review ' + found.length.toString() + ' possible conflict matches'),
                subtitle: const Text('Includes archived cases; not a legal determination.'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => showDialog<void>(
                  context: context,
                  builder: (ctx) => AlertDialog(
                    title: const Text('Possible conflicts'),
                    content: SizedBox(width: 480, child: ListView(shrinkWrap: true,
                      children: [
                        for (final match in found)
                          ListTile(title: Text(matterLabel(match.key)),
                            subtitle: Text(match.value.join('\n'))),
                      ],
                    )),
                    actions: [TextButton(onPressed: () => Navigator.pop(ctx),
                      child: const Text('Close'))],
                  ),
                ),
              ),
            ),
          );
        },
      );
    },
  );
}

class ConnectedMatters extends StatefulWidget {
  const ConnectedMatters({super.key, required this.database, required this.id,
    required this.openMatter});
  final Database database;
  final String id;
  final Future<void> Function(String) openMatter;
  @override
  State<ConnectedMatters> createState() => _ConnectedMattersState();
}
class _ConnectedMattersState extends State<ConnectedMatters> {
  late Future<List<Map<String, Object?>>> records;
  bool busy = false;
  @override
  void initState() {
    super.initState();
    records = widget.database.query('matters');
  }
  void refresh() {
    if (mounted) setState(() => records = widget.database.query('matters'));
  }
  Future<void> change(String other, bool remove) async {
    if (busy || other == widget.id) return;
    if (remove) {
      final confirm = await showDialog<bool>(context: context, builder: (ctx) =>
        AlertDialog(title: const Text('Remove direct connection?'),
          content: const Text('Both cases and their hearing records will be retained.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
            FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Remove')),
          ]));
      if (confirm != true || !mounted || busy) return;
    }
    setState(() => busy = true);
    try {
      await widget.database.transaction((txn) async {
        final rows = await txn.query('matters', where: 'id IN (?, ?)',
          whereArgs: [widget.id, other]);
        if (rows.length != 2) throw StateError('Matter unavailable');
        for (final row in rows) {
          final id = matterId(row);
          if (!remove && id != widget.id) continue;
          final record = matterRecord(row);
          final links = {...record.connections};
          final peer = id == widget.id ? other : widget.id;
          final changed = remove ? links.remove(peer) : links.add(peer);
          if (!changed) continue;
          await txn.update('matters', {'notes': RevenueRecord(
            notes: record.notes, fields: record.fields, lifecycle: record.lifecycle,
            connections: links,
          ).encode()}, where: 'id=?', whereArgs: [id]);
        }
      });
      refresh();
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Could not update connection. Retry.')));
    } finally {
      if (mounted) setState(() => busy = false);
    }
  }
  Future<void> timeline(List<Map<String, Object?>> rows, Set<String> group) async {
    try {
      final history = <Map<String, Object?>>[];
      // Avoid SQLite host-parameter limits for large families.
      for (final id in group) {
        history.addAll(await widget.database.query('hearings',
          where: 'matter_id=?', whereArgs: [id]));
      }
      history.sort((a,b) => b['hearing_date'].toString().compareTo(a['hearing_date'].toString()));
      if (!mounted) return;
      final titles = {for (final r in rows) matterId(r): matterLabel(r)};
      await showDialog<void>(context: context, builder: (ctx) => AlertDialog(
        title: const Text('Shared hearing timeline'),
        content: SizedBox(width: 520, child: ListView(shrinkWrap: true, children: [
          if (history.isEmpty) const Text('No hearings recorded.'),
          for (final h in history) ListTile(
            title: Text([h['hearing_date'], h['stage']].join(' · ')),
            subtitle: Text([titles[h['matter_id']], h['proceedings']].join('\n')),
          ),
        ])),
        actions: [TextButton(onPressed: () => Navigator.pop(ctx), child: const Text('Close'))],
      ));
    } catch (_) {
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Timeline unavailable.')));
    }
  }
  @override
  Widget build(BuildContext context) => FutureBuilder<List<Map<String, Object?>>>(
    future: records,
    builder: (context, snapshot) {
      if (snapshot.hasError) return const Text('Connected matters unavailable.');
      if (!snapshot.hasData) return const LinearProgressIndicator();
      final rows = snapshot.data!;
      final group = connectedComponent(rows, widget.id);
      final own = rows.where((r) => matterId(r) == widget.id).toList();
      if (own.isEmpty) return const SizedBox.shrink();
      final direct = matterRecord(own.first).connections;
      final candidates = {for (final row in rows)
        if (!group.contains(matterId(row))) matterId(row): matterLabel(row)};
      final others = rows.where((r) => group.contains(matterId(r)) &&
        matterId(r) != widget.id).toList();
      return GlassPanel(
        padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text('Connected Matters', style: Theme.of(context).textTheme.titleMedium),
          const Text('Linked proceedings across courts; not a statutory appeal hierarchy.'),
          for (final row in others)
            ListTile(
              leading: const Icon(Icons.account_tree_outlined),
              title: Text(row['number'].toString()),
              subtitle: Text(matterLabel(row)),
              onTap: busy ? null : () async {
                await widget.openMatter(matterId(row)); refresh();
              },
              trailing: direct.contains(matterId(row)) ||
                  matterRecord(row).connections.contains(widget.id)
                ? IconButton(tooltip: 'Remove direct connection', onPressed: busy
                    ? null : () => change(matterId(row), true), icon: const Icon(Icons.link_off))
                : const Icon(Icons.link),
            ),
          if (others.isEmpty) const Padding(padding: EdgeInsets.all(8),
            child: Text('No connected matters yet.')),
          OutlinedButton.icon(
            onPressed: busy || candidates.isEmpty ? null : () async {
              final selected = await showGlassChoice<String>(context,
                title: 'Link related case', options: candidates);
              if (selected != null && mounted) await change(selected, false);
            }, icon: const Icon(Icons.add_link), label: const Text('Link related case'),
          ),
          if (others.isNotEmpty)
            OutlinedButton.icon(
              onPressed: busy ? null : () => timeline(rows, group),
              icon: const Icon(Icons.history), label: const Text('Shared timeline'),
            ),
        ]),
      );
    },
  );
}
"""

TEST = """import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/revenue_record.dart';
import 'package:adv_sahil_os/connected_matters.dart';

Map<String, Object?> row(String id, Set<String> links) => {
  'id': id, 'status': 'Pending', 'client': 'Sample Party',
  'notes': RevenueRecord(notes: 'original', lifecycle: 'Active',
    fields: {'village': 'निंबाळे', 'gat': '125/2', 'district': 'A'},
    connections: links).encode(),
};

void main() {
  test('linked matters are undirected, transitive and cycle safe', () {
    final rows = [row('a', {'b'}), row('b', {'c'}), row('c', {'a'}), row('d', {})];
    expect(connectedComponent(rows, 'b'), {'a', 'b', 'c'});
    expect(connectedComponent(rows, 'd'), {'d'});
    expect(matterRecord(rows.first).notes, 'original');
  });
  test('conflicts match party, normalized phone and property, not other districts', () {
    final r = row('a', {});
    expect(conflictReasons(row: r, names: ['Sample Party'], phone: '+91 9876543210',
      linkedPhone: '9876543210', property: {'village': 'निंबाळे', 'gat': '125/2', 'district': 'A'}).length, 3);
    expect(conflictReasons(row: r, names: [], phone: '',
      property: {'village': 'निंबाळे', 'gat': '125/2', 'district': 'B'}), isEmpty);
  });
}
"""

def once(s, a, b):
    if s.count(a) != 1:
        raise SystemExit('Unexpected Phase 4 anchor: ' + a.strip()[:120])
    return s.replace(a, b, 1)

def apply(root):
    model = root / 'lib/revenue_record.dart'
    s = model.read_text(encoding='utf-8')
    s = once(s, "  'case_type': 'Case type / प्रकरणाचा प्रकार',", "  'client_phone': 'Client phone / मोबाइल',\n  'case_type': 'Case type / प्रकरणाचा प्रकार',")
    s = once(s, "    required this.lifecycle});", "    required this.lifecycle, this.connections = const {}});")
    s = once(s, "  final String lifecycle;", "  final String lifecycle;\n  final Set<String> connections;")
    s = once(s, "key != 'lifecycle' && !revenueLabels.containsKey(key)", "key != 'lifecycle' && key != 'connected_ids' && !revenueLabels.containsKey(key)")
    s = once(s, "        lifecycle: lifecycle);", """        lifecycle: lifecycle,
        connections: (raw['connected_ids'] as String? ?? '').split(',')
          .where((id) => RegExp(r'^[a-zA-Z0-9_-]{1,100}$').hasMatch(id)).toSet());""")
    s = once(s, "      if (lifecycle == 'NOC Given' || lifecycle == 'Withdrawn') 'lifecycle': lifecycle,", """      if (lifecycle == 'NOC Given' || lifecycle == 'Withdrawn') 'lifecycle': lifecycle,
      if (connections.isNotEmpty) 'connected_ids': (connections.toList()..sort()).join(','),""")
    model.write_text(s, encoding='utf-8')
    main = root / 'lib/main.dart'
    s = main.read_text(encoding='utf-8')
    s = once(s, "import 'revenue_record.dart';", "import 'revenue_record.dart';\nimport 'connected_matters.dart';")
    start = s.index('class _MatterForm extends State<MatterForm>')
    end = s.index('class Detail extends StatefulWidget', start)
    form = s[start:end]
    form = once(form, "  bool showRevenue = false;", "  bool showRevenue = false;\n  Set<String> connections = {};")
    form = once(form, "    lifecycle = record.lifecycle;", "    lifecycle = record.lifecycle;\n    connections = record.connections;")
    form = once(form, "          lifecycle: lifecycle,", "          lifecycle: lifecycle,\n          connections: connections,")
    form = once(form, "    body: Form(", """    bottomNavigationBar: SafeArea(
      top: false,
      child: ConflictPreview(database: db, core: c, revenue: revenue,
        excludeId: widget.row?['id']?.toString()),
    ),
    body: Form(""")
    form = once(form, "          GlassPanel(", """          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: TextFormField(
              controller: revenue['client_phone'],
              keyboardType: TextInputType.phone,
              maxLength: 40,
              decoration: const InputDecoration(labelText: 'Client phone / मोबाइल', counterText: ''),
            ),
          ),
          GlassPanel(""")
    form = once(form, "                  for (final entry in revenueLabels.entries)", "                  for (final entry in revenueLabels.entries)\n                    if (entry.key != 'client_phone')")
    s = s[:start] + form + s[end:]
    start = s.index('class _Detail extends State<Detail>')
    end = s.index('class HearingForm extends StatefulWidget', start)
    detail = s[start:end]
    detail = once(detail, """              const SizedBox(height: 16),
              Text(
                'Personal Roznama',""", """              const SizedBox(height: 16),
              ConnectedMatters(
                database: db, id: widget.id,
                openMatter: (id) async {
                  await Navigator.push(context, MaterialPageRoute(builder: (_) => Detail(id: id)));
                  if (mounted) await load();
                },
              ),
              const SizedBox(height: 16),
              Text(
                'Personal Roznama',""")
    s = s[:start] + detail + s[end:]
    main.write_text(s, encoding='utf-8')
    (root / 'lib/connected_matters.dart').write_text(DART, encoding='utf-8')
    (root / 'test/connected_matters_test.dart').write_text(TEST, encoding='utf-8')
    print('Phase 4 connected matters and conflict screening applied.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    apply(parser.parse_args().source)
