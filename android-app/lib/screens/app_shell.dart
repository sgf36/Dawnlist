import 'package:flutter/material.dart';

import '../services/billing.dart';
import '../store.dart';
import '../theme.dart';
import 'board_page.dart';
import 'run_page.dart';
import 'settings_page.dart';
import 'shortlist_page.dart';

class AppShell extends StatefulWidget {
  const AppShell({super.key, required this.store, required this.billing});

  final DawnStore store;
  final Billing billing;

  @override
  State<AppShell> createState() => _AppShellState();
}

const kScreenshotPage = String.fromEnvironment('SCREENSHOT_PAGE');

class _AppShellState extends State<AppShell> {
  int _index = switch (kScreenshotPage) {
    'shortlist' => 1,
    'board' => 2,
    'settings' => 3,
    _ => 0,
  };

  @override
  Widget build(BuildContext context) {
    final pages = [
      RunPage(store: widget.store, billing: widget.billing),
      ShortlistPage(store: widget.store),
      BoardPage(store: widget.store),
      SettingsPage(store: widget.store, billing: widget.billing),
    ];
    return Scaffold(
      body: Row(
        children: [
          NavigationRail(
            selectedIndex: _index,
            onDestinationSelected: (i) => setState(() => _index = i),
            labelType: NavigationRailLabelType.all,
            leading: const Padding(
              padding: EdgeInsets.symmetric(vertical: 24),
              child: Column(
                children: [
                  Icon(Icons.filter_alt, color: Dawn.gold, size: 32),
                  SizedBox(height: 8),
                  Text('Dawnlist',
                      style: TextStyle(
                        color: Dawn.cream,
                        fontWeight: FontWeight.w700,
                      )),
                ],
              ),
            ),
            destinations: const [
              NavigationRailDestination(
                icon: Icon(Icons.wb_twilight_outlined),
                selectedIcon: Icon(Icons.wb_twilight),
                label: Text('Run'),
              ),
              NavigationRailDestination(
                icon: Icon(Icons.list_alt_outlined),
                selectedIcon: Icon(Icons.list_alt),
                label: Text('Shortlist'),
              ),
              NavigationRailDestination(
                icon: Icon(Icons.view_column_outlined),
                selectedIcon: Icon(Icons.view_column),
                label: Text('Board'),
              ),
              NavigationRailDestination(
                icon: Icon(Icons.settings_outlined),
                selectedIcon: Icon(Icons.settings),
                label: Text('Settings'),
              ),
            ],
          ),
          const VerticalDivider(width: 1, color: Dawn.line),
          Expanded(
            child: AnimatedBuilder(
              animation: Listenable.merge([widget.store, widget.billing]),
              builder: (context, _) => pages[_index],
            ),
          ),
        ],
      ),
    );
  }
}
