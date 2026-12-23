import 'package:flutter/material.dart';
import 'package:intl/intl.dart';

import '../models.dart';
import '../store.dart';
import '../theme.dart';

class BoardPage extends StatelessWidget {
  const BoardPage({super.key, required this.store});
  final DawnStore store;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(20, 20, 20, 8),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Board',
              style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                    color: Dawn.teal,
                    fontWeight: FontWeight.w700,
                  )),
          const SizedBox(height: 4),
          const Text(
            'Every company you pursue. Follow-up dates never land on a Monday or a Friday.',
            style: TextStyle(color: Dawn.mute),
          ),
          const SizedBox(height: 16),
          Expanded(
            child: store.companies.isEmpty
                ? const Center(
                    child: Text('Pursue a shortlist posting and it appears here.'),
                  )
                : ListView(
                    scrollDirection: Axis.horizontal,
                    children: [
                      for (final stage in Stage.values)
                        _Column(store: store, stage: stage),
                    ],
                  ),
          ),
        ],
      ),
    );
  }
}

class _Column extends StatelessWidget {
  const _Column({required this.store, required this.stage});
  final DawnStore store;
  final Stage stage;

  @override
  Widget build(BuildContext context) {
    final items = store.companies.where((c) => c.stage == stage).toList();
    return SizedBox(
      width: 280,
      child: Card(
        margin: const EdgeInsets.only(right: 12, bottom: 12),
        child: Padding(
          padding: const EdgeInsets.all(12),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(_label(stage),
                  style: const TextStyle(
                    color: Dawn.teal,
                    fontWeight: FontWeight.w700,
                  )),
              const SizedBox(height: 8),
              Expanded(
                child: ListView(
                  children: [
                    for (final c in items)
                      Card(
                        child: ListTile(
                          title: Text(c.name),
                          subtitle: Text(c.nextDue == null
                              ? 'No date due'
                              : DateFormat.MMMd().format(c.nextDue!)),
                          onTap: () => _advance(context, c),
                        ),
                      ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _advance(BuildContext context, Company c) async {
    final next = await showDialog<Stage>(
      context: context,
      builder: (context) => SimpleDialog(
        title: Text(c.name),
        children: [
          for (final s in Stage.values)
            SimpleDialogOption(
              onPressed: () => Navigator.pop(context, s),
              child: Text(_label(s)),
            ),
        ],
      ),
    );
    if (next != null) await store.setStage(c, next);
  }

  String _label(Stage s) {
    switch (s) {
      case Stage.watching:
        return 'Watching';
      case Stage.outreach:
        return 'Outreach';
      case Stage.conversation:
        return 'Conversation';
      case Stage.interview:
        return 'Interview';
      case Stage.offer:
        return 'Offer';
      case Stage.parked:
        return 'Parked';
    }
  }
}
