var tabs = document.getElementById('tabs');
var hiddenButton = document.getElementById('hidden');
var closing = document.getElementById('closing');
var restoring = document.getElementById('restoring');
var speakButton = document.getElementById('speak');
var stopButton = document.getElementById('stop');
var talkButton = document.getElementById('talk');
var bar = document.getElementById('bar');
var log = document.getElementById('log');
var downButton = document.getElementById('down');
var statusLine = document.getElementById('step');

// The same file is used for two pages. The installer writes true or false here
var IS_VOICE_PAGE = '{{voice}}' === 'true';

// Times in milliseconds
var READING_TIME = 300000; // how long older messages stay in place after the last touch
var SYNC_SILENCE = 45000; // start the sync script after this long without a sign of life
var FIRST_SYNC_WAIT = 5000; // the same, right after the page opens
var SYNC_RETRY = 60000; // shortest time between two starts
var SPEAK_SETTLE = 4000; // keep the tapped state of the read-aloud buttons until the Mac has caught up
var PICK_MAX_AGE = 60000; // ignore older session switches made by voice
var MISSING_TIME = 10000; // PhoneBox may leave out a session for a moment, so wait before showing another

var END_TIME = 15000; // show a session again if it is still running this long after the user ended it
var DOUBLE_TAP = 500; // a second tap this soon after choosing a tab is not meant for its cross
var TAB_PEEK = 24; // pixels of the neighboring tab to show, so that it is clear that there are more

// Scrolling by touch. Speeds are in pixels per millisecond
var AT_BOTTOM = 3; // this many pixels from the end still counts as the bottom
var BRUSH = 60; // moving up by less than this, about two lines, does not count as reading
var FLICK_PAUSE = 80; // a finger that rested longer than this before lifting does not start a glide
var MAX_FRAME = 40; // longest step of the glide, so that a slow frame does not make it jump
var GLIDE_FRICTION = 0.996; // part of the speed that is left after each millisecond
var GLIDE_MIN_SPEED = 0.03;

// Sessions and their chats
var running = []; // all sessions PhoneBox knows
var sessions = []; // the ones that have a tab
// By process, because the id of a session can change
var hiddenTabs = {}; // process -> what the session did when last seen, see activity()
var endingTabs = {}; // process -> true while a session the user ended may still be listed
var tabChosenAt = 0;
var waitingElsewhere = null; // the session the status line names
var closingSession = null; // session the user is asked about
var chats = {}; // chat by session id, without the "claude:" part
var pickedId = null; // session chosen by a tap or by voice
var shownId = null; // session on screen
var wantedPid = null; // process of that session, because its id can change
var missingSince = 0; // when it disappeared from the list, or 0

// What was drawn last, to skip drawing the same thing again
var drawnTabs = '';
var drawnTabId = null; // session whose tab was brought into view
var drawnLog = '';

// Scrolling
var touchedAt = 0;
var drag = null; // { y, time, speed } while a finger is on the log
var glide = 0; // animation frame that keeps the log moving after a flick, or 0

// Sync script and voice
var macOnline = true;
var lastBeat = null;
var lastBeatAt = Date.now() - (SYNC_SILENCE - FIRST_SYNC_WAIT);
var syncStartedAt = 0;
var readAloud = false;
var speakTappedAt = 0;
var answerPlaying = false; // the phone is reading an answer aloud
var stopTappedAt = 0;
var lastPickAt = 0; // time of the last session switch by voice, as sent by the app

// ---- Markdown to DOM ----
// Chat text is only set through textContent and text nodes, so HTML inside it never runs

function element(tag, className, text) {
  var node = document.createElement(tag);
  if (className) node.className = className;
  if (text != null) node.textContent = text;
  return node;
}

// Older Android WebViews have no replaceChildren()
function replaceContent(parent, children) {
  while (parent.firstChild) parent.removeChild(parent.firstChild);
  parent.append.apply(parent, children);
}

