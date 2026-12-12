import 'dart:convert';
import 'dart:io';

/// Local JSON storage. Pass a null file to keep data in memory (tests).
class Store {
  Store(this.file) {
    _load();
  }

  final File? file;
  Map<String, dynamic> _data = {};

  List<Map<String, dynamic>> _list(String key) {
    final list = _data.putIfAbsent(key, () => <dynamic>[]) as List;
    return list.cast<Map<String, dynamic>>();
  }

  List<Map<String, dynamic>> get memories => _list('memories');
  List<Map<String, dynamic>> get tasks => _list('tasks');
  List<Map<String, dynamic>> get messages => _list('messages');
  Map<String, dynamic> get settings =>
      _data.putIfAbsent('settings', () => <String, dynamic>{}) as Map<String, dynamic>;

  void _load() {
    final f = file;
    if (f == null || !f.existsSync()) return;
    try {
      _data = jsonDecode(f.readAsStringSync()) as Map<String, dynamic>;
    } on FormatException {
      // Keep the damaged file so nothing is lost, then start fresh.
      f.renameSync('${f.path}.damaged-${DateTime.now().millisecondsSinceEpoch}');
    }
  }

  void save() {
    final f = file;
    if (f == null) return;
    final tmp = File('${f.path}.tmp')..writeAsStringSync(jsonEncode(_data), flush: true);
    tmp.renameSync(f.path);
  }

  int _nextId(List<Map<String, dynamic>> rows) =>
      rows.fold<int>(0, (max, r) => (r['id'] as int) > max ? r['id'] as int : max) + 1;

  int addMemory(String text) {
    final id = _nextId(memories);
    memories.add({'id': id, 'text': text});
    save();
    return id;
  }

  bool deleteMemory(int id) => _remove(memories, id);

  int addTask(String title, [DateTime? due]) {
    final id = _nextId(tasks);
    tasks.add({'id': id, 'title': title, 'due': due?.millisecondsSinceEpoch, 'notified': false});
    save();
    return id;
  }

  bool finishTask(int id) => _remove(tasks, id);

  bool _remove(List<Map<String, dynamic>> rows, int id) {
    final before = rows.length;
    rows.removeWhere((r) => r['id'] == id);
    save();
    return rows.length < before;
  }

  /// Reminders that have become due, each returned once.
  List<String> popDue(DateTime now) {
    final due = <String>[];
    for (final t in tasks) {
      final at = t['due'] as int?;
      if (at != null && t['notified'] != true && at <= now.millisecondsSinceEpoch) {
        t['notified'] = true;
        due.add(t['title'] as String);
      }
    }
    if (due.isNotEmpty) save();
    return due;
  }

  void addMessage(String role, String content, {bool private = false}) {
    messages.add({'role': role, 'content': content, 'private': private});
    if (messages.length > 500) messages.removeRange(0, messages.length - 500);
    save();
  }

  void clearChat() {
    messages.clear();
    save();
  }
}
