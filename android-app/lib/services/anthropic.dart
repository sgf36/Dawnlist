import 'dart:convert';

import 'package:http/http.dart' as http;

import '../models.dart';

class Anthropic {
  static const model = 'claude-sonnet-4-20250514';

  Future<void> assess({
    required String apiKey,
    required String aim,
    required String cvText,
    required List<Job> jobs,
  }) async {
    if (apiKey.trim().isEmpty) {
      _heuristic(aim, jobs);
      return;
    }
    try {
      await _model(apiKey, aim, cvText, jobs);
    } catch (_) {
      _heuristic(aim, jobs);
    }
  }

  Future<void> _model(
    String apiKey,
    String aim,
    String cvText,
    List<Job> jobs,
  ) async {
    final payload = {
      'model': model,
      'max_tokens': 2000,
      'messages': [
        {
          'role': 'user',
          'content':
              'You judge job postings against a person\'s aim. Return JSON only: '
              '{"verdicts":[{"id":"...","verdict":"shortlist"|"rejected","rank":1,'
              '"reason":"one sentence"}]}. Rank 10 is the strongest shortlist.\n\n'
              'AIM:\n$aim\n\nCV (excerpt):\n${cvText.substring(0, cvText.length.clamp(0, 2500))}\n\n'
              'POSTINGS:\n${jobs.map((j) => 'id=${j.id}\n${j.title} at ${j.company}\n${j.body}').join('\n---\n')}',
        }
      ],
    };
    final r = await http.post(
      Uri.parse('https://api.anthropic.com/v1/messages'),
      headers: {
        'content-type': 'application/json',
        'x-api-key': apiKey,
        'anthropic-version': '2023-06-01',
      },
      body: jsonEncode(payload),
    );
    if (r.statusCode >= 400) {
      throw Exception('Anthropic ${r.statusCode}');
    }
    final body = jsonDecode(r.body) as Map<String, dynamic>;
    final text = ((body['content'] as List).first as Map)['text'] as String;
    final start = text.indexOf('{');
    final end = text.lastIndexOf('}');
    if (start < 0 || end <= start) {
      _heuristic(aim, jobs);
      return;
    }
    final parsed = jsonDecode(text.substring(start, end + 1)) as Map<String, dynamic>;
    final verdicts = (parsed['verdicts'] as List?) ?? [];
    final byId = {for (final j in jobs) j.id: j};
    for (final v in verdicts) {
      final m = Map<String, dynamic>.from(v as Map);
      final job = byId[m['id']];
      if (job == null) continue;
      final name = m['verdict'] as String? ?? 'rejected';
      job.verdict = name == 'shortlist' ? Verdict.shortlist : Verdict.rejected;
      job.rank = m['rank'] as int? ?? 0;
      job.reason = m['reason'] as String? ?? '';
    }
    for (final j in jobs) {
      if (j.verdict == Verdict.unseen) {
        j.verdict = Verdict.rejected;
        j.reason = 'No verdict returned; left off the shortlist.';
      }
    }
  }

  void _heuristic(String aim, List<Job> jobs) {
    final tokens = aim
        .toLowerCase()
        .split(RegExp(r'[^a-z0-9]+'))
        .where((t) => t.length > 3)
        .toSet();
    for (final job in jobs) {
      final hay = '${job.title} ${job.company} ${job.body}'.toLowerCase();
      final hits = tokens.where(hay.contains).length;
      if (tokens.isEmpty) {
        job.verdict = Verdict.shortlist;
        job.rank = 5;
        job.reason = 'No aim set, so this was kept for you to judge.';
      } else if (hits >= 2) {
        job.verdict = Verdict.shortlist;
        job.rank = (hits * 2).clamp(1, 10);
        job.reason = 'Matched $hits words from your aim.';
      } else {
        job.verdict = Verdict.rejected;
        job.reason = 'Did not match the aim you wrote.';
      }
    }
  }
}
