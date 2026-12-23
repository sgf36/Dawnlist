enum Verdict { shortlist, rejected, unseen }

enum Stage {
  watching,
  outreach,
  conversation,
  interview,
  offer,
  parked,
}

class Job {
  Job({
    required this.id,
    required this.title,
    required this.company,
    this.location = '',
    this.url = '',
    this.source = '',
    this.body = '',
    this.verdict = Verdict.unseen,
    this.reason = '',
    this.rank = 0,
    DateTime? seenAt,
  }) : seenAt = seenAt ?? DateTime.now();

  final String id;
  String title;
  String company;
  String location;
  String url;
  String source;
  String body;
  Verdict verdict;
  String reason;
  int rank;
  DateTime seenAt;

  Map<String, dynamic> toJson() => {
        'id': id,
        'title': title,
        'company': company,
        'location': location,
        'url': url,
        'source': source,
        'body': body,
        'verdict': verdict.name,
        'reason': reason,
        'rank': rank,
        'seenAt': seenAt.toIso8601String(),
      };

  factory Job.fromJson(Map<String, dynamic> j) => Job(
        id: j['id'] as String,
        title: j['title'] as String? ?? '',
        company: j['company'] as String? ?? '',
        location: j['location'] as String? ?? '',
        url: j['url'] as String? ?? '',
        source: j['source'] as String? ?? '',
        body: j['body'] as String? ?? '',
        verdict: Verdict.values.firstWhere(
          (v) => v.name == j['verdict'],
          orElse: () => Verdict.unseen,
        ),
        reason: j['reason'] as String? ?? '',
        rank: j['rank'] as int? ?? 0,
        seenAt: DateTime.tryParse(j['seenAt'] as String? ?? '') ?? DateTime.now(),
      );
}

class Company {
  Company({
    required this.id,
    required this.name,
    this.stage = Stage.watching,
    this.notes = '',
    this.nextDue,
    List<String>? log,
  }) : log = log ?? [];

  final String id;
  String name;
  Stage stage;
  String notes;
  DateTime? nextDue;
  List<String> log;

  Map<String, dynamic> toJson() => {
        'id': id,
        'name': name,
        'stage': stage.name,
        'notes': notes,
        'nextDue': nextDue?.toIso8601String(),
        'log': log,
      };

  factory Company.fromJson(Map<String, dynamic> j) => Company(
        id: j['id'] as String,
        name: j['name'] as String? ?? '',
        stage: Stage.values.firstWhere(
          (s) => s.name == j['stage'],
          orElse: () => Stage.watching,
        ),
        notes: j['notes'] as String? ?? '',
        nextDue: DateTime.tryParse(j['nextDue'] as String? ?? ''),
        log: ((j['log'] as List?) ?? []).cast<String>(),
      );
}

class RunReport {
  RunReport({
    this.arrived = 0,
    this.deduped = 0,
    this.screened = 0,
    this.shortlisted = 0,
    this.rejected = 0,
    this.message = '',
    DateTime? at,
  }) : at = at ?? DateTime.now();

  int arrived;
  int deduped;
  int screened;
  int shortlisted;
  int rejected;
  String message;
  DateTime at;

  Map<String, dynamic> toJson() => {
        'arrived': arrived,
        'deduped': deduped,
        'screened': screened,
        'shortlisted': shortlisted,
        'rejected': rejected,
        'message': message,
        'at': at.toIso8601String(),
      };

  factory RunReport.fromJson(Map<String, dynamic> j) => RunReport(
        arrived: j['arrived'] as int? ?? 0,
        deduped: j['deduped'] as int? ?? 0,
        screened: j['screened'] as int? ?? 0,
        shortlisted: j['shortlisted'] as int? ?? 0,
        rejected: j['rejected'] as int? ?? 0,
        message: j['message'] as String? ?? '',
        at: DateTime.tryParse(j['at'] as String? ?? '') ?? DateTime.now(),
      );
}