// Add one piece of text to parent, with `code`, **bold** and [links](url)
function appendInline(parent, text) {
  // Bold text calls this function again, so every call needs its own pattern to keep its own position
  var pattern = /`([^`]+)`|\*\*(.+?)\*\*|\[([^\]]+)\]\([^)\s]+\)/g;
  var position = 0;
  var match;
  while ((match = pattern.exec(text))) {
    parent.append(text.slice(position, match.index));
    position = pattern.lastIndex;
    if (match[1] != null) {
      parent.append(element('code', '', match[1]));
    } else if (match[2] != null) {
      parent.append(appendInline(element('strong'), match[2]));
    } else {
      parent.append(element('a', '', match[3]));
    }
  }
  parent.append(text.slice(position));
  return parent;
}

// The backticks that open a code block, or an empty string
function codeFence(line) {
  var match = /^\s*(`{3,})[^`]*$/.exec(line);
  return match ? match[1] : '';
}

// A block may contain shorter fences, so only one of the same length or longer ends it
function endsCode(line, fence) {
  var text = line.trim();
  return /^`+$/.test(text) && text.length >= fence.length;
}

function isTableRow(line) {
  return /^\s*\|/.test(line);
}

// The line under the table header, such as |---|:-:|
function isTableDivider(line) {
  return /^\s*\|?[\s:|-]*-[\s:|-]*$/.test(line);
}

function tableRow(cellTag, line) {
  // A pipe inside a cell is written as \|
  var cells = line.trim().replace(/^\||(?<!\\)\|$/g, '').split(/(?<!\\)\|/);
  var row = element('tr');
  cells.forEach(function (cell) {
    row.append(appendInline(element(cellTag), cell.trim().replace(/\\\|/g, '|')));
  });
  return row;
}

// Add the code block that starts at lines[start]. Returns the index of the line after it
function appendCode(box, lines, start) {
  var fence = codeFence(lines[start]);
  var end = start + 1;
  while (end < lines.length && !endsCode(lines[end], fence)) end++;
  box.append(element('pre', '', lines.slice(start + 1, end).join('\n')));
  return end + 1;
}

// Add the table that starts at lines[start]. Returns the index of the line after it
function appendTable(box, lines, start) {
  var table = element('table');
  table.append(tableRow('th', lines[start]));
  var next = start + 2; // skip the header and the divider
  while (next < lines.length && isTableRow(lines[next])) {
    table.append(tableRow('td', lines[next]));
    next++;
  }
  box.append(table);
  return next;
}

function listItem(indent, marker, text) {
  var item = element('div', 'li');
  item.style.marginLeft = Math.min(indent.length, 6) * 5 + 'px';
  item.append(
    element('i', '', /\d/.test(marker) ? marker : '•'),
    appendInline(element('span'), text)
  );
  return item;
}

// Heading, line, list item or quote. Returns null for ordinary text
function singleLineBlock(line) {
  var match = /^#{1,6}\s+(.*)/.exec(line);
  if (match) return appendInline(element('h4'), match[1]);

  if (/^\s*(-{3,}|\*{3,})\s*$/.test(line)) return element('hr');

  match = /^(\s*)([-*+]|\d+[.)])\s+(.*)/.exec(line);
  if (match) return listItem(match[1], match[2], match[3]);

  match = /^>\s?(.*)/.exec(line);
  if (match) return appendInline(element('blockquote'), match[1]);

  return null;
}

function markdown(box, text) {
  var lines = text.split('\n');
  var paragraph = [];
  var i = 0;

  function endParagraph() {
    if (paragraph.length) box.append(appendInline(element('p'), paragraph.join('\n')));
    paragraph = [];
  }

  while (i < lines.length) {
    var line = lines[i];
    if (codeFence(line)) {
      endParagraph();
      i = appendCode(box, lines, i);
      continue;
    }
    if (isTableRow(line) && isTableDivider(lines[i + 1] || '')) {
      endParagraph();
      i = appendTable(box, lines, i);
      continue;
    }
    var block = singleLineBlock(line);
    if (block) {
      endParagraph();
      box.append(block);
    } else if (line.trim()) {
      paragraph.push(line);
    } else {
      endParagraph();
    }
    i++;
  }
  endParagraph();
  return box;
}

