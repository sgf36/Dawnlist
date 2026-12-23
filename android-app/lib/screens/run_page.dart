import 'package:flutter/material.dart';

import '../models.dart';
import '../services/anthropic.dart';
import '../services/billing.dart';
import '../services/mailbox.dart';
import '../services/secrets.dart';
import '../store.dart';
import '../theme.dart';

class RunPage extends StatefulWidget {
  const RunPage({
    super.key,
    required this.store,
    required this.billing,
  });

  final DawnStore store;
  final Billing billing;

  @override
  State<RunPage> createState() => _RunPageState();
}

class _RunPageState extends State<RunPage> {
  bool _busy = false;
  String _status = '';

  Future<void> _run({required bool sample}) async {
    setState(() {
      _busy = true;
      _status = sample ? 'Reading sample alerts…' : 'Reading the alert folder…';
    });
    try {
      final store = widget.store;
      List<Job> incoming;
      if (sample) {
        incoming = List.of(store.jobs.isEmpty
            ? []
            : store.jobs.where((j) => j.source == 'sample'));
        if (incoming.isEmpty) {
          await store.loadSampleIfEmpty();
          incoming = List.of(store.jobs);
        }
      } else {
        if (!widget.billing.entitled) {
          setState(() => _status = 'A subscription is needed to read your mailbox.');
          return;
        }
        final secrets = Secrets();
        final password = await secrets.imapPassword();
        if (store.imapHost.isEmpty || store.imapUser.isEmpty || password.isEmpty) {
          setState(() => _status = 'Connect a mailbox in Settings first.');
          return;
        }
        final mail = MailboxService();
        incoming = await mail.fetchAlerts(MailboxConfig(
          host: store.imapHost,
          port: store.imapPort,
          user: store.imapUser,
          password: password,
          folder: store.imapFolder.isEmpty ? 'INBOX' : store.imapFolder,
        ));
      }

      final arrived = incoming.length;
      final seen = store.jobs.map((j) => j.id).toSet();
      final fresh = incoming.where((j) => !seen.contains(j.id)).toList();
      final deduped = arrived - fresh.length;

      setState(() => _status = 'Judging ${fresh.length} postings against your aim…');
      final key = await Secrets().apiKey();
      await Anthropic().assess(
        apiKey: key,
        aim: store.aim,
        cvText: store.cvText,
        jobs: fresh.isEmpty ? incoming : fresh,
      );

      final judged = fresh.isEmpty ? incoming : fresh;
      for (final j in judged) {
        await store.upsertJob(j);
      }
      final shortlisted = judged.where((j) => j.verdict == Verdict.shortlist).length;
      final rejected = judged.where((j) => j.verdict == Verdict.rejected).length;
      await store.recordRun(RunReport(
        arrived: arrived,
        deduped: deduped,
        screened: judged.length,
        shortlisted: shortlisted,
        rejected: rejected,
        message: sample
            ? 'Sample run. Connect a mailbox to read your own alerts.'
            : 'Folder read-only: nothing moved, deleted or marked as read.',
      ));
      setState(() => _status = 'Done. $shortlisted on the shortlist, $rejected set aside.');
    } catch (e) {
      setState(() => _status = 'Could not finish the run. $e');
    } finally {
      setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final report = widget.store.lastRun;
    return Padding(
      padding: const EdgeInsets.all(28),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Today\'s run',
              style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                    color: Dawn.teal,
                    fontWeight: FontWeight.w700,
                  )),
          const SizedBox(height: 8),
          Text(
            'Dawnlist reads one mail folder you choose, judges every posting against your brief, and leaves the rest of your mailbox untouched.',
            style: Theme.of(context).textTheme.bodyLarge?.copyWith(color: Dawn.mute),
          ),
          const SizedBox(height: 24),
          Wrap(
            spacing: 12,
            runSpacing: 12,
            children: [
              FilledButton.icon(
                onPressed: _busy ? null : () => _run(sample: true),
                icon: const Icon(Icons.play_arrow),
                label: const Text('Run sample alerts'),
              ),
              FilledButton.tonalIcon(
                onPressed: _busy ? null : () => _run(sample: false),
                icon: const Icon(Icons.mail_outline),
                label: Text(widget.billing.entitled
                    ? 'Run my alert folder'
                    : 'Subscribe to run your folder'),
              ),
            ],
          ),
          const SizedBox(height: 16),
          if (_busy) const LinearProgressIndicator(color: Dawn.gold),
          if (_status.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Text(_status),
            ),
          const SizedBox(height: 28),
          if (report != null) _Funnel(report: report),
        ],
      ),
    );
  }
}

class _Funnel extends StatelessWidget {
  const _Funnel({required this.report});
  final RunReport report;

  @override
  Widget build(BuildContext context) {
    final cells = [
      ('Arrived', report.arrived),
      ('Already seen', report.deduped),
      ('Judged', report.screened),
      ('Shortlist', report.shortlisted),
      ('Set aside', report.rejected),
    ];
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(20),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text('The funnel',
                style: Theme.of(context).textTheme.titleMedium?.copyWith(color: Dawn.teal)),
            const SizedBox(height: 4),
            Text(report.message, style: const TextStyle(color: Dawn.mute)),
            const SizedBox(height: 16),
            Row(
              children: [
                for (final c in cells)
                  Expanded(
                    child: Column(
                      children: [
                        Text('${c.$2}',
                            style: Theme.of(context).textTheme.headlineSmall?.copyWith(
                                  color: Dawn.gold,
                                  fontWeight: FontWeight.w700,
                                )),
                        const SizedBox(height: 4),
                        Text(c.$1, textAlign: TextAlign.center),
                      ],
                    ),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
