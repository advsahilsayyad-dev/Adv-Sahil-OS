import 'dart:async';
import 'dart:convert';

import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_quill/flutter_quill.dart' as quill;
import 'package:flutter_quill/quill_delta.dart' as quill_delta;
import 'package:sqflite/sqflite.dart';
import 'package:url_launcher/url_launcher.dart';
import 'package:uuid/uuid.dart';

import 'document_rules.dart';
import 'draft_codec.dart';
import 'draft_store.dart';
import 'exports.dart';

Future<void> createDraftTables(DatabaseExecutor db) async {
  await db.execute('''CREATE TABLE IF NOT EXISTS legal_drafts(
    id TEXT PRIMARY KEY, title TEXT NOT NULL, body TEXT NOT NULL,
    matter_id TEXT REFERENCES matters(id), updated_at TEXT NOT NULL,
    rich_json TEXT NOT NULL DEFAULT '')''');
}

class DraftPage extends StatefulWidget {
  const DraftPage({
    super.key,
    required this.database,
    this.chamber = 'Adv.Sahil.OS',
    this.initialMatterId,
  });
  final Database database;
  final String chamber;
  final String? initialMatterId;
  @override
  State<DraftPage> createState() => _DraftPageState();
}

class _DraftPageState extends State<DraftPage> {
  List<Map<String, Object?>> drafts = [], matters = [];
  String query = '';
  bool loading = true;
  String? error;

  @override
  void initState() {
    super.initState();
    load();
  }

  Future<void> load() async {
    try {
      final rows = await widget.database.query(
        'legal_drafts',
        orderBy: 'updated_at DESC',
      );
      final cases = await widget.database.query(
        'matters',
        columns: ['id', 'number', 'title'],
        orderBy: 'number',
      );
      if (mounted)
        setState(() {
          drafts = rows;
          matters = cases;
          loading = false;
          error = null;
        });
    } catch (_) {
      if (mounted)
        setState(() {
          loading = false;
          error = 'Drafts could not be loaded. Please try again.';
        });
    }
  }

  Future<void> open({
    Map<String, Object?>? row,
    DraftTemplate? template,
  }) async {
    await Navigator.push<void>(
      context,
      MaterialPageRoute(
        builder: (_) => DraftEditorPage(
          database: widget.database,
          chamber: widget.chamber,
          matters: matters,
          original: row,
          template: template,
          initialMatterId: widget.initialMatterId,
        ),
      ),
    );
    await load();
  }