// ---- Drawing ----

function findSession(id) {
  return sessions.find(function (session) {
    return session.id === id;
  });
}

// The picked session, else the one already on screen
function wantedSession() {
  return findSession(pickedId || shownId) || sessions.find(function (session) {
    return wantedPid && session.pid === wantedPid;
  });
}

function pickSession(id, pid) {
  pickedId = id;
  wantedPid = pid;
  missingSince = 0;
}

// The session to show: the wanted one, else a busy one
function chooseSession() {
  var wanted = wantedSession();
  if (wanted) {
    pickSession(wanted.id, wanted.pid);
    return wanted.id;
  }
  if (shownId) {
    missingSince = missingSince || Date.now();
    if (Date.now() - missingSince < MISSING_TIME) return shownId;
    pickSession(null, null);
    if (findSession(shownId)) return shownId;
  }
  var busy = sessions.find(function (session) {
    return session.status === 'busy';
  });
  var first = busy || sessions[0];
  return first ? first.id : null;
}

function draw() {
  var id = chooseSession();
  var sessionChanged = id !== shownId;
  shownId = id;
  drawTabs();
  drawStatus();
  drawLog(sessionChanged);
}

function drawTabs() {
  var key = JSON.stringify([shownId, sessions.map(function (session) {
    return [session.id, session.title || session.name, session.status, session.waitingFor];
  })]);
  if (key === drawnTabs) return;
  drawnTabs = key;
  // Keep the tabs that are there, because replacing them would stop a swipe
  while (tabs.children.length > sessions.length) tabs.lastChild.remove();
  while (tabs.children.length < sessions.length) tabs.append(newTab());
  sessions.forEach(function (session, index) {
    updateTab(tabs.children[index], session);
  });
  if (shownId !== drawnTabId) scrollToTab();
  drawnTabId = shownId;
}

// Bring the tab of the shown session into view, with a bit of the next one
function scrollToTab() {
  var tab = tabs.querySelector('.on');
  if (!tab) return;
  var left = tab.offsetLeft - tabs.offsetLeft;
  var right = left + tab.offsetWidth - tabs.clientWidth;
  tabs.scrollLeft = Math.min(left - TAB_PEEK, Math.max(tabs.scrollLeft, right + TAB_PEEK));
}

// Claude shows a question, for example whether it may run a command
function isWaiting(session) {
  return !!session.waitingFor || session.status === 'waiting';
}

function newTab() {
  var tab = element('div');
  var choose = element('button', 'name');
  var close = element('button', 'close');
  close.setAttribute('aria-label', '{{label_close}}');
  choose.append(element('span'), element('b'));
  tab.append(choose, close);
  return tab;
}

function updateTab(tab, session) {
  tab.className = 'tab' + (session.id === shownId ? ' on' : '');
  var choose = tab.firstChild;
  choose.setAttribute('aria-pressed', session.id === shownId);
  choose.firstChild.className = dotClass(session);
  choose.lastChild.textContent = sessionName(session);
  tab.onclick = function () {
    closePanels();
    if (session.id !== shownId) tabChosenAt = Date.now();
    pickSession(session.id, session.pid);
    draw();
  };
  tab.lastChild.onclick = function (event) {
    event.stopPropagation(); // not a tap on the tab
    if (Date.now() - tabChosenAt >= DOUBLE_TAP) askToClose(session);
  };
}

function dotClass(session) {
  return 'dot' + (isWaiting(session) ? ' wait' : session.status === 'busy' ? ' busy' : '');
}

function sessionName(session) {
  return session.title || session.name || session.project || 'Claude';
}

// ---- Closing and hiding sessions ----

function processOf(session) {
  return session.pid || session.id;
}

// The more the user should know about it, the higher
function activity(session) {
  return isWaiting(session) ? 2 : session.status === 'busy' ? 1 : 0;
}

