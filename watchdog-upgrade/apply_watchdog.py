"""Phase 5: independent interim relief deadlines, editor and board watchdog."""
from pathlib import Path
import argparse

DART = r"""import 'dart:convert';
import 'package:flutter/material.dart';
import 'glass_choice.dart';
import 'revenue_record.dart';
import 'ui.dart';

const reliefLabels = <String, String>{
  'watch_stay': 'Ad-interim Stay / अंतरिम स्थगिती',
  'watch_status_quo': 'Status Quo / जैसे थे',
  'watch_bail': 'Interim Bail / अंतरिम जामीन',
};
const reliefModes = <String, String>{
  'fixed': 'Until a specified date',
  'next': 'Granted till next date (snapshot)',
  'review': 'No fixed date / verify order',
};

String reliefDay(DateTime date) =>
    date.toIso8601String().split('T').first;

DateTime? validReliefDate(String value) {
  final d = DateTime.tryParse(value);
  if (d == null || reliefDay(d) != value || d.year < 1900 || d.year > 2200) {
    return null;
  }
  return d;
}

class ReliefEntry {
  const ReliefEntry({required this.mode, this.expiry = '', this.order = ''});
  final String mode, expiry, order;

  static ReliefEntry? decode(String? raw) {
    if (raw == null || raw.isEmpty) return null;
    try {
      final data = jsonDecode(raw);
      if (data is Map<String, dynamic> &&
          reliefModes.containsKey(data['mode']) &&
          data['expiry'] is String && data['order'] is String) {
        return ReliefEntry(mode: data['mode'] as String,
          expiry: data['expiry'] as String, order: data['order'] as String);
      }
    } on FormatException {
      // Preserve a visible warning instead of silently dismissing bad data.
    }
    return const ReliefEntry(mode: 'review', order: 'Stored relief needs verification.');
  }

  String encode() => jsonEncode({'mode': mode, 'expiry': expiry, 'order': order});

  int? daysRemaining(DateTime now) {
    final date = validReliefDate(expiry);
    if (mode == 'review' || date == null) return null;
    return DateTime.utc(date.year, date.month, date.day)
        .difference(DateTime.utc(now.year, now.month, now.day)).inDays;
  }
}

Map<String, ReliefEntry> readReliefs(Map<String, String> fields) {
  final result = <String, ReliefEntry>{};
  for (final key in reliefLabels.keys) {
    final entry = ReliefEntry.decode(fields[key]);
    if (entry != null) result[key] = entry;
  }
  return result;
}

Map<String, String> writeReliefs(Map<String, ReliefEntry> entries) => {
  for (final entry in entries.entries)
    if (reliefLabels.containsKey(entry.key)) entry.key: entry.value.encode(),
};

String reliefAction(String key, ReliefEntry entry, DateTime now) {
  final days = entry.daysRemaining(now);
  final type = key == 'watch_bail' ? 'BAIL' :
      key == 'watch_status_quo' ? 'STATUS QUO' : 'STAY';
  if (days == null) return 'VERIFY ' + type + ' ORDER';
  if (days < 0) return type + ' DATE PASSED — VERIFY ORDER';
  if (days == 0) return 'EXTEND ' + type + ' TODAY — REVIEW ORDER';
  if (days <= 3) return type + ' REVIEW IN ' + days.toString() + ' DAY(S)';
  return type + ' · Recorded expiry: ' + entry.expiry;
}

bool reliefNeedsAttention(ReliefEntry entry, DateTime now) {
  final days = entry.daysRemaining(now);
  return days == null || days <= 3;
}

RevenueRecord _record(Map<String, Object?> row) => RevenueRecord.decode(
  row['notes']?.toString() ?? '', row['status']?.toString() ?? 'Pending',
);

class ReliefEditor extends StatelessWidget {
  const ReliefEditor({super.key, required this.entries, required this.onChanged,
    required this.nextDate, this.enabled = true});
  final Map<String, ReliefEntry> entries;
  final ValueChanged<Map<String, ReliefEntry>> onChanged;
  final String? nextDate;
  final bool enabled;
  @override
  Widget build(BuildContext context) => GlassPanel(
    padding: const EdgeInsets.all(12),
    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      Text('Interim Relief Watchdog', style: Theme.of(context).textTheme.titleMedium),
      const Text('Record the exact terms of the order. Hearing changes never extend relief automatically.'),
      for (final type in reliefLabels.entries)
        ListTile(
          contentPadding: EdgeInsets.zero,
          leading: Icon(entries.containsKey(type.key)
            ? Icons.shield_outlined : Icons.add_circle_outline),
          title: Text(type.value),
          subtitle: Text(entries.containsKey(type.key)
            ? reliefAction(type.key, entries[type.key]!, DateTime.now())
            : 'Not tracked'),
          trailing: const Icon(Icons.chevron_right),
          onTap: !enabled ? null : () async {
            final result = await showDialog<ReliefEditResult>(
              context: context,
              builder: (_) => _ReliefDialog(label: type.value,
                existing: entries[type.key], nextDate: nextDate),
            );
            if (!context.mounted || result == null) return;
            final changed = {...entries};
            if (result.entry == null) {
              changed.remove(type.key);
            } else {
              changed[type.key] = result.entry!;
            }
            onChanged(changed);
          },
        ),
    ]),
  );
}

class ReliefEditResult {
  const ReliefEditResult(this.entry);
  final ReliefEntry? entry;
}

class _ReliefDialog extends StatefulWidget {
  const _ReliefDialog({required this.label, this.existing, this.nextDate});
  final String label;
  final ReliefEntry? existing;
  final String? nextDate;
  @override
  State<_ReliefDialog> createState() => _ReliefDialogState();
}
class _ReliefDialogState extends State<_ReliefDialog> {
  late String mode;
  late String expiry;
  late TextEditingController order;
  String? error;
  @override
  void initState() {
    super.initState();
    mode = widget.existing?.mode ?? 'review';
    expiry = widget.existing?.expiry ?? '';
    order = TextEditingController(text: widget.existing?.order ?? '');
  }
  @override
  void dispose() {
    order.dispose();
    super.dispose();
  }
  Future<void> pickDate() async {
    final date = await showDatePicker(context: context,
      initialDate: validReliefDate(expiry) ?? DateTime.now(),
      firstDate: DateTime(1900), lastDate: DateTime(2200, 12, 31));
    if (date != null && mounted) setState(() {
      expiry = reliefDay(date);
      error = null;
    });
  }
  void save() {
    if (mode == 'fixed' && validReliefDate(expiry) == null) {
      setState(() => error = 'Select the date specified in the order.');
      return;
    }
    Navigator.pop(context, ReliefEditResult(ReliefEntry(
      mode: mode, expiry: mode == 'review' ? '' : expiry,
      order: order.text.trim())));
  }
  Future<void> remove() async {
    final yes = await showDialog<bool>(context: context, builder: (ctx) =>
      AlertDialog(title: const Text('Stop tracking this relief?'),
        content: const Text('Confirm against the actual court order. This removes the reminder, not the legal order or hearing history.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(ctx, false), child: const Text('Cancel')),
          FilledButton(onPressed: () => Navigator.pop(ctx, true), child: const Text('Stop tracking')),
        ]));
    if (yes == true && mounted) Navigator.pop(context, const ReliefEditResult(null));
  }
  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text(widget.label),
    content: SizedBox(width: 460, child: SingleChildScrollView(
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        GlassChoiceField<String>(label: 'Order duration', options: reliefModes,
          value: mode, onChanged: (value) => setState(() {
            if (value != mode) {
              mode = value;
              expiry = value == 'next' ? (widget.nextDate ?? '') : '';
            }
            error = null;
          })),
        if (mode != 'review') ...[
          const SizedBox(height: 10),
          ListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(expiry.isEmpty ? 'Expiry date not recorded' : expiry),
            subtitle: const Text('Recorded date — independent of hearing date'),
            trailing: const Icon(Icons.calendar_month),
            onTap: pickDate,
          ),
          if (mode == 'next')
            OutlinedButton.icon(
              onPressed: validReliefDate(widget.nextDate ?? '') == null ? null :
                () => setState(() { expiry = widget.nextDate!; error = null; }),
              icon: const Icon(Icons.event_available),
              label: const Text('Use current next hearing date'),
            ),
        ],
        if (mode == 'review' || (mode == 'next' && expiry.isEmpty))
          const Padding(padding: EdgeInsets.symmetric(vertical: 8),
            child: Text('No verified expiry recorded. A review warning will remain visible.')),
        const SizedBox(height: 10),
        TextField(controller: order, maxLength: 500, maxLines: 3,
          decoration: const InputDecoration(labelText: 'Order date / reference / terms',
            hintText: 'Record the exact order and extension, if any.')),
        if (error != null) Text(error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
        const Text('A diary update or adjournment is not an extension of relief.'),
        if (widget.existing != null)
          TextButton(onPressed: remove, child: const Text('Stop tracking')),
      ]),
    )),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
      FilledButton(onPressed: save, child: const Text('Confirm order details')),
    ],
  );
}

class ReliefAlerts extends StatelessWidget {
  const ReliefAlerts({super.key, required this.row, this.all = false});
  final Map<String, Object?> row;
  final bool all;
  @override
  Widget build(BuildContext context) {
    final now = DateTime.now();
    final entries = readReliefs(_record(row).fields).entries.where(
      (entry) => all || reliefNeedsAttention(entry.value, now)).toList();
    if (entries.isEmpty) return const SizedBox.shrink();
    final scheme = Theme.of(context).colorScheme;
    return Padding(padding: const EdgeInsets.fromLTRB(12, 0, 12, 10),
      child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
        for (final item in entries)
          Padding(padding: const EdgeInsets.only(top: 5),
            child: Container(
              padding: const EdgeInsets.all(9),
              decoration: BoxDecoration(
                color: reliefNeedsAttention(item.value, now)
                  ? scheme.errorContainer : scheme.secondaryContainer,
                borderRadius: BorderRadius.circular(12),
              ),
              child: Column(crossAxisAlignment: CrossAxisAlignment.start, children: [
                Row(children: [
                  Icon(Icons.warning_amber_rounded, size: 18,
                    color: reliefNeedsAttention(item.value, now)
                      ? scheme.onErrorContainer : scheme.onSecondaryContainer),
                  const SizedBox(width: 8),
                  Expanded(child: Text(reliefAction(item.key, item.value, now),
                    style: TextStyle(fontWeight: FontWeight.w700,
                      color: reliefNeedsAttention(item.value, now)
                        ? scheme.onErrorContainer : scheme.onSecondaryContainer))),
                ]),
                if (item.value.expiry.isNotEmpty) Text('Recorded date: ' + item.value.expiry),
                if (all && item.value.order.isNotEmpty) Text(item.value.order),
              ]),
            ),
          ),
      ]),
    );
  }
}

class ReliefOverview extends StatelessWidget {
  const ReliefOverview({super.key, required this.rows, this.onOpen});
  final List<Map<String, Object?>> rows;
  final ValueChanged<Map<String, Object?>>? onOpen;
  @override
  Widget build(BuildContext context) {
    final now = DateTime.now();
    final due = rows.where((row) => readReliefs(_record(row).fields).values
      .any((entry) => reliefNeedsAttention(entry, now))).toList();
    if (due.isEmpty) return const SizedBox.shrink();
    return Padding(padding: const EdgeInsets.only(bottom: 16),
      child: GlassPanel(padding: const EdgeInsets.all(12),
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          Text('Stay / Bail Watchdog · ' + due.length.toString(),
            style: Theme.of(context).textTheme.titleLarge),
          const Text('Due, upcoming and unverified dates. Includes inactive matters if still tracked.'),
          for (final row in due.take(5)) ...[
            ListTile(
              title: Text(row['number'].toString()),
              subtitle: Text([row['court'], row['status']].join(' · ')),
              onTap: onOpen == null ? null : () => onOpen!(row),
              trailing: const Icon(Icons.chevron_right),
            ),
            ReliefAlerts(row: row),
          ],
          if (due.length > 5)
            TextButton(onPressed: () => showDialog<void>(context: context,
              builder: (ctx) => AlertDialog(
                title: const Text('All relief warnings'),
                content: SizedBox(width: 540, child: ListView(shrinkWrap: true,
                  children: [
                    for (final row in due) ...[
                      ListTile(title: Text(row['number'].toString()),
                        subtitle: Text([row['court'], row['status']].join(' · '))),
                      ReliefAlerts(row: row),
                    ],
                  ])),
                actions: [TextButton(onPressed: () => Navigator.pop(ctx),
                  child: const Text('Close'))],
              )), child: const Text('View all warnings')),
        ]),
      ),
    );
  }
}
"""

