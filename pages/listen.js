// Loaded as a module, because chat.js can be in the same page and uses some of the same names

var micButton = document.getElementById('mic');
var learnButton = document.getElementById('learn');
var wordsButton = document.getElementById('words');
var topRow = document.getElementById('top');
var sendButton = document.getElementById('send');
var discardButton = document.getElementById('discard');
var againButton = document.getElementById('again');
var actions = document.getElementById('actions');
var said = document.getElementById('said');
var guide = document.getElementById('guide');

// Times in milliseconds. The app reports every 10 seconds
var REPORT_TIMEOUT = 24000; // without a report for this long the app counts as off
var START_TIME = 6000; // show "starting" this long after a tap
var WORDS_NOTE_TIME = 6000; // how long the notes for the small buttons stay
var LEARN_NOTE_TIME = 4000;
var LEARN_SETTLE = 12000; // trust the tapped learning state until the app has reported it
var TAP_GAP = 2000; // ignore a second tap within this time

// Class and label of the microphone button for each state of the app
var STATES = {
  start: { className: 'busy', label: '{{m_start}}' },
  listen: { className: 'listen', label: '{{m_listen}}' },
  capture: { className: 'capture', label: '{{m_capture}}' },
  sending: { className: 'busy', label: '{{m_sending}}' },
  sent: { className: 'listen', label: '{{m_sent}}' },
  cancel: { className: 'listen', label: '{{m_cancel}}' },
  error: { className: 'error', label: '{{m_error}}' }
};
var OFF = { className: '', label: '{{m_off}}' };

// Last report of the app
var state = null;
var heardText = '';
var lastReport = null;
var reportedAt = 0;
var learning = true;
var canSendAgain = false; // the last message could not be sent

// Words to say, by the id of their element in the guide. The sync script sends the user's own words
var words = { wake: '{{wake}}', end: '{{end}}', cancel: '{{cancel}}' };

// Last taps
var micTappedAt = 0;
var startingAt = 0; // the last tap that turned the app on
var learnTappedAt = 0;
var wordsTappedAt = 0;

function isWithin(time, since) {
  return Date.now() - since < time;
}

function isOn() {
  return !!state && isWithin(REPORT_TIMEOUT, reportedAt);
}

// ---- Drawing ----

function draw() {
  drawMic();
  drawGuideWords();
  drawButtons();
  drawText();
}

function drawMic() {
  var look = OFF;
  if (isOn()) look = STATES[state] || STATES.listen;
  else if (isWithin(START_TIME, startingAt)) look = STATES.start;
  micButton.className = look.className;
  document.body.classList.toggle('listening', isOn());
  // Labels may contain the words to say, such as {wake}
  micButton.textContent = look.label.replace(/\{(\w+)\}/g, function (_, name) {
    return words[name];
  });
}

// The buttons for a message. While it is dictated they take the place of the small ones
function drawButtons() {
  var dictating = isOn() && state === 'capture';
  againButton.hidden = !isOn() || !canSendAgain;
  sendButton.hidden = discardButton.hidden = !dictating;
  actions.hidden = !dictating && againButton.hidden;
  topRow.className = actions.hidden ? '' : 'message';
  wordsButton.hidden = dictating;
  learnButton.hidden = dictating || !isOn();
  learnButton.className = learning ? 'on' : '';
  learnButton.setAttribute('aria-pressed', learning);
}

function drawGuideWords() {
  for (var id in words) {
    // Each language has its own quotation marks, with {0} for the text
    document.getElementById(id).textContent = '{{quote}}'.split('{0}').join(words[id]);
  }
}

// A short answer to a tap on one of the small buttons
function note() {
  if (isWithin(WORDS_NOTE_TIME, wordsTappedAt)) return '{{words_open}}';
  if (isOn() && state === 'listen' && isWithin(LEARN_NOTE_TIME, learnTappedAt)) {
    return learning ? '{{learn_on}}' : '{{learn_off}}';
  }
  return '';
}

// Show a note or the heard text, otherwise the guide
function drawText() {
  var line = note();
  if (!line && isOn() && state !== 'listen') line = heardText;
  said.hidden = !line;
  guide.hidden = !!line;
  if (line && said.textContent !== line) {
    said.textContent = line;
    // Speech is followed to its end, but a problem is read from the start
    said.scrollTop = state === 'error' ? 0 : said.scrollHeight;
  }
}

// ---- Buttons ----

micButton.onclick = function () {
  if (isWithin(TAP_GAP, micTappedAt)) return;
  // The same tap turns the app on or off. Only show "starting" when it was off
  startingAt = isOn() ? 0 : Date.now();
  micTappedAt = Date.now();
  state = null;
  heardText = '';
  phonebox.run('claude-listen');
  draw();
};

learnButton.onclick = function () {
  if (isWithin(TAP_GAP, learnTappedAt)) return;
  learning = !learning;
  learnTappedAt = Date.now();
  phonebox.run('claude-learn-toggle');
  draw();
};

wordsButton.onclick = function () {
  if (isWithin(TAP_GAP, wordsTappedAt)) return;
  wordsTappedAt = Date.now();
  phonebox.run('claude-words');
  draw();
};

// The app ignores these if the message is already gone, so a second tap does no harm
sendButton.onclick = function () {
  phonebox.run('claude-message-send');
};

discardButton.onclick = function () {
  phonebox.run('claude-message-discard');
};

againButton.onclick = function () {
  phonebox.run('claude-message-again');
};

// ---- Data from PhoneBox ----

// Pushed values may be wrapped in { data: ... }
function unwrap(entry) {
  return entry && (entry.data || entry);
}

function readReport(report) {
  if (!report) {
    state = null;
    return;
  }
  if (Date.now() - learnTappedAt > LEARN_SETTLE) learning = report.learn !== false;
  // The same report can be pushed again, so only a new one counts as a sign of life
  var id = report.n + report.state;
  if (id === lastReport) return;
  lastReport = id;
  reportedAt = Date.now();
  state = report.state;
  heardText = report.text || '';
  canSendAgain = report.again === true;
}

phonebox.on('push', function (push) {
  var pushed = (push && push.items) || push || {};
  var chat = unwrap(pushed['claude-chat']);
  if (chat && chat.words) words = chat.words;
  readReport(unwrap(pushed['claude-voice']));
  draw();
});

setInterval(draw, 1000);
draw();
