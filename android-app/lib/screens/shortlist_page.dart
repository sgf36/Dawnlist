import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../models.dart';
import '../store.dart';
import '../theme.dart';

class ShortlistPage extends StatefulWidget {
  const ShortlistPage({super.key, required this.store});
  final DawnStore store;

  @override
  State<ShortlistPage> createState() => _ShortlistPageState();
}

class _ShortlistPageState extends State<ShortlistPage> {
  Job? _selected;
  bool _showRejected = false;

  @override
  Widget build(BuildContext context) {
    final list = _showRejected ? widget.store.rejected : widget.store.shortlist;
    _selected ??= list.isNotEmpty ? list.first : null;
    return Row(
      children: [
        SizedBox(
          width: 360,
          child: Column(
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(20, 20, 20, 8),
                child: Row(
                  children: [
                    Expanded(
                      child: Text(_showRejected ? 'Set aside' : 'Shortlist',
                          style: Theme.of(context).textTheme.titleLarge?.copyWith(
                                color: Dawn.teal,
                                fontWeight: FontWeight.w700,
                              )),
                    ),
                    FilterChip(
                      label: const Text('Rejections'),
                      selected: _showRejected,
                      onSelected: (v) => setState(() {
                        _showRejected = v;
                        _selected = null;
                      }),
                    ),
                  ],
                ),
              ),
              Expanded(
                child: list.isEmpty
                    ? const Center(child: Text('Nothing here yet. Run today\'s alerts.'))
                    : ListView.builder(
                        itemCount: list.length,
                        itemBuilder: (context, i) {
                          final job = list[i];
                          final selected = _selected?.id == job.id;
                          return ListTile(
                            selected: selected,
                            selectedTileColor: Dawn.cream,
                            title: Text(job.title),
                            subtitle: Text(job.company),
                            trailing: Text('${job.rank}',
                                style: const TextStyle(color: Dawn.gold, fontWeight: FontWeight.w700)),
                            onTap: () => setState(() => _selected = job),
                          );
                        },
                      ),
              ),
            ],
          ),
        ),
        const VerticalDivider(width: 1, color: Dawn.line),
        Expanded(
          child: _selected == null
              ? const Center(child: Text('Choose a posting'))
              : _Detail(job: _selected!, store: widget.store),
        ),
      ],
    );
  }
}

class _Detail extends StatelessWidget {
  const _Detail({required this.job, required this.store});
  final Job job;
  final DawnStore store;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.all(28),
      child: ListView(
        children: [
          Text(job.title,
              style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                    color: Dawn.teal,
                    fontWeight: FontWeight.w700,
                  )),
          const SizedBox(height: 6),
          Text('${job.company}${job.location.isEmpty ? '' : ' · ${job.location}'}',
              style: Theme.of(context).textTheme.titleMedium),
          const SizedBox(height: 16),
          if (job.reason.isNotEmpty)
            Container(
              padding: const EdgeInsets.all(16),
              decoration: BoxDecoration(
                color: job.verdict == Verdict.rejected
                    ? Dawn.reject.withValues(alpha: 0.08)
                    : Dawn.accept.withValues(alpha: 0.08),
                borderRadius: BorderRadius.circular(10),
              ),
              child: Text(job.reason, style: const TextStyle(height: 1.4)),
            ),
          const SizedBox(height: 16),
          Text(job.body.isEmpty ? 'No body on this alert.' : job.body,
              style: const TextStyle(height: 1.45)),
          const SizedBox(height: 24),
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: [
              FilledButton.icon(
                onPressed: () => store.pursue(job),
                icon: const Icon(Icons.flag_outlined),
                label: const Text('Pursue on the board'),
              ),
              FilledButton.tonal(
                onPressed: () => store.reject(job, 'You set this aside.'),
                child: const Text('Set aside'),
              ),
              if (job.url.isNotEmpty)
                TextButton.icon(
                  onPressed: () => launchUrl(Uri.parse(job.url)),
                  icon: const Icon(Icons.open_in_new),
                  label: const Text('Open posting'),
                ),
            ],
          ),
        ],
      ),
    );
  }
}