function isHidden(session) {
  return processOf(session) in hiddenTabs;
}

// A hidden session gets its tab back when it starts to work or to wait, so that nothing is missed. So does the
// chosen one: PhoneBox may have left it out for a moment when the user switched to it by voice
function updateSessions() {
  running.forEach(function (session) {
    if (!isHidden(session)) return;
    var before = hiddenTabs[processOf(session)];
    var now = activity(session);
    if ((now && now !== before) || session.id === pickedId) delete hiddenTabs[processOf(session)];
    else hiddenTabs[processOf(session)] = now;
  });
  var open = running.filter(function (session) {
    return !endingTabs[processOf(session)];
  });
  var hidden = open.filter(isHidden);
  sessions = open.filter(function (session) {
    return !isHidden(session);
  });
  hiddenButton.hidden = !hidden.length;
  hiddenButton.textContent = '+' + hidden.length;
  replaceContent(document.getElementById('choices'), hidden.map(hiddenChoice));
  if (!hidden.length) showHidden(false);
  var isListed = closingSession && sessions.some(function (session) {
    return processOf(session) === processOf(closingSession);
  });
  if (!isListed) closeQuestion();
}

function hiddenChoice(session) {
  var choice = element('button');
  choice.append(element('span', dotClass(session)), element('b', '', sessionName(session)));
  choice.onclick = function () {
    showHidden(false);
    showTab(session);
    pickSession(session.id, session.pid);
    draw();
  };
  return choice;
}

function showHidden(isOpen) {
  restoring.hidden = !isOpen;
  hiddenButton.setAttribute('aria-expanded', isOpen);
}

function showTab(session) {
  delete hiddenTabs[processOf(session)];
  updateSessions();
}

// Show the next tab instead, or the one before if it was the last
function leaveTab(session) {
  var index = sessions.findIndex(function (other) {
    return processOf(other) === processOf(session);
  });
  var next = sessions[index + 1] || sessions[index - 1];
  if (index >= 0 && sessions[index].id === shownId) {
    shownId = null;
    pickSession(next ? next.id : null, next ? next.pid : null);
  }
  updateSessions();
  draw();
}

function askToClose(session) {
  showHidden(false);
  closingSession = session;
  document.getElementById('close-ask').textContent = '{{close_ask}}'.replace('{0}', function () {
    return sessionName(session);
  });
  document.getElementById('close-end').hidden = !session.pid;
  closing.hidden = false;
}

function closeQuestion() {
  closingSession = null;
  closing.hidden = true;
}

function closePanels() {
  closeQuestion();
  showHidden(false);
}

log.addEventListener('click', closePanels);

document.getElementById('close-keep').onclick = closeQuestion;
document.getElementById('close-hide').onclick = function () {
  var session = closingSession;
  closeQuestion();
  var now = findSession(session.id) || session; // it may have changed since the question
  hiddenTabs[processOf(now)] = activity(now);
  leaveTab(now);
};
document.getElementById('close-end').onclick = function () {
  var session = closingSession;
  closeQuestion();
  phonebox.run('claude-close', session.pid);
  endingTabs[processOf(session)] = true;
  leaveTab(session);
  setTimeout(function () {
    delete endingTabs[processOf(session)];
    updateSessions();
    draw();
  }, END_TIME);
};
hiddenButton.onclick = function () {
  closeQuestion();
  showHidden(restoring.hidden);
};

// The edge of the card is red while any session waits, also one that is not shown
function drawStatus() {
  document.body.classList.toggle('waiting', running.some(isWaiting));
  var session = findSession(shownId);
  var text = '';
  // The tab of another one may be out of view or hidden, so say which it is
  var others = running.filter(function (other) {
    return isWaiting(other) && other.id !== shownId && !endingTabs[processOf(other)];
  });
  waitingElsewhere = null;
  if (session && isWaiting(session)) text = '{{waiting}}';
  else if (others.length) {
    waitingElsewhere = others[0];
    text = '{{waiting_other}}'.replace('{0}', function () {
      return sessionName(others[0]);
    });
    if (others.length > 1) text += ' +' + (others.length - 1);
  } else if (session && session.status === 'busy') text = '{{working}}';
  statusLine.textContent = text;
  statusLine.disabled = !waitingElsewhere;
}