TEST = r"""import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/interim_relief.dart';
import 'package:adv_sahil_os/revenue_record.dart';

void main() {
  test('expiry is an independent calendar date, including leap day', () {
    const e = ReliefEntry(mode: 'next', expiry: '2028-02-29');
    expect(e.daysRemaining(DateTime(2028, 2, 28, 23)), 1);
    expect(e.daysRemaining(DateTime(2028, 2, 29, 23)), 0);
    expect(e.daysRemaining(DateTime(2028, 3, 1)), -1);
    expect(validReliefDate('2027-02-29'), isNull);
    expect(reliefAction('watch_stay', e, DateTime(2028, 2, 29)), contains('EXTEND STAY TODAY'));
  });
  test('unknown or corrupted dates demand review rather than disappearing', () {
    final corrupt = ReliefEntry.decode('not JSON')!;
    expect(reliefNeedsAttention(corrupt, DateTime(2026)), isTrue);
    const unknown = ReliefEntry(mode: 'next');
    expect(reliefAction('watch_bail', unknown, DateTime(2026)), contains('VERIFY BAIL'));
    const open = ReliefEntry(mode: 'review');
    expect(reliefNeedsAttention(open, DateTime(2026)), isTrue);
  });
  test('all three types round trip with revenue data, lifecycle and connected matters', () {
    final entries = {
      'watch_stay': const ReliefEntry(mode: 'next', expiry: '2026-12-20', order: 'स्थगिती आदेश'),
      'watch_bail': const ReliefEntry(mode: 'fixed', expiry: '2026-12-25'),
      'watch_status_quo': const ReliefEntry(mode: 'review'),
    };
    final record = RevenueRecord(notes: 'private notes', lifecycle: 'Active',
      fields: {'village': 'निंबाळे', ...writeReliefs(entries)}, connections: {'other'});
    final saved = RevenueRecord.decode(record.encode(), 'Pending');
    expect(saved.notes, 'private notes');
    expect(saved.fields['village'], 'निंबाळे');
    expect(saved.connections, {'other'});
    expect(readReliefs(saved.fields)['watch_stay']!.order, 'स्थगिती आदेश');
    expect(readReliefs(saved.fields).length, 3);
    // Updating the diary's next date does not enter the relief calculation.
    final changedDiaryDate = DateTime(2027, 1, 12);
    expect(readReliefs(saved.fields)['watch_stay']!.daysRemaining(changedDiaryDate), -23);
  });
}
"""

