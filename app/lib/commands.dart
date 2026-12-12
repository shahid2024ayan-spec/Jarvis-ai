/// Offline commands in English and Roman Urdu.
class Command {
  const Command(this.name, [this.args = const {}]);
  final String name;
  final Map<String, String> args;
}

const helpText = 'Offline commands:\n'
    'time\n'
    'remember <fact> | memories | forget <number>\n'
    'add task <title> | tasks | done <number>\n'
    'remind me in <n> minutes to <thing>\n'
    'Roman Urdu: yaad rakho ke ... | kya yaad hai | mere tasks | '
    '<n> minute baad <kaam> yaad dilana';

final _rules = <(String, String, List<String>)>[
  (r'(?:time|what time is it|time kya (?:hua )?hai|date|aaj ki date)', 'time', []),
  (r'(?:help|madad)', 'help', []),
  (r'(?:remember|yaad rakh(?:o|na))(?: that| ke| keh)? (.+)', 'remember', ['text']),
  (r'(?:memories|what do you remember|(?:tumhe )?kya yaad hai)', 'memories', []),
  (r'(?:forget|delete memory|bhool jao) #?(\d+)', 'forget', ['id']),
  (r'(?:add task|task add karo) (.+)', 'task_add', ['title']),
  (r'(?:tasks|my tasks|mere tasks(?: dikhao)?)', 'tasks', []),
  (r'(?:done|task done|complete task) #?(\d+)', 'done', ['id']),
  (r'remind me in (\d{1,6}) min(?:ute)?s? to (.+)', 'remind', ['minutes', 'title']),
  (r'(\d{1,6}) min(?:ute)?s? (?:baad|bad) (?:mujhe )?(.+?) yaad (?:dilana|dilao|karwana)',
      'remind', ['minutes', 'title']),
];

String stripWake(String text, [String wake = 'jarvis']) {
  final word = RegExp.escape(wake.trim().isEmpty ? 'jarvis' : wake.trim());
  return text
      .replaceFirst(
          RegExp('^\\s*(?:(?:hey|ok|okay)\\s+)?$word\\b[\\s,:!.]*', caseSensitive: false), '')
      .trim();
}

Command? parseCommand(String input, [String wake = 'jarvis']) {
  final text = stripWake(input, wake).replaceFirst(RegExp(r'[ ?.!]+$'), '');
  for (final (pattern, name, keys) in _rules) {
    final match = RegExp('^$pattern\$', caseSensitive: false).firstMatch(text);
    if (match != null) {
      return Command(name, {for (var i = 0; i < keys.length; i++) keys[i]: match.group(i + 1)!});
    }
  }
  return null;
}
