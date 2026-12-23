import 'package:flutter_secure_storage/flutter_secure_storage.dart';

class Secrets {
  Secrets();

  static const _storage = FlutterSecureStorage();
  static const _api = 'anthropic_api_key';
  static const _imap = 'imap_password';

  Future<String> apiKey() async => await _storage.read(key: _api) ?? '';
  Future<void> setApiKey(String v) => _storage.write(key: _api, value: v);

  Future<String> imapPassword() async => await _storage.read(key: _imap) ?? '';
  Future<void> setImapPassword(String v) => _storage.write(key: _imap, value: v);
}
