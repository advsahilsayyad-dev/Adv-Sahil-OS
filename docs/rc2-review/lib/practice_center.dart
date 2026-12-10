import 'dart:async';
import 'package:flutter/material.dart';
import 'package:sqflite/sqflite.dart';
import 'practice_search.dart';
import 'ui.dart';

class PracticeCenterPage extends StatefulWidget {
  const PracticeCenterPage({
    super.key, required this.database, required this.isCurrent,
    required this.openHit, this.initialTab = 0,
  });
  final Database database;
  final bool Function() isCurrent;
  final Future<void> Function(PracticeHit) openHit;
  final int initialTab;

  @override
  State<PracticeCenterPage> createState() => _PracticeCenterPageState();
}

class _PracticeCenterPageState extends State<PracticeCenterPage> {
  final search = TextEditingController();
  PracticeResults deadlines = const PracticeResults([]);
  PracticeResults results = const PracticeResults([]);
  bool loadingDeadlines = true, searching = false, searched = false, opening = false;
  String? deadlineError, searchError;
  int deadlineGeneration = 0, searchGeneration = 0;
  bool get active => mounted && widget.isCurrent();

  @override
  void initState() {
    super.initState();
    unawaited(loadDeadlines());
  }

  @override
  void dispose() {
    search.dispose();
    super.dispose();
  }

  Future<void> loadDeadlines() async {
    if (!active) return;
    final generation = ++deadlineGeneration;
    setState(() {
      loadingDeadlines = true;
      deadlineError = null;
    });
    try {
      final data = await practiceDeadlines(widget.database, DateTime.now());
      if (active && generation == deadlineGeneration) setState(() => deadlines = data);
    } catch (_) {
      if (active && generation == deadlineGeneration) {
        setState(() => deadlineError = 'Could not read deadlines. Retry.');
      }
    } finally {
      if (mounted && generation == deadlineGeneration) setState(() => loadingDeadlines = false);
    }
  }

  void queryChanged(String _) {
    searchGeneration++;
    setState(() {
      results = const PracticeResults([]);
      searched = false;
      searching = false;
      searchError = null;
    });
  }

  Future<void> runSearch() async {
    if (!active || searching) return;
    final query = search.text.trim();
    if (query.isEmpty) return;
    final generation = ++searchGeneration;
    FocusManager.instance.primaryFocus?.unfocus();
    setState(() {
      searching = true;
      searched = true;
      searchError = null;
      results = const PracticeResults([]);
    });
    try {
      final data = await searchPracticeRecords(widget.database, query);
      if (active && generation == searchGeneration) setState(() => results = data);
    } catch (_) {
      if (active && generation == searchGeneration) {
        setState(() => searchError = 'Search could not be completed. Retry.');
      }
    } finally {
      if (mounted && generation == searchGeneration) setState(() => searching = false);
    }
  }

  Future<void> open(PracticeHit hit) async {
    if (opening || !active) return;
    setState(() => opening = true);
    try {
      await widget.openHit(hit);
      if (active) {
        await loadDeadlines();
        if (searched) await runSearch();
      }
    } catch (_) {
      if (active) {
        ScaffoldMessenger.of(context).showSnackBar(
          const SnackBar(content: Text('Unable to open this module.')));
      }
    } finally {
      if (mounted) setState(() => opening = false);
    }
  }

  IconData iconFor(PracticeKind kind) => switch (kind) {
    PracticeKind.caseRecord => Icons.work_outline,
    PracticeKind.hearing => Icons.event_outlined,
    PracticeKind.client => Icons.people_outline,
    PracticeKind.draft => Icons.edit_document,
    PracticeKind.document => Icons.folder_open_outlined,
    PracticeKind.task => Icons.task_alt,
    PracticeKind.account => Icons.account_balance_wallet_outlined,
  };

  Widget tile(PracticeHit hit, {bool deadline = false}) {
    final scheme = Theme.of(context).colorScheme;
    final status = deadline ? practiceDeadlineLabel(hit.due, DateTime.now()) : null;
    return Card(child: ListTile(
      leading: Icon(iconFor(hit.kind), color: status == 'Overdue' ? scheme.error : scheme.primary),
      title: Text(hit.title, maxLines: 2, overflow: TextOverflow.ellipsis),
      subtitle: Text(
        [hit.kind.label, hit.detail, if (hit.due != null) hit.due!, if (status != null) status].join(' · '),
        maxLines: 3, overflow: TextOverflow.ellipsis,
      ),
      trailing: const Icon(Icons.chevron_right),
      onTap: opening ? null : () => open(hit),
    ));
  }

