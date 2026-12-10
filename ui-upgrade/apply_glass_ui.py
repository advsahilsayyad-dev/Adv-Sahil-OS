"""Apply the second, UI-only upgrade to the extracted RC1 source."""
from pathlib import Path
import argparse

DART = """import 'package:flutter/material.dart';
import 'ui.dart';

/// A reusable, searchable, centered selection dialog. Cancel never changes data.
Future<T?> showGlassChoice<T>(
  BuildContext context, {
  required String title,
  required Map<T, String> options,
  T? selected,
}) => showDialog<T>(
  context: context,
  builder: (_) => _GlassChoiceDialog<T>(
    title: title, options: options, selected: selected,
  ),
);

class _GlassChoiceDialog<T> extends StatefulWidget {
  const _GlassChoiceDialog({required this.title, required this.options, this.selected});
  final String title;
  final Map<T, String> options;
  final T? selected;
  @override
  State<_GlassChoiceDialog<T>> createState() => _GlassChoiceDialogState<T>();
}

class _GlassChoiceDialogState<T> extends State<_GlassChoiceDialog<T>> {
  String query = '';
  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final matches = widget.options.entries.where(
      (entry) => entry.value.toLowerCase().contains(query.trim().toLowerCase()),
    ).toList();
    return Dialog(
      insetPadding: const EdgeInsets.symmetric(horizontal: 16, vertical: 20),
      backgroundColor: Colors.transparent,
      surfaceTintColor: Colors.transparent,
      elevation: 0,
      child: ConstrainedBox(
        constraints: BoxConstraints(
          maxWidth: 480,
          maxHeight: MediaQuery.sizeOf(context).height * .72,
        ),
        child: GlassPanel(
          padding: const EdgeInsets.all(18),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(children: [
                Expanded(child: Text(widget.title, style: theme.textTheme.titleLarge)),
                IconButton(
                  tooltip: 'Close picker',
                  onPressed: () => Navigator.pop(context),
                  icon: const Icon(Icons.close),
                ),
              ]),
              const SizedBox(height: 8),
              TextField(
                key: const ValueKey('glass-choice-search'),
                onChanged: (value) => setState(() => query = value),
                decoration: const InputDecoration(
                  prefixIcon: Icon(Icons.search),
                  hintText: 'Search / शोधा / खोजें',
                ),
              ),
              const SizedBox(height: 10),
              Flexible(
                child: matches.isEmpty
                    ? const Padding(
                        padding: EdgeInsets.all(12),
                        child: Text('No matching options'),
                      )
                    : ListView.separated(
                        shrinkWrap: true,
                        itemCount: matches.length,
                        separatorBuilder: (_, _) => const Divider(height: 1),
                        itemBuilder: (context, index) {
                          final entry = matches[index];
                          final active = entry.key == widget.selected;
                          return ListTile(
                            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
                            selected: active,
                            selectedTileColor: theme.colorScheme.secondaryContainer.withValues(alpha: .65),
                            title: Text(entry.value),
                            trailing: active ? const Icon(Icons.check_circle_outline) : null,
                            onTap: () => Navigator.pop(context, entry.key),
                          );
                        },
                      ),
              ),
              const SizedBox(height: 8),
              TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
            ],
          ),
        ),
      ),
    );
  }
}

class GlassChoiceField<T> extends StatelessWidget {
  const GlassChoiceField({
    super.key, required this.label, required this.options,
    required this.value, required this.onChanged,
  });
  final String label;
  final Map<T, String> options;
  final T? value;
  final ValueChanged<T>? onChanged;
  @override
  Widget build(BuildContext context) => InkWell(
    borderRadius: BorderRadius.circular(18),
    onTap: onChanged == null ? null : () async {
      final choice = await showGlassChoice<T>(
        context, title: label, options: options, selected: value,
      );
      if (choice != null && context.mounted) onChanged?.call(choice);
    },
    child: InputDecorator(
      decoration: InputDecoration(
        labelText: label,
        enabled: onChanged != null,
        suffixIcon: const Icon(Icons.keyboard_arrow_down_rounded),
      ),
      child: Text(options[value] ?? value?.toString() ?? label),
    ),
  );
}

const courtSuggestions = <String, String>{
  'Civil Judge Junior Division': 'Civil Judge Junior Division',
  'Civil Judge Senior Division': 'Civil Judge Senior Division',
  'JMFC': 'JMFC',
  'District Court': 'District Court',
  'Sessions Court': 'Sessions Court',
  'High Court': 'High Court',
  'Family Court': 'Family Court',
  'Tahsildar': 'Tahsildar / तहसीलदार',
  'Naib Tahsildar': 'Naib Tahsildar / नायब तहसीलदार',
  'SDM / SDO': 'SDM / SDO / उपविभागीय अधिकारी',
  'Additional Collector': 'Additional Collector / अपर जिल्हाधिकारी',
  'District Collector': 'District Collector / जिल्हाधिकारी',
  'Divisional Commissioner': 'Divisional Commissioner / विभागीय आयुक्त',
  'Maharashtra Revenue Tribunal': 'Maharashtra Revenue Tribunal',
};
const stageSuggestions = <String, String>{
  'Notice': 'Notice / नोटीस',
  'Reply': 'Reply / म्हणणे',
  'Evidence': 'Evidence / पुरावा',
  'Cross-examination': 'Cross-examination / उलटतपासणी',
  'Arguments': 'Arguments / युक्तिवाद',
  'Written arguments': 'Written arguments / लेखी युक्तिवाद',
  'Order': 'Order / आदेश',
  'Compliance': 'Compliance / पूर्तता',
};
"""

