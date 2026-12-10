"""Add structured revenue details to RC1 without changing its sync schema."""
from pathlib import Path
import argparse

MODEL = """import 'dart:convert';

const revenueLabels = <String, String>{
  'case_type': 'Case type / प्रकरणाचा प्रकार',
  'taluka': 'Taluka / तालुका',
  'district': 'District / जिल्हा',
  'village': 'Village / मौजे',
  'gat': 'Gat / Survey / Hissa No. / गट क्रमांक',
  'mutation': 'Mutation entry / फेरफार क्रमांक',
  'petitioner': 'Applicant / Appellant / अर्जदार',
  'respondent': 'Respondent / जाब देणार',
  'opposite_advocate': 'Opposite advocate / विरुद्ध पक्षाचे वकील',
  'provision': 'Act and section / कायदा व कलम',
  'challenged_order': 'Challenged order date / number',
};
const revenueTypes = <String, String>{
  'RTS Appeal': 'RTS Appeal / आर.टी.एस. अपील',
  'Revision': 'Revision / पुनरीक्षण',
  'Tenancy': 'Tenancy / कुळ कायदा',
  'Mamlatdar Courts Act': 'Mamlatdar Courts Act / मामलेदार न्यायालय कायदा',
  'BNSS section 164 / CrPC section 145': 'BNSS section 164 / CrPC section 145',
  'Mutation objection': 'Mutation objection / फेरफार हरकत',
  'Other': 'Other / इतर',
};
const lifecycleLabels = <String, String>{
  'Active': 'Active / प्रलंबित',
  'Disposed': 'Disposed / निकाली',
  'NOC Given': 'NOC Given / ना हरकत दिली',
  'Withdrawn': 'Withdrawn / मागे घेतले',
  'Archived': 'Archived / संग्रहित',
};

bool isRevenueAuthority(String court) {
  final lower = court.toLowerCase();
  return const [
    'tahsil', 'tahasil', 'tehsil', 'sdm', 'sdo', 'sub-divisional',
    'sub divisional', 'collector', 'jilhadhikari', 'commissioner',
    'revenue tribunal', 'mamlatdar', 'तहसील', 'उपविभागीय',
    'जिल्हाधिकारी', 'विभागीय आयुक्त', 'मामलेदार',
  ].any(lower.contains);
}

String canonicalStatus(String lifecycle) {
  if (lifecycle == 'Active') return 'Pending';
  if (lifecycle == 'Disposed') return 'Disposed';
  return 'Archived';
}

String _defaultLifecycle(String status) {
  if (status == 'Pending') return 'Active';
  if (status == 'Disposed') return 'Disposed';
  return 'Archived';
}

// Versioned metadata in the existing synchronized and backed-up notes column.
const _marker = '\\n\\n[ADVOCATEOS REVENUE DETAILS v1]\\n';
const _closing = '\\n[/ADVOCATEOS REVENUE DETAILS]';

class RevenueRecord {
  const RevenueRecord({required this.notes, this.fields = const {},
    required this.lifecycle});
  final String notes;
  final Map<String, String> fields;
  final String lifecycle;

  static RevenueRecord decode(String text, String status) {
    final fallback = RevenueRecord(notes: text, lifecycle: _defaultLifecycle(status));
    final start = text.lastIndexOf(_marker);
    if (start < 0 || !text.endsWith(_closing)) return fallback;
    try {
      final raw = jsonDecode(text.substring(start + _marker.length,
          text.length - _closing.length));
      if (raw is! Map<String, dynamic> ||
          raw.keys.any((key) => key != 'lifecycle' && !revenueLabels.containsKey(key)) ||
          raw.values.any((value) => value is! String)) return fallback;
      final recorded = raw['lifecycle'] as String?;
      final lifecycle = recorded != null && lifecycleLabels.containsKey(recorded) &&
          canonicalStatus(recorded) == status ? recorded : _defaultLifecycle(status);
      return RevenueRecord(notes: text.substring(0, start),
        fields: {for (final entry in raw.entries)
          if (revenueLabels.containsKey(entry.key)) entry.key: entry.value as String},
        lifecycle: lifecycle);
    } on FormatException {
      return fallback;
    }
  }

  String encode() {
    final clean = <String, String>{
      for (final entry in fields.entries)
        if (revenueLabels.containsKey(entry.key) && entry.value.trim().isNotEmpty)
          entry.key: entry.value.trim(),
      if (lifecycle == 'NOC Given' || lifecycle == 'Withdrawn') 'lifecycle': lifecycle,
    };
    if (clean.isEmpty) return notes;
    return notes + _marker + const JsonEncoder.withIndent('  ').convert(clean) + _closing;
  }
}
"""

