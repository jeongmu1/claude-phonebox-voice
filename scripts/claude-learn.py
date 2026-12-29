#!/usr/bin/python3
"""Finds unusual words the user often uses with Claude, as hints for the speech recognizer.

It reads recent Claude session logs that are already on this Mac and writes only the chosen words to
claude-voice-learned.json. Speech is often misheard, so a word counts only if Claude wrote it too.
The list is rebuilt every time: words that are no longer used disappear by themselves.

--toggle turns learning on or off and deletes the learned words when off. --show only prints the words.
"""
import collections
import glob
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
WORDS = "claude-voice-words.json"  # the user's words and settings
LEARNED = os.path.join(HERE, "claude-voice-learned.json")
LOGS = os.path.expanduser("~/.claude/projects/*/*.jsonl")
ENGLISH_WORD_LIST = "/usr/share/dict/words"

# Which logs to read
MAX_AGE = 30 * 86400  # seconds
MAX_BYTES = 80_000_000  # all logs together

# Which words to keep
MIN_USER = 3  # separate messages by the user
MIN_CLAUDE = 3  # separate messages by Claude
MAX_USER_CHARS = 1000  # longer messages are usually pasted, not said
MAX_CANDIDATES = 300  # words to look up in the spelling dictionaries
MAX_WORDS = 30

# A message that mentions one of these is skipped as a whole
SECRET = re.compile(
    r"(?i)"
    r"password|passwd|secret|token|api[_ -]?key|private key|credential|"
    r"비밀번호|비번|암호|토큰|인증번호|"
    r"パスワード|暗証番号|トークン|認証コード|"
    r"contraseña|mot de passe|passwort|senha|"
    r"密码|令牌|验证码"
)

# Parts of a message that hold no words worth learning
NOISE_PARTS = [
    r"```.*?(?:```|$)",  # code
    r"<pasted_content.*?(?:</pasted_content[^>]*>|$)",
    r"https?://\S+",
    r"\S+@\S+",  # mail addresses
    r"\S*[/\\]\S*",  # paths
    r"\S*\d\S*",  # anything with a digit
]
NOISE = re.compile("|".join(NOISE_PARTS), re.S)

LATIN = "A-Za-zÀ-ÖØ-öø-ÿ"
WORD_PARTS = [
    "[" + LATIN + "][" + LATIN + "+#-]{2,23}(?![" + LATIN + "])",
    "[가-힣]{2,12}",  # Korean
    "[ァ-ヴー]{3,20}",  # Japanese katakana
]
WORD = re.compile("|".join(WORD_PARTS))

# Endings that Korean adds to nouns
KOREAN_PARTICLES = [
    "에서는|으로는|이라고",
    "에서|으로|이랑|한테|부터|까지|처럼|보다|라고",
    "은|는|이|가|을|를|에|의|로|와|과|도|만|랑",
]
KOREAN_PARTICLE = re.compile("(?:" + "|".join(KOREAN_PARTICLES) + ")$")

# Endings that show that a Korean word is a verb
KOREAN_VERB_ENDINGS = [
    "다|요|해|줘|고|면|서|게|네|까|냐|함|됨|임|음",
    "한|된|할|될|하는|되는|했|됐|봐|라|자|죠|든|던|니|데",
]
KOREAN_VERB = re.compile("(?:" + "|".join(KOREAN_VERB_ENDINGS) + ")$")

# Prints the words that the spelling dictionaries do not know.
# Arguments: the words as a JSON list, the user's language
SPELL_CHECK = """
ObjC.import('AppKit');

function run(args) {
  const checker = $.NSSpellChecker.sharedSpellChecker;
  const words = JSON.parse(args[0]);
  const userLanguage = args[1];

  function dictionariesFor(word) {
    if (/[가-힣]/.test(word)) return ['ko'];
    if (/[ァ-ヴ]/.test(word)) return [];  // no Japanese dictionary: always unknown
    // No Japanese or Chinese dictionary either: they would accept every word
    if (['ja', 'zh'].includes(userLanguage)) return ['en'];
    return ['en', userLanguage];
  }

  function misspelled(word, language) {
    const range = checker.checkSpellingOfStringStartingAtLanguageWrapInSpellDocumentWithTagWordCount(
      word, 0, language, false, 0, null);
    return range.length > 0;
  }

  const unknown = words.filter(
    word => dictionariesFor(word).every(language => misspelled(word, language)));
  return JSON.stringify(unknown);
}
"""


