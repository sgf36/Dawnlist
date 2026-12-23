import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:path/path.dart' as p;
import 'package:path_provider/path_provider.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'models.dart';
import 'sample.dart';

/// Local JSON store. Lives on the tablet. Nothing here is sent to Dawnlist.
class DawnStore extends ChangeNotifier {
  DawnStore();

  List<Job> jobs = [];
  List<Company> companies = [];
  RunReport? lastRun;
  String aim = '';
  String cvText = '';
  String imapHost = '';
  String imapUser = '';
  int imapPort = 993;
  String imapFolder = '';
  bool onboardingDone = false;
  bool usedSample = false;

  Future<void> load() async {
    try {
    final raw = await _read();
    if (raw == null || raw.isEmpty) {
      notifyListeners();
      return;
    }
    final data = jsonDecode(raw) as Map<String, dynamic>;
    jobs = ((data['jobs'] as List?) ?? [])
        .map((e) => Job.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();
    companies = ((data['companies'] as List?) ?? [])
        .map((e) => Company.fromJson(Map<String, dynamic>.from(e as Map)))
        .toList();
    if (data['lastRun'] is Map) {
      lastRun = RunReport.fromJson(Map<String, dynamic>.from(data['lastRun'] as Map));
    }
    aim = data['aim'] as String? ?? '';
    cvText = data['cvText'] as String? ?? '';
    imapHost = data['imapHost'] as String? ?? '';
    imapUser = data['imapUser'] as String? ?? '';
    imapPort = data['imapPort'] as int? ?? 993;
    imapFolder = data['imapFolder'] as String? ?? '';
    onboardingDone = data['onboardingDone'] as bool? ?? false;
    usedSample = data['usedSample'] as bool? ?? false;
    } catch (_) {
      // First launch, tests, and a missing documents dir all land here.
    }
    notifyListeners();
  }

  Future<void> save() async {
    final payload = jsonEncode({
      'jobs': jobs.map((j) => j.toJson()).toList(),
      'companies': companies.map((c) => c.toJson()).toList(),
      'lastRun': lastRun?.toJson(),
      'aim': aim,
      'cvText': cvText,
      'imapHost': imapHost,
      'imapUser': imapUser,
      'imapPort': imapPort,
      'imapFolder': imapFolder,
      'onboardingDone': onboardingDone,
      'usedSample': usedSample,
    });
    if (kIsWeb) {
      final prefs = await SharedPreferences.getInstance();
      await prefs.setString('dawnlist_store', payload);
      return;
    }
    final file = await _file();
    await file.writeAsString(payload);
  }

  Future<String?> _read() async {
    if (kIsWeb) {
      final prefs = await SharedPreferences.getInstance();
      return prefs.getString('dawnlist_store');
    }
    final file = await _file();
    if (!await file.exists()) return null;
    return file.readAsString();
  }

  Future<File> _file() async {
    final dir = await getApplicationDocumentsDirectory();
    return File(p.join(dir.path, 'dawnlist.json'));
  }

  List<Job> get shortlist =>
      (jobs.where((j) => j.verdict == Verdict.shortlist).toList()
        ..sort((a, b) => b.rank.compareTo(a.rank)));

  List<Job> get rejected =>
      jobs.where((j) => j.verdict == Verdict.rejected).toList();

  Future<void> loadSampleIfEmpty() async {
    if (jobs.isNotEmpty) return;
    jobs = sampleJobs();
    usedSample = true;
    await save();
    notifyListeners();
  }

  Future<void> replaceJobs(List<Job> next) async {
    jobs = next;
    await save();
    notifyListeners();
  }

  Future<void> upsertJob(Job job) async {
    final i = jobs.indexWhere((j) => j.id == job.id);
    if (i >= 0) {
      jobs[i] = job;
    } else {
      jobs.add(job);
    }
    await save();
    notifyListeners();
  }

  Future<void> pursue(Job job) async {
    job.verdict = Verdict.shortlist;
    Company? company;
    for (final c in companies) {
      if (c.name.toLowerCase() == job.company.toLowerCase()) {
        company = c;
        break;
      }
    }
    if (company == null) {
      company = Company(
        id: 'co-${DateTime.now().millisecondsSinceEpoch}',
        name: job.company,
        stage: Stage.watching,
      );
      companies.add(company);
    }
    company.log.add('${_today()} pursued ${job.title}');
    await save();
    notifyListeners();
  }

  Future<void> reject(Job job, String reason) async {
    job.verdict = Verdict.rejected;
    job.reason = reason;
    await save();
    notifyListeners();
  }

  Future<void> setStage(Company company, Stage stage) async {
    company.stage = stage;
    company.log.add('${_today()} stage → ${stage.name}');
    await save();
    notifyListeners();
  }

  Future<void> recordRun(RunReport report) async {
    lastRun = report;
    await save();
    notifyListeners();
  }

  static String _today() {
    final n = DateTime.now();
    return '${n.year}-${n.month.toString().padLeft(2, '0')}-${n.day.toString().padLeft(2, '0')}';
  }
}
