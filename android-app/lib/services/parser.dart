import '../models.dart';

/// Pull a posting out of a job-alert email. Deliberately conservative:
/// title and company from the subject, the first http(s) URL from the body.
class AlertParser {
  static Job parse({
    required String id,
    required String subject,
    required String body,
    String from = '',
  }) {
    var title = subject.trim();
    var company = '';
    final at = RegExp(r'\s+(?:at|@)\s+(.+)$', caseSensitive: false);
    final dash = RegExp(r'\s+[–—|-]\s+(.+)$');
    final mAt = at.firstMatch(title);
    if (mAt != null) {
      company = mAt.group(1)!.trim();
      title = title.substring(0, mAt.start).trim();
    } else {
      final mDash = dash.firstMatch(title);
      if (mDash != null) {
        company = mDash.group(1)!.trim();
        title = title.substring(0, mDash.start).trim();
      }
    }
    company = company.replaceAll(RegExp(r'\s+[\(\[].*$'), '').trim();
    if (company.isEmpty && from.contains('@')) {
      company = from.split('@').last.split('.').first;
    }
    final url = RegExp(r'https?://[^\s>]+').firstMatch(body)?.group(0) ?? '';
    return Job(
      id: id,
      title: title.isEmpty ? '(no subject)' : title,
      company: company.isEmpty ? 'Unknown' : company,
      url: url.replaceAll(RegExp(r'[>\.,]+$'), ''),
      source: from,
      body: body.trim(),
    );
  }
}