  Widget deadlineView() {
    if (loadingDeadlines) return const Center(child: CircularProgressIndicator());
    if (deadlineError != null) {
      return Center(child: Column(mainAxisSize: MainAxisSize.min, children: [
        Text(deadlineError!),
        TextButton(onPressed: loadDeadlines, child: const Text('Retry')),
      ]));
    }
    final now = DateTime.now();
    final overdue = deadlines.hits.where((hit) => practiceDeadlineLabel(hit.due, now) == 'Overdue').length;
    final today = deadlines.hits.where((hit) => practiceDeadlineLabel(hit.due, now) == 'Today').length;
    return ListView.builder(
      padding: const EdgeInsets.all(16),
      itemCount: 1 + (deadlines.hits.isEmpty ? 1 : deadlines.hits.length),
      itemBuilder: (_, index) {
        if (index == 0) {
          return Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: GlassPanel(child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('Your next seven days', style: Theme.of(context).textTheme.titleLarge),
                const SizedBox(height: 8),
                Text('$overdue overdue · $today today · ${deadlines.hits.length} shown'),
                const SizedBox(height: 8),
                const Text('Pending hearings and open office tasks, including older unresolved dates. Verify dates against official court records.'),
                if (deadlines.truncated) const Text('Results are limited. Open the full diary or office module for all records.'),
              ],
            )),
          );
        }
        if (deadlines.hits.isEmpty) {
          return const Padding(padding: EdgeInsets.all(16), child: Text('No dated pending records in this window.'));
        }
        return tile(deadlines.hits[index - 1], deadline: true);
      },
    );
  }

  Widget searchHeader() => Padding(
    padding: const EdgeInsets.fromLTRB(4, 4, 4, 12),
    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: [
      TextField(
        controller: search, maxLength: 120, textInputAction: TextInputAction.search,
        decoration: InputDecoration(labelText: tr('Search workspace'), prefixIcon: const Icon(Icons.search)),
        onChanged: queryChanged, onSubmitted: (_) => runSearch(),
      ),
      FilledButton.icon(
        onPressed: searching || search.text.trim().isEmpty ? null : runSearch,
        icon: const Icon(Icons.search), label: Text(tr('Search')),
      ),
      const SizedBox(height: 8),
      const Text('Search locally saved cases, hearings, clients, draft text, document metadata, tasks and accounts. Document contents are not indexed. Results open the case or relevant module.'),
      if (results.truncated) const Text('Some categories have more results. Refine your search.'),
    ]),
  );

  Widget searchView() => ListView.builder(
    padding: const EdgeInsets.fromLTRB(12, 12, 12, 20),
    keyboardDismissBehavior: ScrollViewKeyboardDismissBehavior.onDrag,
    itemCount: 1 + (results.hits.isEmpty ? 1 : results.hits.length),
    itemBuilder: (_, index) {
      if (index == 0) return searchHeader();
      if (searching) return const Padding(padding: EdgeInsets.all(24), child: Center(child: CircularProgressIndicator()));
      if (searchError != null) return Padding(padding: const EdgeInsets.all(16), child: Text(searchError!));
      if (results.hits.isEmpty) {
        return Padding(padding: const EdgeInsets.all(16), child: Text(searched ? 'No matching records.' : 'Enter a case number, name or other keyword.'));
      }
      return tile(results.hits[index - 1]);
    },
  );

  @override
  Widget build(BuildContext context) => DefaultTabController(
    length: 2, initialIndex: widget.initialTab,
    child: Scaffold(
      appBar: AppBar(
        title: Text(tr('Practice center')),
        actions: [IconButton(tooltip: 'Refresh deadlines',
          onPressed: loadingDeadlines || opening ? null : loadDeadlines,
          icon: const Icon(Icons.refresh))],
        bottom: TabBar(tabs: [
          Tab(icon: const Icon(Icons.calendar_month_outlined), text: tr('Deadlines')),
          Tab(icon: const Icon(Icons.search), text: tr('Search')),
        ]),
      ),
      body: WorkspaceBackground(child: TabBarView(children: [deadlineView(), searchView()])),
    ),
  );
}