  Future<void> chooseTemplate() async {
    var query = '';
    final chosen = await showModalBottomSheet<DraftTemplate>(
      context: context, showDragHandle: true, isScrollControlled: true,
      builder: (sheet) => FractionallySizedBox(
        heightFactor: 0.85,
        child: Padding(
          padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(sheet).bottom),
          child: SafeArea(
            child: StatefulBuilder(builder: (context, update) {
              final visible = filterDraftTemplates(query);
              return ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  Text('Start a draft', style: Theme.of(context).textTheme.titleLarge),
                  const Padding(
                    padding: EdgeInsets.symmetric(vertical: 12),
                    child: Text('English, मराठी and हिंदी outlines. Add your own verified facts, provisions and authorities.'),
                  ),
                  TextField(
                    decoration: const InputDecoration(labelText: 'Search templates', prefixIcon: Icon(Icons.search)),
                    onChanged: (value) => update(() => query = value),
                  ),
                  if (visible.isEmpty) const ListTile(title: Text('No matching templates.')),
                  for (final template in visible) ListTile(
                    leading: const Icon(Icons.note_add_outlined),
                    title: Text(template.title),
                    onTap: () => Navigator.pop(sheet, template),
                  ),
                ],
              );
            }),
          ),
        ),
      ),
    );
    if (chosen != null && mounted) await open(template: chosen);
  }

  @override
  Widget build(BuildContext context) {
    final visible = drafts
        .where(
          (row) =>
              (widget.initialMatterId == null ||
                  row['matter_id'] == widget.initialMatterId) &&
              '${row['title']} ${row['body']}'.toLowerCase().contains(query),
        )
        .toList();
    return Scaffold(
      appBar: AppBar(
        title: const Text('Drafting studio'),
        actions: [
          IconButton(
            onPressed: load,
            tooltip: 'Refresh drafts',
            icon: const Icon(Icons.refresh),
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        onPressed: loading ? null : chooseTemplate,
        icon: const Icon(Icons.add),
        label: const Text('New draft'),
      ),
      body: loading
          ? const Center(child: CircularProgressIndicator())
          : Column(
              children: [
                Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    children: [
                      TextField(
                        decoration: const InputDecoration(
                          labelText: 'Search drafts',
                          prefixIcon: Icon(Icons.search),
                        ),
                        onChanged: (value) =>
                            setState(() => query = value.toLowerCase()),
                      ),
                      const SizedBox(height: 10),
                      const Text(
                        'Formatted drafting with automatic local saves. Review and export to Word or a branded PDF.',
                        style: TextStyle(fontSize: 12),
                      ),
                      if (error != null) Text(error!),
                    ],
                  ),
                ),
                Expanded(
                  child: visible.isEmpty
                      ? const Center(child: Text('Create a draft to begin.'))
                      : ListView.builder(
                          padding: const EdgeInsets.fromLTRB(12, 0, 12, 96),
                          itemCount: visible.length,
                          itemBuilder: (_, index) {
                            final row = visible[index];
                            final linked = matters.where(
                              (m) => m['id'] == row['matter_id'],
                            );
                            return Card(
                              child: ListTile(
                                leading: const Icon(Icons.edit_document),
                                title: Text(
                                  row['title'] as String,
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                ),
                                subtitle: Text(
                                  '${linked.isEmpty ? '' : '${linked.first['number']} · '}${row['body']}',
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                ),
                                onTap: () => open(row: row),
                                trailing: const Icon(Icons.chevron_right),
                              ),
                            );
                          },
                        ),
                ),
              ],
            ),
    );
  }
}

class DraftEditorPage extends StatefulWidget {
  const DraftEditorPage({
    super.key,
    required this.database,
    required this.chamber,
    required this.matters,
    this.original,
    this.template,
    this.initialMatterId,
  });
  final Database database;
  final String chamber;
  final List<Map<String, Object?>> matters;
  final Map<String, Object?>? original;
  final DraftTemplate? template;
  final String? initialMatterId;

  @override
  State<DraftEditorPage> createState() => _DraftEditorPageState();
}

