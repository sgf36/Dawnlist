import 'package:flutter/material.dart';

import '../services/secrets.dart';
import '../store.dart';
import '../theme.dart';

class Onboarding extends StatefulWidget {
  const Onboarding({super.key, required this.store, required this.onDone});

  final DawnStore store;
  final VoidCallback onDone;

  @override
  State<Onboarding> createState() => _OnboardingState();
}

class _OnboardingState extends State<Onboarding> {
  final _aim = TextEditingController();
  final _cv = TextEditingController();
  final _key = TextEditingController();
  int _step = 0;
  final _secrets = Secrets();

  @override
  void initState() {
    super.initState();
    _aim.text = widget.store.aim;
    _cv.text = widget.store.cvText;
  }

  @override
  void dispose() {
    _aim.dispose();
    _cv.dispose();
    _key.dispose();
    super.dispose();
  }

  Future<void> _finish() async {
    widget.store.aim = _aim.text.trim();
    widget.store.cvText = _cv.text.trim();
    widget.store.onboardingDone = true;
    if (_key.text.trim().isNotEmpty) {
      await _secrets.setApiKey(_key.text.trim());
    }
    await widget.store.loadSampleIfEmpty();
    await widget.store.save();
    widget.onDone();
  }

  @override
  Widget build(BuildContext context) {
    final pages = [_welcome(), _depends(), _aimPage(), _cvPage(), _done()];
    return Scaffold(
      backgroundColor: Dawn.cream,
      body: SafeArea(
        child: Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 720),
            child: Padding(
              padding: const EdgeInsets.all(32),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Text('Dawnlist',
                      style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                            color: Dawn.teal,
                            fontWeight: FontWeight.w700,
                          )),
                  const SizedBox(height: 8),
                  LinearProgressIndicator(
                    value: (_step + 1) / pages.length,
                    color: Dawn.gold,
                    backgroundColor: Dawn.line,
                  ),
                  const SizedBox(height: 24),
                  Expanded(child: pages[_step]),
                  Row(
                    children: [
                      if (_step > 0)
                        TextButton(
                          onPressed: () => setState(() => _step--),
                          child: const Text('Back'),
                        ),
                      const Spacer(),
                      FilledButton(
                        onPressed: () {
                          if (_step < pages.length - 1) {
                            setState(() => _step++);
                          } else {
                            _finish();
                          }
                        },
                        child: Text(_step == pages.length - 1 ? 'Open Dawnlist' : 'Continue'),
                      ),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _welcome() => const _Block(
        title: 'A shortlist from the alerts you already get',
        body:
            'Dawnlist is built for tablets. You save searches on the job boards you use, have them email you, and file those emails into one folder. Dawnlist reads that folder — read-only — and hands you a ranked shortlist.\n\nIt never sends anything and never applies for you: what to do with the shortlist is up to you.',
      );

  Widget _depends() => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const _Block(
            title: 'Before you buy — what Dawnlist depends on',
            body:
                'Dawnlist uses generative AI to read postings and judge them against your brief. It runs on your own Anthropic API key. Anthropic bills you directly — typically a few pounds a month. Dawnlist takes no cut.\n\nA Google Play subscription unlocks the mailbox run. Sample postings are here so you can see the shortlist and the board first.',
          ),
          const SizedBox(height: 16),
          TextField(
            controller: _key,
            obscureText: true,
            decoration: const InputDecoration(
              labelText: 'Anthropic API key (optional for now)',
              hintText: 'sk-ant-…',
            ),
          ),
        ],
      );

  Widget _aimPage() => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const _Block(
            title: 'What you are looking for',
            body:
                'A few sentences is enough: the kind of role, the city, what you will not take. Dawnlist judges every posting against this.',
          ),
          const SizedBox(height: 16),
          Expanded(
            child: TextField(
              controller: _aim,
              maxLines: null,
              expands: true,
              textAlignVertical: TextAlignVertical.top,
              decoration: const InputDecoration(
                hintText: 'e.g. Revenue or commercial roles in London hospitality. No agency, no five-day office.',
              ),
            ),
          ),
        ],
      );

  Widget _cvPage() => Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const _Block(
            title: 'Paste a CV',
            body:
                'Dawnlist judges each posting against your aim and this CV. It is kept on the tablet; on each run, the first 2,500 characters go to Anthropic with the postings, on your own API key.',
          ),
          const SizedBox(height: 16),
          Expanded(
            child: TextField(
              controller: _cv,
              maxLines: null,
              expands: true,
              textAlignVertical: TextAlignVertical.top,
              decoration: const InputDecoration(hintText: 'Paste plain text from a CV'),
            ),
          ),
        ],
      );

  Widget _done() => const _Block(
        title: 'A sample shortlist is ready',
        body:
            'Eight invented postings are loaded so you can see how a run looks. Connect a mailbox in Settings when you want Dawnlist to read your own job alerts. Subscribe in Settings to run against that folder.\n\nNothing in your mailbox is moved, deleted or marked as read.',
      );
}

class _Block extends StatelessWidget {
  const _Block({required this.title, required this.body});
  final String title;
  final String body;

  @override
  Widget build(BuildContext context) {
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(title,
            style: Theme.of(context).textTheme.titleLarge?.copyWith(
                  color: Dawn.teal,
                  fontWeight: FontWeight.w600,
                )),
        const SizedBox(height: 12),
        Text(body, style: Theme.of(context).textTheme.bodyLarge?.copyWith(height: 1.45)),
      ],
    );
  }
}