statusLine.onclick = function () {
  var session = waitingElsewhere;
  if (!session) return;
  closePanels();
  showTab(session);
  pickSession(session.id, session.pid);
  draw();
};

function drawLog(sessionChanged) {
  var chat = shownId && chats[shownId.split(':')[1]];
  var items = (chat && chat.items) || [];
  var queue = (chat && chat.queue) || [];
  var key = JSON.stringify([shownId, !!chat, items, queue, !shownId && running.some(isHidden)]);
  if (key === drawnLog) return;
  // Do not redraw while the log moves by touch, or the element under the finger disappears
  if (!sessionChanged && (drag || glide)) return;
  drawnLog = key;
  if (sessionChanged) {
    // The movement belongs to the old chat, and its touched element is about to disappear
    stopGlide();
    drag = null;
  }

  var keepPlace = !sessionChanged && isReading();
  var anchor = keepPlace ? topMessage() : null;

  var rows = items.map(messageRow).concat(queue.map(function (text) {
    return messageRow({ k: 'q', t: text });
  }));
  replaceContent(log, rows.length ? rows : [emptyNote(chat)]);

  var anchorRow = anchor && rows.find(function (row) {
    return row.dataset.i === anchor.index;
  });
  if (anchorRow) log.scrollTop = anchorRow.offsetTop + anchor.offset;
  else if (keepPlace) log.scrollTop = 0; // that message is no longer sent, so show the oldest one
  else scrollToBottom();
  updateDownButton();
}

// The message at the top edge of the log and how far it is scrolled out
function topMessage() {
  for (var n = 0; n < log.children.length; n++) {
    var row = log.children[n];
    if (row.offsetTop + row.offsetHeight > log.scrollTop) {
      return { index: row.dataset.i, offset: log.scrollTop - row.offsetTop };
    }
  }
  return null;
}

function emptyNote(chat) {
  var text = '{{loading}}';
  if (!shownId) text = running.some(isHidden) ? '{{all_hidden}}' : '{{no_session}}';
  else if (chat) text = '{{no_chat}}';
  return element('div', 'empty', text);
}

// The sync script sends short names:
// i = number, k = kind (u, a, t, or q made here), t = text or tool name, d = tool detail, s = tool state
function messageRow(message) {
  var kind = message.k;
  var row = element('div', 'row ' + kind + (message.s ? ' ' + message.s : ''));
  var box = element('div', 'msg');
  row.dataset.i = message.i || 'q';
  if (kind === 't') {
    box.append(
      element('b', '', message.t),
      message.d ? '(' + message.d + ')' : '',
      element('small', '', '⎿ ' + toolState(message.s))
    );
  } else if (kind === 'a') {
    markdown(box, message.t);
  } else {
    box.append(element('p', '', message.t));
    if (kind === 'q') box.append(element('small', '', '{{queued}}'));
  }
  row.append(element('i', '', kind === 'u' || kind === 'q' ? '❯' : '⏺'), box);
  return row;
}

function toolState(state) {
  if (state === 'run') return '{{running}}';
  if (state === 'err') return '{{error}}';
  return '{{done}}';
}

// ---- Scrolling ----
// Follow the newest message, but stay put while the user reads older ones

function distanceToBottom() {
  return log.scrollHeight - log.scrollTop - log.clientHeight;
}

function isAway() {
  return distanceToBottom() > AT_BOTTOM;
}

function isReading() {
  return distanceToBottom() > BRUSH && Date.now() - touchedAt < READING_TIME;
}

function scrollToBottom() {
  log.scrollTop = log.scrollHeight;
}

