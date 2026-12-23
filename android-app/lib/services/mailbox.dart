import 'package:enough_mail/enough_mail.dart';

import '../models.dart';
import 'parser.dart';

class MailboxConfig {
  MailboxConfig({
    required this.host,
    required this.port,
    required this.user,
    required this.password,
    this.folder = 'INBOX',
  });

  final String host;
  final int port;
  final String user;
  final String password;
  final String folder;
}

class MailboxService {
  /// Connect, list folders, disconnect. Read-only.
  Future<List<String>> listFolders(MailboxConfig cfg) async {
    final client = ImapClient(isLogEnabled: false);
    try {
      await client.connectToServer(cfg.host, cfg.port, isSecure: true);
      await client.login(cfg.user, cfg.password);
      final result = await client.listMailboxes();
      return result.map((m) => m.path).toList()..sort();
    } finally {
      try {
        await client.logout();
      } catch (_) {}
    }
  }

  /// Fetch the most recent messages from the chosen folder.
  /// Nothing is flagged, moved or deleted.
  Future<List<Job>> fetchAlerts(MailboxConfig cfg, {int limit = 40}) async {
    final client = ImapClient(isLogEnabled: false);
    try {
      await client.connectToServer(cfg.host, cfg.port, isSecure: true);
      await client.login(cfg.user, cfg.password);
      await client.selectMailboxByPath(cfg.folder);
      final fetch = await client.fetchRecentMessages(
        messageCount: limit,
        criteria: 'BODY.PEEK[]',
      );
      final jobs = <Job>[];
      for (final msg in fetch.messages) {
        final id = msg.uid?.toString() ??
            '${msg.guid ?? msg.decodeSubject()}-${msg.decodeDate()}';
        final subject = msg.decodeSubject() ?? '';
        final body = msg.decodeTextPlainPart()?.trim() ??
            msg.decodeTextHtmlPart() ??
            '';
        final from = msg.from?.isNotEmpty == true
            ? msg.from!.first.email
            : '';
        jobs.add(AlertParser.parse(
          id: 'imap-$id',
          subject: subject,
          body: body,
          from: from,
        ));
      }
      return jobs;
    } finally {
      try {
        await client.logout();
      } catch (_) {}
    }
  }
}
