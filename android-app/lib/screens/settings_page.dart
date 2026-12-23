import 'package:flutter/material.dart';
import 'package:url_launcher/url_launcher.dart';

import '../services/billing.dart';
import '../services/mailbox.dart';
import '../services/secrets.dart';
import '../store.dart';
import '../theme.dart';

class SettingsPage extends StatefulWidget {
  const SettingsPage({
    super.key,
    required this.store,
    required this.billing,
  });

  final DawnStore store;
  final Billing billing;

  @override
  State<SettingsPage> createState() => _SettingsPageState();
}

class _SettingsPageState extends State<SettingsPage> {
  final _key = TextEditingController();
  final _host = TextEditingController();
  final _user = TextEditingController();
  final _pass = TextEditingController();
  final _folder = TextEditingController();
  final _secrets = Secrets();
  List<String> _folders = [];
  String _mailStatus = '';
  bool _busy = false;

  @override
  void initState() {
    super.initState();
    _host.text = widget.store.imapHost;
    _user.text = widget.store.imapUser;
    _folder.text = widget.store.imapFolder;
    _secrets.apiKey().then((v) {
      if (mounted) _key.text = v;
    });
  }

  @override
  void dispose() {
    _key.dispose();
    _host.dispose();
    _user.dispose();
    _pass.dispose();
    _folder.dispose();
    super.dispose();
  }

  Future<void> _saveSecrets() async {
    await _secrets.setApiKey(_key.text.trim());
    if (_pass.text.isNotEmpty) {
      await _secrets.setImapPassword(_pass.text);
    }
    widget.store.imapHost = _host.text.trim();
    widget.store.imapUser = _user.text.trim();
    widget.store.imapFolder = _folder.text.trim();
    await widget.store.save();
    if (mounted) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('Saved on this tablet.')),
      );
    }
  }

  Future<void> _listFolders() async {
    setState(() {
      _busy = true;
      _mailStatus = 'Connecting…';
    });
    try {
      if (_pass.text.isNotEmpty) {
        await _secrets.setImapPassword(_pass.text);
      }
      final password = _pass.text.isNotEmpty ? _pass.text : await _secrets.imapPassword();
      final folders = await MailboxService().listFolders(MailboxConfig(
        host: _host.text.trim(),
        port: 993,
        user: _user.text.trim(),
        password: password,
      ));
      setState(() {
        _folders = folders;
        _mailStatus = '${folders.length} folders. Choose the one your alerts are filed into.';
      });
    } catch (e) {
      setState(() => _mailStatus = 'Could not connect. $e');
    } finally {
      setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final price = widget.billing.product?.price ?? '£9.99';
    return ListView(
      padding: const EdgeInsets.all(28),
      children: [
        Text('Settings',
            style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                  color: Dawn.teal,
                  fontWeight: FontWeight.w700,
                )),
        const SizedBox(height: 24),
        _section('Subscription', [
          Text(widget.billing.entitled
              ? 'Subscribed. The whole app is unlocked.'
              : 'One subscription, the whole app. $price a month through Google Play.'),
          const SizedBox(height: 12),
          Wrap(
            spacing: 12,
            children: [
              FilledButton(
                onPressed: widget.billing.entitled ? null : widget.billing.buy,
                child: Text(widget.billing.entitled ? 'Active' : 'Subscribe · $price'),
              ),
              TextButton(
                onPressed: widget.billing.restore,
                child: const Text('Restore purchase'),
              ),
            ],
          ),
          if (widget.billing.error.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(widget.billing.error, style: const TextStyle(color: Dawn.reject)),
            ),
        ]),
        _section('Anthropic API key', [
          const Text(
            'Your key, your bill. Dawnlist takes no cut. Traffic is between you and Anthropic.',
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _key,
            obscureText: true,
            decoration: const InputDecoration(labelText: 'API key', hintText: 'sk-ant-…'),
          ),
        ]),
        _section('Job-alert folder (read-only)', [
          const Text(
            'iCloud, Gmail and Outlook all work with an app-specific password. '
            'Dawnlist never moves, deletes or marks messages as read.',
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _host,
            decoration: const InputDecoration(
              labelText: 'IMAP host',
              hintText: 'imap.mail.me.com',
            ),
          ),
          const SizedBox(height: 8),
          TextField(
            controller: _user,
            decoration: const InputDecoration(labelText: 'Email address'),
          ),
          const SizedBox(height: 8),
          TextField(
            controller: _pass,
            obscureText: true,
            decoration: const InputDecoration(labelText: 'Password or app password'),
          ),
          const SizedBox(height: 8),
          TextField(
            controller: _folder,
            decoration: const InputDecoration(
              labelText: 'Folder',
              hintText: 'Career & Networking',
            ),
          ),
          const SizedBox(height: 12),
          Wrap(
            spacing: 12,
            children: [
              FilledButton.tonal(
                onPressed: _busy ? null : _listFolders,
                child: const Text('List folders'),
              ),
              FilledButton(onPressed: _saveSecrets, child: const Text('Save')),
            ],
          ),
          if (_mailStatus.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 8),
              child: Text(_mailStatus),
            ),
          if (_folders.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Wrap(
                spacing: 8,
                runSpacing: 8,
                children: [
                  for (final f in _folders.take(40))
                    ActionChip(
                      label: Text(f),
                      onPressed: () => setState(() => _folder.text = f),
                    ),
                ],
              ),
            ),
        ]),
        _section('Report AI-generated content', [
          const Text(
            'Verdicts are generated by AI. If something is inappropriate, '
            'offensive or plainly wrong, tell us. A person reads it.',
          ),
          const SizedBox(height: 12),
          TextButton.icon(
            onPressed: () => launchUrl(Uri.parse(
              'mailto:Apps@spencerfields.com?subject=Dawnlist%20AI%20content%20report',
            )),
            icon: const Icon(Icons.flag_outlined),
            label: const Text('Email Apps@spencerfields.com'),
          ),
        ]),
        _section('Privacy', [
          TextButton(
            onPressed: () =>
                launchUrl(Uri.parse('https://dawnlist.spencerfields.com/privacy.html')),
            child: const Text('Privacy policy'),
          ),
          const Text('Dawnlist 2.0.0  ·  Tablets  ·  com.spencerfields.dawnlist'),
        ]),
      ],
    );
  }

  Widget _section(String title, List<Widget> children) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 28),
      child: Card(
        child: Padding(
          padding: const EdgeInsets.all(20),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(title,
                  style: const TextStyle(
                    color: Dawn.teal,
                    fontWeight: FontWeight.w700,
                    fontSize: 18,
                  )),
              const SizedBox(height: 10),
              ...children,
            ],
          ),
        ),
      ),
    );
  }
}
