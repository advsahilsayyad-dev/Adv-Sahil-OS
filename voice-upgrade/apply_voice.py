"""Phase 7: consent-based trilingual dictation and case-variable insertion."""
from pathlib import Path
import argparse

DART = r"""import 'dart:async';
import 'package:flutter/material.dart';
import 'package:speech_to_text/speech_to_text.dart' as stt;
import 'glass_choice.dart';
import 'revenue_record.dart';

const dictationLanguages = <String, String>{
  'mr-IN': 'मराठी', 'hi-IN': 'हिन्दी', 'en-IN': 'Indian English',
};

String voicePunctuation(String text) {
  final rules = <(String, String)>[
    (r'new paragraph|नवीन परिच्छेद|नवा परिच्छेद|नया पैराग्राफ|नया अनुच्छेद|naya paragraph', '\n\n'),
    (r'next line|new line|पुढची ओळ|नवीन ओळ|अगली लाइन|नई पंक्ति', '\n'),
    (r'full stop|पूर्णविराम|पूर्ण विराम|फुल स्टॉप', '.'),
    (r'comma|स्वल्पविराम|स्वल्प विराम|अल्पविराम|अल्प विराम', ','),
    (r'question mark|प्रश्नचिन्ह|प्रश्न चिन्ह|प्रश्नवाचक चिन्ह', '?'),
    (r'colon|द्विबिंदू', ':'),
  ];
  var result = text;
  for (final rule in rules) {
    final pattern = RegExp(r'(^|[ \t])(?:' + rule.$1 + r')(?=$|[ \t])',
      caseSensitive: false, unicode: true);
    result = result.replaceAllMapped(pattern, (_) => rule.$2);
  }
  return result.replaceAll(RegExp(r'[ \t]*\n[ \t]*'), '\n')
      .replaceAllMapped(RegExp(r'[ \t]+([.,?:])'), (m) => m[1]!);
}

/// Insert without replacing text outside the current selected range.
void insertIntoText(TextEditingController controller, String value) {
  final old = controller.text;
  final selection = controller.selection;
  final start = selection.isValid ? selection.start.clamp(0, old.length).toInt() : old.length;
  final end = selection.isValid ? selection.end.clamp(start, old.length).toInt() : start;
  controller.value = TextEditingValue(
    text: old.replaceRange(start, end, value),
    selection: TextSelection.collapsed(offset: start + value.length),
  );
}

Map<String, String> draftingVariables(Map<String, Object?> row, String advocate) {
  final record = RevenueRecord.decode(row['notes']?.toString() ?? '',
    row['status']?.toString() ?? 'Pending');
  return {
    'court_name': row['court']?.toString() ?? '',
    'case_no': row['number']?.toString() ?? '',
    'case_title': row['title']?.toString() ?? '',
    'client_name': row['client']?.toString() ?? '',
    'petitioner': record.fields['petitioner'] ?? '',
    'respondent': record.fields['respondent'] ?? '',
    'gat_no': record.fields['gat'] ?? '',
    'village': record.fields['village'] ?? '',
    'taluka': record.fields['taluka'] ?? '',
    'district': record.fields['district'] ?? '',
    'stage': row['stage']?.toString() ?? '',
    'next_date': row['next_date']?.toString() ?? '',
    'advocate_name': advocate,
  };
}

Future<String?> showDictation(BuildContext context) =>
  showDialog<String>(context: context, barrierDismissible: false,
    builder: (_) => const _DictationDialog());

class _DictationDialog extends StatefulWidget {
  const _DictationDialog();
  @override
  State<_DictationDialog> createState() => _DictationDialogState();
}

class _DictationDialogState extends State<_DictationDialog> with WidgetsBindingObserver {
  final speech = stt.SpeechToText();
  final transcript = TextEditingController();
  String language = 'mr-IN';
  String status = 'Choose a language, then start.';
  bool localOnly = true, consent = false, listening = false, busy = false;
  bool punctuation = true, closing = false, acceptResults = false;
  String prefix = '';
  int session = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  void message(String value) {
    if (mounted && !closing) setState(() => status = value);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.paused || state == AppLifecycleState.detached) {
      acceptResults = false;
      session++;
      unawaited(speech.cancel().catchError((Object _) {}));
      if (mounted && !closing) setState(() {
        busy = false; listening = false;
        status = 'Recording stopped when app left the foreground.';
      });
    }
  }

  Future<void> start() async {
    if (busy || listening || closing || !consent) return;
    final token = ++session;
    setState(() { busy = true; status = 'Checking microphone and language…'; });
    try {
      final available = await speech.initialize(
        onStatus: (value) {
          if (!mounted || closing) return;
          if (value == 'done' || value == 'notListening') {
            setState(() { listening = false; status = 'Review the recognized text before inserting.'; });
          }
        },
        onError: (error) {
          if (!mounted || closing) return;
          setState(() { listening = false; status = 'Speech service: ' + error.errorMsg; });
        },
      );
      if (!mounted || closing || token != session) return;
      if (!available) {
        message('Speech service unavailable. Use keyboard voice typing or enter text manually.');
        return;
      }
      final locales = await speech.locales();
      if (!mounted || closing || token != session) return;
      final normalized = language.toLowerCase();
      final matching = locales.where((l) =>
        l.localeId.replaceAll('_','-').toLowerCase() == normalized).toList();
      // Do not silently switch to another recognition language.
      if (matching.isEmpty) {
        message('Selected recognition language unavailable. Install the device language or use keyboard voice typing.');
        return;
      }
      prefix = transcript.text;
      acceptResults = true;
      setState(() { listening = true; status = 'Listening…'; });
      await speech.listen(
        localeId: matching.first.localeId,
        listenFor: const Duration(seconds: 45),
        pauseFor: const Duration(seconds: 4),
        listenOptions: stt.SpeechListenOptions(
          onDevice: localOnly, partialResults: true, cancelOnError: true,
          listenMode: stt.ListenMode.dictation, autoPunctuation: false),
        onResult: (result) {
          if (!mounted || closing || !acceptResults || token != session) return;
          final words = result.recognizedWords;
          final value = punctuation ? voicePunctuation(words) : words;
          final separator = prefix.isEmpty || value.isEmpty ||
            prefix.endsWith('\n') || RegExp(r'^[.,?:\n]').hasMatch(value) ? '' : ' ';
          final combined = prefix + separator + value;
          if (combined.length > 20000) {
            unawaited(stop()); return;
          }
          transcript.value = TextEditingValue(text: combined,
            selection: TextSelection.collapsed(offset: combined.length));
          if (result.finalResult) {
            acceptResults = false;
            setState(() { listening = false; status = 'Phrase captured. Review or start another phrase.'; });
          }
        },
      );
    } catch (_) {
      message('Dictation could not start. Check microphone, installed language and speech-service settings.');
      if (mounted && !closing) setState(() => listening = false);
    } finally {
      if (mounted && !closing && token == session) setState(() => busy = false);
    }
  }

  Future<void> stop() async {
    try {
      await speech.stop();
    } catch (_) {
      message('Speech service stopped unexpectedly.');
    }
    if (mounted && !closing) setState(() {
      listening = false;
      status = 'Review the recognized text before inserting.';
    });
  }

  Future<void> finish(bool insert) async {
    if (closing) return;
    closing = true;
    acceptResults = false;
    session++;
    final value = transcript.text;
    try { await speech.cancel(); } catch (_) {}
    if (mounted) Navigator.pop(context, insert ? value : null);
  }

  @override
  void dispose() {
    closing = true; acceptResults = false;
    WidgetsBinding.instance.removeObserver(this);
    unawaited(speech.cancel().catchError((Object _) {}));
    transcript.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: false,
    child: AlertDialog(
      title: const Text('Voice dictation / आवाजाने लेखन'),
      content: SizedBox(width: 500, child: SingleChildScrollView(
        child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
          GlassChoiceField<String>(label: 'Recognition language',
            options: dictationLanguages, value: language,
            onChanged: busy || listening ? null : (v) => setState(() => language = v)),
          SwitchListTile(contentPadding: EdgeInsets.zero,
            title: const Text('Request on-device recognition'),
            subtitle: const Text('Depends on OS and installed speech service; not a verified offline guarantee.'),
            value: localOnly, onChanged: busy || listening ? null : (v) => setState(() {
              localOnly = v; consent = false;
            })),
          CheckboxListTile(contentPadding: EdgeInsets.zero,
            title: const Text('I agree to use the device speech service'),
            subtitle: const Text('The provider may process audio externally. Avoid confidential dictation unless its privacy is verified.'),
            value: consent, onChanged: busy || listening ? null : (v) => setState(() => consent = v ?? false)),
          SwitchListTile(contentPadding: EdgeInsets.zero,
            title: const Text('Convert spoken punctuation'),
            value: punctuation, onChanged: busy || listening ? null :
              (v) => setState(() => punctuation = v)),
          Wrap(spacing: 8, children: [
            FilledButton.icon(onPressed: !consent || busy || listening ? null : start,
              icon: const Icon(Icons.mic), label: const Text('Start')),
            OutlinedButton.icon(onPressed: listening ? stop : null,
              icon: const Icon(Icons.stop), label: const Text('Stop')),
          ]),
          Text(status),
          const SizedBox(height: 12),
          TextField(controller: transcript, readOnly: listening || busy,
            maxLines: 5, maxLength: 20000,
            decoration: const InputDecoration(labelText: 'Review / edit transcript',
              hintText: 'Dictate or use your device keyboard voice typing.')),
          const Text('Windows: Win + H can be used in the transcript field if the OS supports it.'),
        ]),
      )),
      actions: [
        TextButton(onPressed: () => finish(false), child: const Text('Cancel')),
        FilledButton(onPressed: busy || listening ? null : () => finish(true),
          child: const Text('Insert reviewed text')),
      ],
    ),
  );
}

class VoiceNoteButton extends StatelessWidget {
  const VoiceNoteButton({super.key, required this.controller, this.enabled = true});
  final TextEditingController controller;
  final bool enabled;
  @override
  Widget build(BuildContext context) => OutlinedButton.icon(
    onPressed: enabled ? () async {
      final value = await showDictation(context);
      if (value != null && value.isNotEmpty && context.mounted) insertIntoText(controller, value);
    } : null,
    icon: const Icon(Icons.mic_none), label: const Text('Dictate note / आवाजाने नोंद'),
  );
}
"""