def load(name):
    try:
        with open(os.path.join(HERE, name), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save(path, value):
    """Write a JSON file that only the user can read. Readers never see a half-written file."""
    new = path + ".new"
    descriptor = os.open(new, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with open(descriptor, "w", encoding="utf-8") as f:
        json.dump(value, f, ensure_ascii=False, indent=2)
    os.replace(new, path)


def words_in(text):
    """Distinct words of one message, without code, addresses, paths and numbers."""
    if SECRET.search(text):
        return set()
    found = set()
    for word in WORD.findall(NOISE.sub(" ", text)):
        if "가" <= word[0] <= "힣":
            stem = KOREAN_PARTICLE.sub("", word)
            if len(stem) >= 2:
                word = stem
            if KOREAN_VERB.search(word):
                continue
        found.add(word)
    return found


def parse_entry(entry):
    """(who, text) if the user or Claude wrote this log entry, else None."""
    if entry.get("isSidechain") or entry.get("isMeta"):
        return None
    kind = entry.get("type")
    origin = (entry.get("origin") or {}).get("kind", "human")
    content = (entry.get("message") or {}).get("content")

    # A message the user sent while Claude was busy
    if kind == "attachment" and entry["attachment"].get("type") == "queued_command":
        kind = "user"
        origin = (entry["attachment"].get("origin") or {}).get("kind", "human")
        content = entry["attachment"].get("prompt")

    if isinstance(content, list):
        content = "\n".join(block.get("text", "") for block in content if block.get("type") == "text")
    if not isinstance(content, str) or not content.strip():
        return None

    if kind == "assistant":
        return "claude", content
    if kind != "user" or origin != "human":
        return None
    # Text that starts with a tag was added by Claude Code, not typed
    if content.startswith("<") or len(content) > MAX_USER_CHARS:
        return None
    return "user", content


def messages(path):
    """Yields (who, text) for each message in a log. `who` is "user" or "claude"."""
    with open(path, encoding="utf-8", errors="replace") as f:
        for line in f:
            try:
                message = parse_entry(json.loads(line))
            except (ValueError, AttributeError, TypeError, KeyError):
                continue  # the log format is not documented, so skip what we do not understand
            if message:
                yield message


def misspelled(words, language):
    """The words that the macOS dictionaries for English and the user's language do not know."""
    dictionary = {"pt": "pt_BR"}.get(language, language)
    result = subprocess.run(
        ["/usr/bin/osascript", "-l", "JavaScript", "-e", SPELL_CHECK, json.dumps(words), dictionary],
        capture_output=True,
        text=True,
        timeout=60,
    )
    if result.returncode != 0:
        return None
    return set(json.loads(result.stdout))


def unusual(words, language="en"):
    """Drops everyday words, because the recognizer already knows those."""
    unknown = misspelled(words, language)
    if unknown is None:
        return []  # learn nothing rather than the wrong thing
    try:
        with open(ENGLISH_WORD_LIST, encoding="utf-8") as f:
            english = {line.strip().lower() for line in f}
    except OSError:
        return [word for word in words if word in unknown]

    # Other languages have no such word list and German capitalizes every noun, so there a capital counts
    # only after the first letter, as in GitHub
    ignore_first_letter = language in ("de", "es", "fr", "pt")

    def is_name(word):
        """The dictionaries accept many product names. Keep those with capitals that are not plain English."""
        letters = word[1:] if ignore_first_letter else word
        has_capital = letters != letters.lower()
        return word.isascii() and word.lower() not in english and has_capital

    return [word for word in words if word in unknown or is_name(word)]


def blocked_words(settings):
    """Words the user already has or never wants to learn, in lower case without spaces."""
    blocked = []
    for key in ("wake", "send_after_pause", "send_now", "cancel", "vocabulary", "never_learn"):
        blocked += settings.get(key) or []
    for heard, meant in (settings.get("corrections") or {}).items():
        blocked += [heard, meant]
    return {"".join(word.lower().split()) for word in blocked}


def choose(logs, settings, language="en"):
    """The words to learn from these logs, the user's most used first."""
    message_count = {"user": collections.Counter(), "claude": collections.Counter()}
    spellings = collections.defaultdict(collections.Counter)  # lower case -> how Claude writes it
    for path in logs:
        for who, text in messages(path):
            found = words_in(text)
            message_count[who].update({word.lower() for word in found})
            if who == "claude":
                for word in found:
                    spellings[word.lower()][word] += 1

    blocked = blocked_words(settings)
    candidates = []
    for word, count in message_count["user"].most_common():
        if count >= MIN_USER and message_count["claude"][word] >= MIN_CLAUDE and word not in blocked:
            usual_spelling = spellings[word].most_common(1)[0][0]  # such as GitHub, not github
            candidates.append(usual_spelling)
    return unusual(candidates[:MAX_CANDIDATES], language)[:MAX_WORDS]


def recent_logs():
    """Paths of the newest logs, within MAX_AGE and MAX_BYTES. The newest one is used whatever its size."""
    oldest = time.time() - MAX_AGE
    logs = []
    size = 0
    for path in sorted(glob.glob(LOGS), key=os.path.getmtime, reverse=True):
        size += os.path.getsize(path)
        if os.path.getmtime(path) < oldest or (size > MAX_BYTES and logs):
            break
        logs.append(path)
    return logs


def toggle_learning(settings):
    if not settings:
        sys.exit("cannot read claude-voice-words.json")  # never overwrite a file the user is fixing
    settings["learn"] = settings.get("learn") is False
    save(os.path.join(HERE, WORDS), settings)


def main():
    settings = load(WORDS)
    if sys.argv[1:] == ["--toggle"]:
        toggle_learning(settings)
    if settings.get("learn") is False:
        if os.path.exists(LEARNED):
            os.remove(LEARNED)
        return

    language = load("claude-lang.json").get("lang", "en")
    chosen = choose(recent_logs(), settings, language)
    if sys.argv[1:] == ["--show"]:
        print("\n".join(chosen))
        return
    save(LEARNED, {"words": chosen})


if __name__ == "__main__":
    main()