TEST = """import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/revenue_record.dart';

void main() {
  test('revenue details round-trip Unicode and preserve private notes', () {
    final entry = RevenueRecord(notes: 'मूळ नोंद\\n\\nprivate',
      fields: {'village': 'निंबाळे', 'gat': '125/2',
        'petitioner': 'अर्जदार "अ"', 'case_type': 'RTS Appeal'},
      lifecycle: 'Active');
    final saved = entry.encode();
    expect(saved, contains('निंबाळे'));
    final decoded = RevenueRecord.decode(saved, 'Pending');
    expect(decoded.notes, entry.notes);
    expect(decoded.fields, entry.fields);
    expect(decoded.lifecycle, 'Active');
    expect(decoded.encode(), saved);
  });
  test('old notes and malformed suffixes are never discarded', () {
    const old = 'Old record\\n\\n[ADVOCATEOS REVENUE DETAILS v1]\\ninvalid\\n[/ADVOCATEOS REVENUE DETAILS]';
    expect(RevenueRecord.decode(old, 'Pending').notes, old);
    expect(RevenueRecord.decode('Legacy note', 'Disposed').encode(), 'Legacy note');
  });
  test('withdrawn and NOC retain distinct lifecycle while excluded from board', () {
    for (final value in ['NOC Given', 'Withdrawn']) {
      expect(canonicalStatus(value), 'Archived');
      final saved = RevenueRecord(notes: '', lifecycle: value).encode();
      expect(RevenueRecord.decode(saved, 'Archived').lifecycle, value);
      expect(RevenueRecord.decode(saved, 'Pending').lifecycle, 'Active');
    }
  });
  test('common Maharashtra revenue authorities are detected', () {
    for (final name in ['Tahsildar', 'SDM / SDO', 'Additional Collector',
      'अपर जिल्हाधिकारी', 'Divisional Commissioner', 'मामलेदार']) {
      expect(isRevenueAuthority(name), isTrue);
    }
    expect(isRevenueAuthority('JMFC'), isFalse);
  });
}
"""

def once(s, a, b):
    if s.count(a) != 1:
        raise SystemExit('Unexpected revenue upgrade anchor: ' + a.strip()[:120])
    return s.replace(a, b, 1)

