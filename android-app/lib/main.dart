import 'package:flutter/material.dart';

import 'models.dart';
import 'screens/app_shell.dart';
import 'screens/onboarding.dart';
import 'services/anthropic.dart';
import 'services/billing.dart';
import 'store.dart';
import 'theme.dart';

const kScreenshot = bool.fromEnvironment('SCREENSHOT');

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  runApp(const DawnlistApp());
}

class DawnlistApp extends StatefulWidget {
  const DawnlistApp({super.key});

  @override
  State<DawnlistApp> createState() => _DawnlistAppState();
}

class _DawnlistAppState extends State<DawnlistApp> {
  final DawnStore _store = DawnStore();
  final Billing _billing = Billing();
  bool _ready = false;

  @override
  void initState() {
    super.initState();
    _boot();
  }

  Future<void> _boot() async {
    await _store.load();
    if (kScreenshot) {
      await _seedScreenshot();
    }
    await _billing.start();
    if (mounted) setState(() => _ready = true);
  }

  Future<void> _seedScreenshot() async {
    _store.onboardingDone = true;
    _store.aim =
        'Revenue, commercial or asset-management roles in London hospitality. No agency, no five-day office.';
    _store.cvText = 'Revenue manager. Hotels and a London landlord.';
    await _store.loadSampleIfEmpty();
    await Anthropic().assess(
      apiKey: '',
      aim: _store.aim,
      cvText: _store.cvText,
      jobs: _store.jobs,
    );
    for (final j in List.of(_store.jobs)) {
      await _store.upsertJob(j);
    }
    if (_store.shortlist.isNotEmpty) {
      await _store.pursue(_store.shortlist.first);
    }
    await _store.recordRun(RunReport(
      arrived: 8,
      deduped: 0,
      screened: 8,
      shortlisted: _store.shortlist.length,
      rejected: _store.rejected.length,
      message: 'Sample run. Connect a mailbox to read your own alerts.',
    ));
  }

  @override
  void dispose() {
    _store.dispose();
    _billing.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Dawnlist',
      debugShowCheckedModeBanner: false,
      theme: Dawn.theme(),
      home: !_ready
          ? const Scaffold(
              backgroundColor: Dawn.cream,
              body: Center(child: CircularProgressIndicator(color: Dawn.teal)),
            )
          : LayoutBuilder(
              builder: (context, box) {
                if (box.maxWidth < 600) {
                  return const _TabletOnly();
                }
                if (!_store.onboardingDone) {
                  return Onboarding(
                    store: _store,
                    onDone: () => setState(() {}),
                  );
                }
                return AppShell(store: _store, billing: _billing);
              },
            ),
    );
  }
}

class _TabletOnly extends StatelessWidget {
  const _TabletOnly();

  @override
  Widget build(BuildContext context) {
    return const Scaffold(
      backgroundColor: Dawn.cream,
      body: Center(
        child: Padding(
          padding: EdgeInsets.all(32),
          child: Text(
            'Dawnlist is made for tablets. Open it on a screen 600 dp wide or more.',
            textAlign: TextAlign.center,
            style: TextStyle(color: Dawn.teal, fontSize: 18, height: 1.4),
          ),
        ),
      ),
    );
  }
}