TEST = """import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/glass_choice.dart';

void main() {
  testWidgets('search selects a Marathi authority and cancel preserves value', (tester) async {
    String value = 'JMFC';
    await tester.pumpWidget(MaterialApp(home: Scaffold(body: StatefulBuilder(
      builder: (context, update) => GlassChoiceField<String>(
        label: 'Court',
        options: courtSuggestions,
        value: value,
        onChanged: (next) => update(() => value = next),
      ),
    ))));
    await tester.tap(find.text('JMFC'));
    await tester.pumpAndSettle();
    await tester.enterText(find.byKey(const ValueKey('glass-choice-search')), 'जिल्हाधिकारी');
    await tester.pumpAndSettle();
    expect(find.widgetWithText(ListTile, 'JMFC'), findsNothing);
    expect(find.text('Additional Collector / अपर जिल्हाधिकारी'), findsOneWidget);
    await tester.tap(find.text('Additional Collector / अपर जिल्हाधिकारी'));
    await tester.pumpAndSettle();
    expect(value, 'Additional Collector');
    await tester.tap(find.text('Additional Collector / अपर जिल्हाधिकारी'));
    await tester.pumpAndSettle();
    await tester.tap(find.text('Cancel'));
    await tester.pumpAndSettle();
    expect(value, 'Additional Collector');
    expect(tester.takeException(), isNull);
  });
}
"""

def once(s, a, b):
    if s.count(a) != 1:
        raise SystemExit("Unexpected RC1 UI anchor: " + a[:100])
    return s.replace(a, b, 1)

def section(s, a, b, replacement):
    # Match full line indentation, not a suffix of a more deeply indented line.
    start_anchor = "\n" + a
    end_anchor = "\n" + b
    if s.count(start_anchor) != 1:
        raise SystemExit("Unexpected RC1 UI section: " + a.strip()[:100])
    start = s.index(start_anchor) + 1
    end = s.index(end_anchor, start) + 1
    return s[:start] + replacement + s[end:]