def apply(root):
    main = root / 'lib/main.dart'
    s = main.read_text(encoding='utf-8')
    s = once(s, "import 'glass_choice.dart';", "import 'glass_choice.dart';\nimport 'revenue_record.dart';")
    start = s.index('class _MatterForm extends State<MatterForm>')
    end = s.index('class Detail extends StatefulWidget', start)
    form = s[start:end]
    form = once(form, "  String status = 'Pending';", """  String lifecycle = 'Active';
  late Map<String, TextEditingController> revenue;
  bool showRevenue = false;""")
    form = once(form, "    status = widget.row?['status'] as String? ?? 'Pending';", """    final record = RevenueRecord.decode(c['notes']!.text,
        widget.row?['status'] as String? ?? 'Pending');
    c['notes']!.text = record.notes;
    lifecycle = record.lifecycle;
    revenue = {for (final field in revenueLabels.keys)
      field: TextEditingController(text: record.fields[field] ?? '')};
    showRevenue = isRevenueAuthority(c['court']!.text) || record.fields.isNotEmpty;""")
    form = once(form, """    for (final x in c.values) {
      x.dispose();
    }""", """    for (final x in [...c.values, ...revenue.values]) {
      x.dispose();
    }""")
    form = once(form, "        'status': status,", """        'status': canonicalStatus(lifecycle),
        'notes': RevenueRecord(
          notes: c['notes']!.text,
          fields: {for (final entry in revenue.entries) entry.key: entry.value.text},
          lifecycle: lifecycle,
        ).encode(),""")
    form = once(form, "        for (final e in c.entries) e.key: e.value.text.trim(),", "        for (final e in c.entries) if (e.key != 'notes') e.key: e.value.text.trim(),")
    form = once(form, "                controller: c[f],", """                controller: c[f],
                onChanged: f == 'court' ? (value) {
                  if (!showRevenue && isRevenueAuthority(value)) {
                    setState(() => showRevenue = true);
                  }
                } : null,""")
    form = once(form, "                              c[f]!.text = selected;", """                              c[f]!.text = selected;
                              if (f == 'court' && isRevenueAuthority(selected)) {
                                setState(() => showRevenue = true);
                              }""")
    form = once(form, """          GlassChoiceField<String>(
            label: tr('Case status'),
            value: status,
            options: {for (final s in ['Pending', 'Disposed', 'Archived']) s: tr(s)},
            onChanged: (v) => setState(() => status = v),
          ),""", """          GlassPanel(
            padding: const EdgeInsets.all(12),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.account_balance_outlined),
                  title: const Text('Revenue / Manual Case · महसूल प्रकरण'),
                  subtitle: const Text('Property, authority and parties'),
                  trailing: Icon(showRevenue ? Icons.expand_less : Icons.expand_more),
                  onTap: () => setState(() => showRevenue = !showRevenue),
                ),
                if (showRevenue)
                  for (final entry in revenueLabels.entries)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      child: TextFormField(
                        controller: revenue[entry.key],
                        maxLength: 200,
                        decoration: InputDecoration(
                          labelText: entry.value,
                          counterText: '',
                          suffixIcon: entry.key == 'case_type'
                              ? IconButton(
                                  tooltip: 'Choose revenue case type',
                                  icon: const Icon(Icons.keyboard_arrow_down_rounded),
                                  onPressed: () async {
                                    final value = await showGlassChoice<String>(
                                      context, title: 'Revenue case type',
                                      options: revenueTypes,
                                      selected: revenue['case_type']!.text,
                                    );
                                    if (value != null && mounted) {
                                      revenue['case_type']!.text = value;
                                    }
                                  },
                                )
                              : null,
                        ),
                      ),
                    ),
              ],
            ),
          ),
          const SizedBox(height: 12),
          GlassChoiceField<String>(
            label: tr('Case status'),
            value: lifecycle,
            options: lifecycleLabels,
            onChanged: (v) => setState(() => lifecycle = v),
          ),""")
    s = s[:start] + form + s[end:]
    s = once(s, "  String courtFilter = 'All';", "  String courtFilter = 'All';\n  String diaryCourt = 'All';")
    s = once(s, "      return d != null && d.compareTo(day(date)) >= 0 && d.compareTo(end) < 0;", """      return (diaryCourt == 'All' || r['court'] == diaryCourt) &&
          d != null && d.compareTo(day(date)) >= 0 && d.compareTo(end) < 0;""")
    s = once(s, """                            Text(
                              tr('Combined court diary'),
                              style: Theme.of(context).textTheme.headlineSmall,
                            ),""", """                            Text(
                              tr('Combined court diary'),
                              style: Theme.of(context).textTheme.headlineSmall,
                            ),
                            const SizedBox(height: 8),
                            GlassChoiceField<String>(
                              label: tr('Court / authority'),
                              value: diaryCourt,
                              options: {for (final court in {'All', ...active.map((r) => r['court'].toString())}) court: tr(court)},
                              onChanged: (v) => setState(() => diaryCourt = v),
                            ),
                            const SizedBox(height: 8),
                            Align(
                              alignment: Alignment.centerLeft,
                              child: TextButton.icon(
                                onPressed: () {
                                  final now = DateTime.now();
                                  setState(() {
                                    date = DateTime(now.year, now.month, now.day + 1);
                                    diaryDays = 1;
                                  });
                                },
                                icon: const Icon(Icons.event_available),
                                label: const Text('Tomorrow / उद्या'),
                              ),
                            ),""")
    start = s.index('class _Detail extends State<Detail>')
    end = s.index('class HearingForm extends StatefulWidget', start)
    detail = s[start:end]
    detail = once(detail, "                'Private notes': 'notes',\n", "")
    detail = once(detail, """              const SizedBox(height: 16),
              Text(
                'Personal Roznama',""", """              Builder(builder: (context) {
                final record = RevenueRecord.decode(
                  matter!['notes']?.toString() ?? '',
                  matter!['status']?.toString() ?? 'Pending',
                );
                return Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Case lifecycle'),
                      subtitle: Text(lifecycleLabels[record.lifecycle] ?? record.lifecycle),
                    ),
                    if (record.fields.isNotEmpty)
                      GlassPanel(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text('Revenue / Property Details',
                              style: Theme.of(context).textTheme.titleMedium),
                            for (final field in revenueLabels.entries)
                              if ((record.fields[field.key] ?? '').isNotEmpty)
                                ListTile(
                                  contentPadding: EdgeInsets.zero,
                                  title: Text(field.value),
                                  subtitle: Text(record.fields[field.key]!),
                                ),
                          ],
                        ),
                      ),
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: const Text('Private notes'),
                      subtitle: Text(record.notes),
                    ),
                  ],
                );
              }),
              const SizedBox(height: 16),
              Text(
                'Personal Roznama',""")
    s = s[:start] + detail + s[end:]
    main.write_text(s, encoding='utf-8')
    (root / 'lib/revenue_record.dart').write_text(MODEL, encoding='utf-8')
    (root / 'test/revenue_record_test.dart').write_text(TEST, encoding='utf-8')
    print('Revenue form, details, lifecycle and court diary filters applied; existing sync schema preserved.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    apply(parser.parse_args().source)