TEST = r"""import 'package:flutter/material.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:adv_sahil_os/voice_drafting.dart';
import 'package:adv_sahil_os/revenue_record.dart';

void main() {
  test('spoken punctuation is converted in three languages', () {
    expect(voicePunctuation('first comma second full stop new paragraph third'), 'first, second.\n\nthird');
    expect(voicePunctuation('पहिला स्वल्पविराम दुसरा पूर्णविराम नवीन परिच्छेद तिसरा'), 'पहिला, दुसरा.\n\nतिसरा');
    expect(voicePunctuation('पहला अल्पविराम दूसरा पूर्ण विराम अगली लाइन तीसरा'), 'पहला, दूसरा.\nतीसरा');
    expect(voicePunctuation('commander'), 'commander');
  });
  test('insertion preserves text before and after selection', () {
    final c = TextEditingController(text: 'abc XYZ def');
    c.selection = const TextSelection(baseOffset: 4, extentOffset: 7);
    insertIntoText(c, 'मराठी');
    expect(c.text, 'abc मराठी def');
    c.dispose();
  });
  test('case variables preserve Unicode and do not expose private notes', () {
    final vars = draftingVariables({
      'court': 'SDM', 'number': '125/2026', 'client': 'अर्जदार',
      'notes': RevenueRecord(notes: 'secret', lifecycle: 'Active',
        fields: {'gat': '125/2', 'village': 'निंबाळे'}).encode(),
      'status': 'Pending',
    }, 'Advocate');
    expect(vars['gat_no'], '125/2');
    expect(vars['client_name'], 'अर्जदार');
    expect(vars.values, isNot(contains('secret')));
  });
}
"""