function followNewest() {
  if (!drag && !glide && isAway() && !isReading()) scrollToBottom();
}

function updateDownButton() {
  downButton.hidden = !isAway();
}

function markTouched() {
  touchedAt = Date.now();
}

function startDrag(event) {
  stopGlide();
  markTouched();
  drag = { y: event.targetTouches[0].clientY, time: event.timeStamp, speed: 0 };
}

function moveDrag(event) {
  if (!drag) return;
  markTouched();
  var y = event.targetTouches[0].clientY;
  var distance = drag.y - y;
  var elapsed = Math.max(1, event.timeStamp - drag.time);
  log.scrollTop += distance;
  // Mix in the previous speed, because single touch events are uneven
  var speed = drag.speed * 0.4 + (distance / elapsed) * 0.6;
  drag = { y: y, time: event.timeStamp, speed: speed };
}

function endDrag(event) {
  if (!drag) return;
  var flicked = event.type === 'touchend' && event.timeStamp - drag.time < FLICK_PAUSE;
  var speed = flicked ? drag.speed : 0;
  drag = null;
  markTouched();
  startGlide(speed);
}

// Keep moving after a flick and slow down. Also catches up on drawing when it stops
function startGlide(speed) {
  var previous = performance.now();
  var position = log.scrollTop;

  function move(now) {
    var elapsed = Math.min(MAX_FRAME, Math.max(0, now - previous));
    previous = now;
    position += speed * elapsed;
    speed *= Math.pow(GLIDE_FRICTION, elapsed);
    log.scrollTop = position;
    var hitEnd = Math.abs(log.scrollTop - position) >= 2;
    if (Math.abs(speed) > GLIDE_MIN_SPEED && !hitEnd) {
      glide = requestAnimationFrame(move);
    } else {
      glide = 0;
      draw();
    }
  }

  move(previous);
}

function stopGlide() {
  cancelAnimationFrame(glide);
  glide = 0;
}

downButton.onclick = function () {
  stopGlide();
  touchedAt = 0;
  scrollToBottom();
  draw(); // catch up on what arrived during the glide
};
log.addEventListener('scroll', updateDownButton, { passive: true });
log.addEventListener('wheel', markTouched, { passive: true });
log.addEventListener('touchstart', startDrag, { passive: true });
log.addEventListener('touchmove', moveDrag, { passive: true });
log.addEventListener('touchend', endDrag);
log.addEventListener('touchcancel', endDrag);
addEventListener('resize', followNewest);
setInterval(followNewest, 1000);

// The bar for talking changes the height of the log. downButton is hidden if the newest message was in view before
new ResizeObserver(function () {
  if (!drag && !glide && (downButton.hidden || !isReading())) scrollToBottom();
  updateDownButton();
}).observe(log);

// ---- Data from PhoneBox ----

// Runs would fail with an error on the phone while the Mac sleeps
phonebox.on('online', function (online) {
  macOnline = online !== false;
});

// Start the sync script if it went quiet (harmless if it is already running)
setInterval(function () {
  var now = Date.now();
  if (document.hidden || !macOnline) return;
  if (now - lastBeatAt < SYNC_SILENCE || now - syncStartedAt < SYNC_RETRY) return;
  syncStartedAt = now;
  phonebox.run('claude-chat-sync');
}, 1000);

// Pushed values may be wrapped in { data: ... }
function unwrap(entry) {
  return entry && (entry.data || entry);
}

// "claude-chat": sign of life of the sync script and the read-aloud setting
function readSyncStatus(status) {
  if (!status) return;
  readAloud = status.voice === true;
  answerPlaying = status.speaking === true;
  if (Date.now() - speakTappedAt > SPEAK_SETTLE) drawSpeakButton();
  drawStopButton();
  if (status.n !== lastBeat) {
    lastBeat = status.n;
    lastBeatAt = Date.now();
  }
}