def apply(root):
    main = root / 'lib/main.dart'
    s = main.read_text(encoding='utf-8')
    s = once(s, "import 'ui.dart';", "import 'ui.dart';\nimport 'glass_choice.dart';")
    s = once(s, "seedColor: const Color(0xff276b8c),", "seedColor: const Color(0xffb58a43),")
    s = once(s, "      colorScheme: scheme,", """      colorScheme: scheme.copyWith(
        primary: dark ? const Color(0xffe8c68e) : const Color(0xff243c58),
        onPrimary: dark ? const Color(0xff13263c) : Colors.white,
        secondary: dark ? const Color(0xffdfb979) : const Color(0xff8a642c),
      ),""")
    s = once(s, "color: dark ? const Color(0xff1c2c3e) : const Color(0xfff9fcff),",
                "color: dark ? const Color(0xff203249) : const Color(0xfffbfdff),")
    s = once(s, "      navigationBarTheme: NavigationBarThemeData(", """      dialogTheme: DialogThemeData(
        backgroundColor: dark ? const Color(0xff203249) : const Color(0xfff3f7fc),
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(28)),
        elevation: 2,
      ),
      bottomSheetTheme: BottomSheetThemeData(
        backgroundColor: dark ? const Color(0xff203249) : const Color(0xfff3f7fc),
        shape: const RoundedRectangleBorder(
          borderRadius: BorderRadius.vertical(top: Radius.circular(30)),
        ),
        showDragHandle: true,
      ),
      navigationBarTheme: NavigationBarThemeData(""")
    s = once(s, "      navigationRailTheme: NavigationRailThemeData(\n        backgroundColor: scheme.surface,\n      ),", """      navigationRailTheme: NavigationRailThemeData(
        backgroundColor: dark ? const Color(0xff172a42) : const Color(0xffe8eff8),
        indicatorColor: scheme.secondaryContainer,
      ),""")
    s = section(s, "                    DropdownButtonFormField<ThemeMode>(", "                    const SizedBox(height: 16),", """                    GlassChoiceField<ThemeMode>(
                      label: tr('Appearance'),
                      value: appearance.value,
                      options: {
                        for (final m in ThemeMode.values)
                          m: tr(m.name[0].toUpperCase() + m.name.substring(1)),
                      },
                      onChanged: (v) async {
                        appearance.value = v;
                        await prefs.setString('appearance', v.name);
                        if (ctx.mounted) update(() {});
                      },
                    ),
""")
    s = section(s, "                    DropdownButtonFormField<String>(", "                    SwitchListTile(", """                    GlassChoiceField<String>(
                      label: tr('Language'),
                      value: language.value,
                      options: const {'en': 'English', 'hi': 'हिन्दी', 'mr': 'मराठी'},
                      onChanged: (v) async {
                        language.value = v;
                        await prefs.setString('language', v);
                        if (ctx.mounted) update(() {});
                      },
                    ),
                    const SizedBox(height: 8),
""")
    s = section(s, "                            DropdownButtonFormField<String>(", "                            const SizedBox(height: 12),", """                            GlassChoiceField<String>(
                              label: tr('Court / authority'),
                              value: {
                                'All', ...rows.map((r) => r['court'].toString()),
                              }.contains(courtFilter) ? courtFilter : 'All',
                              options: {
                                for (final c in {'All', ...rows.map((r) => r['court'].toString())})
                                  c: tr(c),
                              },
                              onChanged: (v) => setState(() => courtFilter = v),
                            ),
""")
    s = section(s, "          DropdownButtonFormField<String>(", "          ListTile(", """          GlassChoiceField<String>(
            label: tr('Case status'),
            value: status,
            options: {for (final s in ['Pending', 'Disposed', 'Archived']) s: tr(s)},
            onChanged: (v) => setState(() => status = v),
          ),
""")
    s = once(s, "                  border: const OutlineInputBorder(),\n                ),\n                maxLines: f == 'notes' ? 4 : 1,", """                  border: const OutlineInputBorder(),
                  suffixIcon: f == 'court' || f == 'stage'
                      ? IconButton(
                          tooltip: f == 'court' ? 'Choose court' : 'Choose stage',
                          icon: const Icon(Icons.keyboard_arrow_down_rounded),
                          onPressed: () async {
                            final selected = await showGlassChoice<String>(
                              context,
                              title: f == 'court' ? tr('Court / authority') : 'Current stage',
                              options: f == 'court' ? courtSuggestions : stageSuggestions,
                              selected: c[f]!.text,
                            );
                            if (selected != null && mounted) {
                              c[f]!.text = selected;
                            }
                          },
                        )
                      : null,
                ),
                maxLines: f == 'notes' ? 4 : 1,""")
    main.write_text(s, encoding='utf-8')
    (root / 'lib/glass_choice.dart').write_text(DART, encoding='utf-8')
    (root / 'test/glass_choice_test.dart').write_text(TEST, encoding='utf-8')
    ui = root / 'lib/ui.dart'
    s = ui.read_text(encoding='utf-8')
    s = once(s, "const appVersion = '1.0 RC1 - Login fix';", "const appVersion = '1.0 RC1 - Glass UI';")
    s = once(s, "const [Color(0xff0b1424), Color(0xff152f44), Color(0xff162235)]",
                "const [Color(0xff0b1424), Color(0xff203c58), Color(0xff322f35)]")
    s = once(s, "const [Color(0xffedf3fb), Color(0xffd8e9f3), Color(0xfff1edf8)]",
                "const [Color(0xffedf3fb), Color(0xffd6e4f3), Color(0xfff7ecd8)]")
    s = once(s, "color: dark ? const Color(0xc0203549) : const Color(0xc9ffffff),",
                """color: enabled
              ? (dark ? const Color(0xe5243b53) : const Color(0xeef7fbff))
              : (dark ? const Color(0xff243b53) : const Color(0xfff7fbff)),""")
    ui.write_text(s, encoding='utf-8')
    print('Applied glass UI, search pickers and court/stage suggestions; no schema changes.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    apply(parser.parse_args().source)