class _DraftEditorPageState extends State<DraftEditorPage>
    with WidgetsBindingObserver {
  late final TextEditingController title;
  final editorFocus = FocusNode();
  final editorScroll = ScrollController();
  quill.QuillController? controller;
  StreamSubscription<quill.DocChange>? changes;
  Timer? debounce;
  late DraftWriter writer;
  late String id;
  String? matterId, loadError, saveError, savedAt;
  bool dirty = false, saving = false, allowPop = false, exiting = false;
  bool conflict = false;
  int generation = 0, pendingSaves = 0;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    id = widget.original?['id'] as String? ?? const Uuid().v4();
    savedAt = widget.original?['updated_at'] as String?;
    writer = DraftWriter(widget.database, expectedUpdatedAt: savedAt);
    title = TextEditingController(
      text:
          widget.original?['title'] as String? ??
          (widget.template?.title == 'Blank draft'
              ? 'Untitled draft'
              : widget.template?.title ?? 'Untitled draft'),
    );
    matterId =
        widget.original?['matter_id'] as String? ?? widget.initialMatterId;
    if (!widget.matters.any((m) => m['id'] == matterId)) matterId = null;
    final body =
        widget.original?['body'] as String? ?? widget.template?.body ?? '';
    final rich = widget.original?['rich_json'] as String? ?? '';
    try {
      final delta = decodeDraftDelta(body, rich);
      final document = quill.Document.fromJson(delta);
      if (document.toPlainText() != plainTextFromDraftDelta(delta)) {
        throw const FormatException(
          'The document parser changed the saved text.',
        );
      }
      // A parser must not silently discard an unsupported saved attribute.
      decodeDraftDelta(
        document.toPlainText(),
        jsonEncode(document.toDelta().toJson()),
      );
      controller = quill.QuillController(
        document: document,
        selection: const TextSelection.collapsed(offset: 0),
        config: const quill.QuillControllerConfig(
          clipboardConfig: quill.QuillClipboardConfig(
            enableExternalRichPaste: false,
          ),
        ),
        onReplaceText: (index, count, data) {
          if (data is! String && data is! quill_delta.Delta) return false;
          final inserted = data is String
              ? data.length
              : (data as quill_delta.Delta).length;
          if (controller != null &&
              controller!.document.length - count + inserted >
                  maxDraftCharacters) {
            message(
              'This editor supports up to 250,000 characters. Split a longer draft into parts.',
            );
            return false;
          }
          return true;
        },
      );
      title.addListener(changed);
      changes = document.changes.listen((_) => changed());
      if (widget.original == null) {
        dirty = true;
        generation = 1;
        debounce = Timer(const Duration(milliseconds: 900), () {
          unawaited(save());
        });
      }
    } catch (_) {
      loadError =
          'The saved formatting cannot be safely opened by this version. The original draft has been preserved. You can recover its plain text into a new draft.';
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.inactive ||
        state == AppLifecycleState.paused) {
      if (dirty && loadError == null) unawaited(save());
    }
  }

  void message(String value) {
    if (mounted)
      ScaffoldMessenger.of(
        context,
      ).showSnackBar(SnackBar(content: Text(value)));
  }

  void changed() {
    if (!mounted || loadError != null) return;
    generation++;
    setState(() {
      dirty = true;
      if (!conflict) saveError = null;
    });
    debounce?.cancel();
    debounce = Timer(const Duration(milliseconds: 900), () {
      unawaited(save());
    });
  }

  DraftContent snapshot() {
    final editor = controller!;
    return DraftContent(
      id: id,
      title: title.text,
      body: editor.document.toPlainText(),
      richJson: jsonEncode(editor.document.toDelta().toJson()),
      matterId: matterId,
    );
  }

  Future<bool> save() async {
    debounce?.cancel();
    if (loadError != null || controller == null || conflict) return false;
    if (!dirty) {
      await writer.drain();
      return saveError == null;
    }
    final capturedGeneration = generation;
    late final DraftContent content;
    try {
      content = snapshot();
      content.validate();
    } on FormatException catch (error) {
      if (mounted) setState(() => saveError = error.message);
      return false;
    }
    pendingSaves++;
    if (mounted) setState(() => saving = true);
    try {
      final timestamp = await writer.save(content);
      if (mounted)
        setState(() {
          savedAt = timestamp;
          if (capturedGeneration == generation) {
            dirty = false;
            saveError = null;
          }
        });
      return capturedGeneration == generation;
    } on DraftChangedException {
      if (mounted)
        setState(() {
          conflict = true;
          saveError =
              'This draft changed outside the editor. Your changes are still here. Save them as a new draft.';
        });
      return false;
    } catch (_) {
      if (mounted)
        setState(
          () => saveError =
              'Changes are not saved yet. Check available storage and retry before closing.',
        );
      return false;
    } finally {
      pendingSaves--;
      if (mounted) setState(() => saving = pendingSaves > 0);
    }
  }

  Future<void> saveCopy() async {
    await writer.drain();
    if (!mounted) return;
    debounce?.cancel();
    id = const Uuid().v4();
    writer = DraftWriter(widget.database);
    final name = '${title.text} (copy)';
    title.text = name.length > 180 ? name.substring(0, 180) : name;
    setState(() {
      conflict = false;
      dirty = true;
      savedAt = null;
      generation++;
    });
    if (await save())
      message(
        'Your changes were saved as a new draft. The other draft is unchanged.',
      );
  }

  Future<void> exitEditor() async {
    if (exiting) return;
    exiting = true;
    var close = loadError != null || !dirty;
    if (!close) close = await save();
    if (!close && mounted) {
      close =
          await showDialog<bool>(
            context: context,
            builder: (dialog) => AlertDialog(
              title: const Text('Changes are not saved'),
              content: const Text(
                'Keep editing to retry or export a copy. Closing now discards changes made since the last successful save.',
              ),
              actions: [
                TextButton(
                  onPressed: () => Navigator.pop(dialog, false),
                  child: const Text('Keep editing'),
                ),
                TextButton(
                  onPressed: () => Navigator.pop(dialog, true),
                  child: const Text('Discard unsaved changes'),
                ),
              ],
            ),
          ) ??
          false;
    }
    if (close && mounted) {
      debounce?.cancel();
      await writer.drain();
      if (mounted) {
        setState(() => allowPop = true);
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (mounted) Navigator.pop(context);
        });
      }
    } else {
      exiting = false;
    }
  }

  Future<void> preview() async {
    if (controller == null) return;
    await save();
    if (!mounted) return;
    final content = snapshot();
    try {
      content.validate();
    } on FormatException catch (error) {
      message(error.message);
      return;
    }
    if (dirty)
      message(
        'The preview uses your current text. This editing copy has not been saved to the database yet.',
      );
    await Navigator.push<void>(
      context,
      MaterialPageRoute(
        builder: (_) => ReportPreviewPage(
          title: content.title,
          body: content.body,
          richJson: content.richJson,
          chamber: widget.chamber,
        ),
      ),
    );
  }

  Future<void> recoverPlainText() async {
    final body = widget.original?['body'] as String? ?? '';
    if (body.length > maxDraftCharacters) {
      message(
        'Export the saved formatting or copy a smaller section of the text.',
      );
      return;
    }
    final name = '${title.text} (recovered copy)';
    await Navigator.pushReplacement<void, void>(
      context,
      MaterialPageRoute(
        builder: (_) => DraftEditorPage(
          database: widget.database,
          chamber: widget.chamber,
          matters: widget.matters,
          initialMatterId: matterId,
          template: DraftTemplate(
            name.length > 180 ? name.substring(0, 180) : name,
            body,
          ),
        ),
      ),
    );
  }

  Future<void> exportRecovery() async {
    try {
      await saveExport(
        Uint8List.fromList(
          utf8.encode(widget.original?['rich_json'] as String? ?? ''),
        ),
        '${title.text}-original-formatting',
        'json',
      );
    } catch (_) {
      message(
        'The original formatting could not be exported. It remains saved in the database.',
      );
    }
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    debounce?.cancel();
    unawaited(changes?.cancel());
    title.removeListener(changed);
    title.dispose();
    controller?.dispose();
    editorFocus.dispose();
    editorScroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final editor = controller;
    final status = saving
        ? 'Saving…'
        : dirty
        ? 'Unsaved changes'
        : savedAt == null
        ? 'New draft'
        : 'Saved on this device';
    return PopScope<void>(
      canPop: allowPop,
      onPopInvokedWithResult: (didPop, result) {
        if (!didPop) unawaited(exitEditor());
      },
      child: CallbackShortcuts(
        bindings: {
          const SingleActivator(LogicalKeyboardKey.keyS, control: true): () {
            unawaited(save());
          },
        },
        child: Scaffold(
          appBar: AppBar(
            leading: IconButton(
              onPressed: exitEditor,
              tooltip: 'Close editor',
              icon: const Icon(Icons.arrow_back),
            ),
            title: const Text('Draft editor'),
            actions: [
              if (loadError == null) ...[
                IconButton(
                  onPressed: saving
                      ? null
                      : () {
                          unawaited(save());
                        },
                  tooltip: 'Save now',
                  icon: const Icon(Icons.save_outlined),
                ),
                IconButton(
                  onPressed: preview,
                  tooltip: 'Review, Word and PDF',
                  icon: const Icon(Icons.ios_share),
                ),
              ],
            ],
          ),
          body: loadError != null
              ? ListView(
                  padding: const EdgeInsets.all(20),
                  children: [
                    Text(
                      title.text,
                      style: Theme.of(context).textTheme.headlineSmall,
                    ),
                    const SizedBox(height: 16),
                    Text(loadError!),
                    const SizedBox(height: 12),
                    Wrap(
                      spacing: 8,
                      runSpacing: 8,
                      children: [
                        FilledButton(
                          onPressed: recoverPlainText,
                          child: const Text(
                            'Recover as a new plain-text draft',
                          ),
                        ),
                        OutlinedButton(
                          onPressed: exportRecovery,
                          child: const Text('Save original formatting'),
                        ),
                      ],
                    ),
                    const SizedBox(height: 20),
                    SelectableText(widget.original?['body'] as String? ?? ''),
                  ],
                )
              : Column(
                  children: [
                    Padding(
                      padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
                      child: Column(
                        children: [
                          TextField(
                            key: const ValueKey('draft-title'),
                            controller: title,
                            maxLength: 180,
                            decoration: const InputDecoration(
                              labelText: 'Draft title',
                              counterText: '',
                            ),
                          ),
                          const SizedBox(height: 8),
                          Row(
                            children: [
                              Expanded(
                                child: DropdownButtonFormField<String>(
                                  initialValue: matterId ?? '',
                                  isExpanded: true,
                                  decoration: const InputDecoration(
                                    labelText: 'Linked case',
                                  ),
                                  items: [
                                    const DropdownMenuItem(
                                      value: '',
                                      child: Text('No linked case'),
                                    ),
                                    for (final item in widget.matters)
                                      DropdownMenuItem(
                                        value: item['id'] as String,
                                        child: Text(
                                          '${item['number']} · ${item['title']}',
                                          overflow: TextOverflow.ellipsis,
                                        ),
                                      ),
                                  ],
                                  onChanged: (value) {
                                    matterId = value == '' ? null : value;
                                    changed();
                                  },
                                ),
                              ),
                              const SizedBox(width: 12),
                              Flexible(
                                child: Text(
                                  status,
                                  style: Theme.of(
                                    context,
                                  ).textTheme.labelMedium,
                                ),
                              ),
                            ],
                          ),
                        ],
                      ),
                    ),
                    if (saveError != null)
                      MaterialBanner(
                        content: Text(saveError!),
                        actions: [
                          if (conflict)
                            TextButton(
                              onPressed: saveCopy,
                              child: const Text('Save as new draft'),
                            )
                          else
                            TextButton(
                              onPressed: () {
                                unawaited(save());
                              },
                              child: const Text('Retry'),
                            ),
                        ],
                      ),
                    quill.QuillSimpleToolbar(
                      controller: editor!,
                      config: const quill.QuillSimpleToolbarConfig(
                        multiRowsDisplay: false,
                        showFontFamily: false,
                        showFontSize: false,
                        showInlineCode: false,
                        showBackgroundColorButton: false,
                        showAlignmentButtons: true,
                        showListCheck: false,
                        showCodeBlock: false,
                        showQuote: false,
                        showIndent: false,
                        showLink: false,
                        showSubscript: false,
                        showSuperscript: false,
                      ),
                    ),
                    const Divider(height: 1),
                    Expanded(
                      child: Align(
                        alignment: Alignment.topCenter,
                        child: Container(
                          constraints: const BoxConstraints(maxWidth: 900),
                          color: Theme.of(context).colorScheme.surface,
                          child: quill.QuillEditor(
                            controller: editor,
                            focusNode: editorFocus,
                            scrollController: editorScroll,
                            config: quill.QuillEditorConfig(
                              expands: true,
                              padding: const EdgeInsets.all(24),
                              placeholder:
                                  'Write your draft in English, मराठी or हिन्दी…',
                              onLaunchUrl: (url) async {
                                try {
                                  await launchUrl(
                                    browserAddress(url),
                                    mode: LaunchMode.externalApplication,
                                  );
                                } catch (_) {
                                  message(
                                    'Only an HTTPS website link can be opened from a draft.',
                                  );
                                }
                              },
                            ),
                          ),
                        ),
                      ),
                    ),
                    const SafeArea(
                      top: false,
                      child: Padding(
                        padding: EdgeInsets.all(6),
                        child: Text(
                          'Text from other apps is pasted as plain text. Formatting is saved in this draft.',
                          style: TextStyle(fontSize: 11),
                        ),
                      ),
                    ),
                  ],
                ),
        ),
      ),
    );
  }
}