def once(s, a, b):
    count = s.count(a)
    if count != 1:
        raise SystemExit('Unexpected Phase 5 anchor (' + str(count) + '): ' + a.strip()[:120])
    return s.replace(a, b, 1)

def apply(root):
    model = root / 'lib/revenue_record.dart'
    s = model.read_text(encoding='utf-8')
    s = once(s, "const revenueLabels = <String, String>{", """const revenueLabels = <String, String>{
  'watch_stay': 'Ad-interim Stay',
  'watch_status_quo': 'Status Quo',
  'watch_bail': 'Interim Bail',""")
    model.write_text(s, encoding='utf-8')

    main = root / 'lib/main.dart'
    s = main.read_text(encoding='utf-8')
    s = once(s, "import 'connected_matters.dart';", "import 'connected_matters.dart';\nimport 'interim_relief.dart';")
    start = s.index('class _MatterForm extends State<MatterForm>')
    end = s.index('class Detail extends StatefulWidget', start)
    form = s[start:end]
    form = once(form, "  Set<String> connections = {};", "  Set<String> connections = {};\n  Map<String, ReliefEntry> reliefs = {};")
    form = once(form, "    connections = record.connections;", "    connections = record.connections;\n    reliefs = readReliefs(record.fields);")
    form = once(form, "    revenue = {for (final field in revenueLabels.keys)", "    revenue = {for (final field in revenueLabels.keys)\n      if (!reliefLabels.containsKey(field))")
    form = once(form, "showRevenue = isRevenueAuthority(c['court']!.text) || record.fields.isNotEmpty;", "showRevenue = isRevenueAuthority(c['court']!.text) ||\n      record.fields.keys.any((key) => !reliefLabels.containsKey(key) && key != 'client_phone');")
    form = once(form, "          fields: {for (final entry in revenue.entries) entry.key: entry.value.text},", """          fields: {
            for (final entry in revenue.entries) entry.key: entry.value.text,
            ...writeReliefs(reliefs),
          },""")
    form = once(form, "                    if (entry.key != 'client_phone')", "                    if (entry.key != 'client_phone' && !reliefLabels.containsKey(entry.key))")
    form = once(form, "          FilledButton(\n            onPressed: saving ? null : save,", """          const SizedBox(height: 12),
          ReliefEditor(entries: reliefs, nextDate: next, enabled: !saving,
            onChanged: (value) => setState(() => reliefs = value)),
          const SizedBox(height: 12),
          FilledButton(
            onPressed: saving ? null : save,""")
    s = s[:start] + form + s[end:]

    start = s.index('class _Detail extends State<Detail>')
    end = s.index('class HearingForm extends StatefulWidget', start)
    detail = s[start:end]
    detail = once(detail, "                    if (record.fields.isNotEmpty)", "                    if (record.fields.keys.any((key) => !reliefLabels.containsKey(key)))")
    detail = once(detail, "                              if ((record.fields[field.key] ?? '').isNotEmpty)", "                              if (!reliefLabels.containsKey(field.key) && (record.fields[field.key] ?? '').isNotEmpty)")
    detail = once(detail, "              ConnectedMatters(", """              ReliefAlerts(row: matter!, all: true),
              OutlinedButton.icon(
                onPressed: () async {
                  await Navigator.push(context, MaterialPageRoute(
                    builder: (_) => MatterForm(row: matter!)));
                  if (mounted) await load();
                },
                icon: const Icon(Icons.shield_outlined),
                label: const Text('Edit interim relief / order details'),
              ),
              const SizedBox(height: 16),
              ConnectedMatters(""")
    s = s[:start] + detail + s[end:]

    s = once(s, """                            const SizedBox(height: 18),
                            LayoutBuilder(""", """                            const SizedBox(height: 18),
                            ReliefOverview(rows: rows, onOpen: blocked ? null : (row) {
                              detail(row);
                            }),
                            LayoutBuilder(""")
    s = once(s, """                        final r = items[index];
                        return Card(
                          child: ListTile(""", """                        final r = items[index];
                        return Card(
                          child: Column(
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              ListTile(""")
    s = once(s, """                              onPressed: blocked ? null : () => edit(r),
                            ),
                          ),
                        );""", """                              onPressed: blocked ? null : () => edit(r),
                            ),
                              ),
                              ReliefAlerts(row: r, all: true),
                            ],
                          ),
                        );""")
    main.write_text(s, encoding='utf-8')
    (root / 'lib/interim_relief.dart').write_text(DART, encoding='utf-8')
    (root / 'test/interim_relief_test.dart').write_text(TEST, encoding='utf-8')
    print('Phase 5 watchdog: independent relief dates and alerts applied.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    apply(parser.parse_args().source)