def once(s, a, b):
    if s.count(a) != 1:
        raise SystemExit('Unexpected Phase 7 anchor: ' + a.strip()[:120])
    return s.replace(a, b, 1)

def apply(root):
    d = root / 'lib/drafts.dart'
    s = d.read_text(encoding='utf-8')
    s = once(s, "import 'exports.dart';", "import 'exports.dart';\nimport 'glass_choice.dart';\nimport 'voice_drafting.dart';")
    s = once(s, "  Future<void> preview() async {", """  void insertDraftText(String text) {
    final editor = controller;
    if (editor == null || text.isEmpty) return;
    final limit = editor.document.length - 1;
    final selection = editor.selection;
    final start = selection.isValid ? selection.start.clamp(0, limit).toInt() : limit;
    final end = selection.isValid ? selection.end.clamp(start, limit).toInt() : start;
    if (editor.document.length - (end - start) + text.length > maxDraftCharacters) {
      message('Draft is too large. Split the document.');
      return;
    }
    editor.replaceText(start, end - start, text,
      TextSelection.collapsed(offset: start + text.length));
  }

  Future<void> dictate() async {
    final value = await showDictation(context);
    if (mounted && value != null) insertDraftText(value);
  }

  Future<void> insertVariable() async {
    try {
      if (matterId == null) {
        message('Link a case first.');
        return;
      }
      final rows = await widget.database.query('matters',
        where: 'id=?', whereArgs: [matterId], limit: 1);
      if (!mounted || rows.isEmpty) return;
      final vars = draftingVariables(rows.single, widget.chamber);
      final options = {for (final entry in vars.entries)
        if (entry.value.trim().isNotEmpty)
          entry.key: entry.key + ' — ' + entry.value};
      if (options.isEmpty) { message('No case variables available.'); return; }
      final key = await showGlassChoice<String>(context,
        title: 'Insert verified case information', options: options);
      if (mounted && key != null) insertDraftText(vars[key]!);
    } catch (_) {
      message('Case information unavailable. Refresh the linked case.');
    }
  }

  Future<void> preview() async {""")
    start = s.index("                                child: DropdownButtonFormField<String>(")
    end = s.index("                              const SizedBox(width: 12),", start)
    s = s[:start] + """                                child: GlassChoiceField<String>(
                                  label: 'Linked case',
                                  value: matterId ?? '',
                                  options: {'': 'No linked case',
                                    for (final item in widget.matters)
                                      item['id'] as String: [item['number'], item['title']].join(' · ')},
                                  onChanged: (value) {
                                    matterId = value == '' ? null : value;
                                    changed();
                                  },
                                ),
                              ),
""" + s[end:]
    s = once(s, "                    quill.QuillSimpleToolbar(", """                    SingleChildScrollView(
                      scrollDirection: Axis.horizontal,
                      padding: const EdgeInsets.symmetric(horizontal: 12),
                      child: Row(children: [
                        OutlinedButton.icon(onPressed: dictate,
                          icon: const Icon(Icons.mic_none), label: const Text('Dictate')),
                        const SizedBox(width: 8),
                        OutlinedButton.icon(onPressed: insertVariable,
                          icon: const Icon(Icons.data_object), label: const Text('Case variables')),
                      ]),
                    ),
                    quill.QuillSimpleToolbar(""")
    d.write_text(s, encoding='utf-8')

    main = root / 'lib/main.dart'
    s = main.read_text(encoding='utf-8')
    s = once(s, "import 'bulk_adjourn.dart';", "import 'bulk_adjourn.dart';\nimport 'voice_drafting.dart';")
    s = once(s, "          ReliefEditor(entries: reliefs, nextDate: next, enabled: !saving,", """          VoiceNoteButton(controller: c['notes']!, enabled: !saving),
          const SizedBox(height: 12),
          ReliefEditor(entries: reliefs, nextDate: next, enabled: !saving,""")
    s = once(s, """          decoration: const InputDecoration(labelText: 'Proceedings'),
        ),""", """          decoration: const InputDecoration(labelText: 'Proceedings'),
        ),
        VoiceNoteButton(controller: notes, enabled: !saving),""")
    main.write_text(s, encoding='utf-8')

    pub = root / 'pubspec.yaml'
    s = pub.read_text(encoding='utf-8')
    s = once(s, "  flutter_quill: 11.4.2", "  flutter_quill: 11.4.2\n  speech_to_text: 7.4.0")
    pub.write_text(s, encoding='utf-8')

    platform = root / 'tool/prepare_platforms.py'
    s = platform.read_text(encoding='utf-8')
    s = once(s, '    tree.write(manifest_file, encoding="utf-8", xml_declaration=True)', """    # Voice capture is requested only through the OS speech-service permission flow.
    if not any(p.get(f"{{{ANDROID}}}name") == "android.permission.RECORD_AUDIO"
               for p in manifest.findall("uses-permission")):
        manifest.insert(0, ET.Element("uses-permission", {f"{{{ANDROID}}}name": "android.permission.RECORD_AUDIO"}))
    queries = manifest.find("queries")
    if queries is None:
        queries = ET.SubElement(manifest, "queries")
    if not any(a.get(f"{{{ANDROID}}}name") == "android.speech.RecognitionService"
               for a in queries.findall("intent/action")):
        intent = ET.SubElement(queries, "intent")
        ET.SubElement(intent, "action", {f"{{{ANDROID}}}name": "android.speech.RecognitionService"})
    tree.write(manifest_file, encoding="utf-8", xml_declaration=True)""")
    platform.write_text(s, encoding='utf-8')

    dart = DART
    (root / 'lib/voice_drafting.dart').write_text(dart, encoding='utf-8')
    (root / 'test/voice_drafting_test.dart').write_text(TEST, encoding='utf-8')
    print('Phase 7: voice review, case variables, notes, and existing rich export retained.')

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    apply(parser.parse_args().source)