// "claude-chat-<session>": one chat each. Sessions that are no longer sent disappear
function readChats(pushed) {
  var prefix = 'claude-chat-';
  chats = {};
  Object.keys(pushed).forEach(function (key) {
    var chat = unwrap(pushed[key]);
    if (key.indexOf(prefix) === 0 && chat) chats[key.slice(prefix.length)] = chat;
  });
}

// "claude-voice": the user may have switched the session by voice
function readVoicePick(entry) {
  var voice = unwrap(entry);
  var pick = voice && voice.pick;
  if (!pick || pick.at === lastPickAt) return;
  lastPickAt = pick.at;
  // The clocks of phone and Mac may differ, so use the time PhoneBox adds on the Mac.
  // pick.at is in seconds
  var now = entry.at || Date.now();
  if (now - pick.at * 1000 >= PICK_MAX_AGE) return;
  closePanels(); // they belong to the session before
  var session = running.find(function (other) {
    return other.id === pick.id;
  });
  if (session) showTab(session);
  pickSession(pick.id, null);
}

phonebox.on('work', function (work) {
  running = ((work && work.sessions) || []).filter(function (session) {
    return session.tool === 'claude';
  });
  updateSessions();
  draw();
});

phonebox.on('push', function (push) {
  var pushed = (push && push.items) || push || {};
  readSyncStatus(unwrap(pushed['claude-chat']));
  readChats(pushed);
  readVoicePick(pushed['claude-voice']);
  draw();
});

// Another session is shown once the wanted one has been missing for long enough
setInterval(function () {
  if (missingSince) draw();
}, 1000);

// ---- Reading aloud and talking ----

// Always possible on the voice page, and on the chat page while the bar is open

var canTalk = IS_VOICE_PAGE;

function drawSpeakButton() {
  speakButton.textContent = readAloud ? '🔊' : '🔇';
  speakButton.className = readAloud ? 'on' : '';
  speakButton.setAttribute('aria-pressed', readAloud);
}

function drawStopButton() {
  var justStopped = Date.now() - stopTappedAt < SPEAK_SETTLE;
  stopButton.hidden = !answerPlaying || !readAloud || justStopped;
}

// Both pages have the buttons for reading aloud. Where the user can talk, the page also chooses the session that
// receives speech
function startVoice() {
  var pageVisible = false;
  var targetPid = null; // session that receives speech now

  // While the user can see this page and talk, the shown session receives speech
  function updateTarget() {
    var session = findSession(shownId);
    if (!canTalk || !pageVisible || !session || !session.pid || targetPid === session.pid) return;
    targetPid = session.pid;
    phonebox.run('claude-target', session.pid);
  }

  function drawBar() {
    bar.hidden = IS_VOICE_PAGE || !canTalk;
    document.body.classList.toggle('talking', !bar.hidden);
    talkButton.hidden = IS_VOICE_PAGE;
    talkButton.className = canTalk ? 'on' : '';
    talkButton.setAttribute('aria-expanded', canTalk);
  }

  // Closing the bar does not turn listening off
  talkButton.onclick = function () {
    canTalk = !canTalk;
    targetPid = null;
    drawBar();
    updateTarget();
  };
  drawBar();

  speakButton.onclick = function () {
    readAloud = !readAloud;
    speakTappedAt = Date.now();
    drawSpeakButton();
    drawStopButton();
    phonebox.run('claude-voice-toggle');
  };
  stopButton.onclick = function () {
    stopTappedAt = Date.now();
    drawStopButton();
    phonebox.run('claude-voice-stop');
  };

  new IntersectionObserver(function (entries) {
    pageVisible = entries[entries.length - 1].intersectionRatio > 0.9;
    if (!pageVisible) targetPid = null;
    updateTarget();
  }, { threshold: [0, 0.95] }).observe(log);

  // A tap always sends the choice, because a spoken switch or a failed call may have left another session chosen
  tabs.addEventListener('click', function () {
    targetPid = null;
    updateTarget();
  });

  setInterval(updateTarget, 1000);
  setInterval(drawStopButton, 1000); // shows it again if the tap did not reach the Mac
}

startVoice();
draw();
