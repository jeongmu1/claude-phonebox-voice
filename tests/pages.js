// Runs inside headless Chrome, see test_pages.py. Resizes every page in every language and reports
// what is cut off or jumps. The result is written into <pre id="r">.

// { language: { chat: html, 'voice-chat': html, listen: html } }, filled in by test_pages.py
const PAGES = __PAGES__;

const FIRST_SIZE = [560, 380];
const CHAT_SIZES = [[560, 380], [900, 700], [320, 240], [220, 160], [240, 640], [1100, 300], [560, 380]];
const LISTEN_SIZES = [
  [280, 190], [400, 300], [200, 140], [160, 110], [280, 150], [600, 90], [140, 400], [280, 190],
];
const READING_SIZES = [[320, 240], [900, 700], [560, 380]];
const LISTEN_STATES = ['start', 'capture', 'sending', 'sent', 'cancel', 'error'];
// Smaller and larger in turn, as when a card is resized or the phone is turned
const BAR_SIZES = [[560, 380], [240, 200], [900, 700], [320, 240], [240, 640], [1100, 300], [220, 160], [560, 380]];
const LISTEN_STATE_SIZES = [[280, 190], [160, 110], [600, 90]];

// The pages catch up with a new size once a second, so wait a little longer than that
const LOAD_TIME = 1200;
const RESIZE_TIME = 1300;

const problems = [];
let checks = 0;

function check(name, isRight, problem) {
  checks++;
  if (!isRight) problems.push(name + ' ' + problem);
}

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// ---- Sample data ----

const LONG_TEXT = [
  'A fairly long answer with **bold** and `code_that_is_long_enough_to_wrap_somewhere/in/the/middle.swift`.'
    + ' 한국어 문장도 섞어서 길게 써 봅니다. 日本語の文章も混ぜます。',
  '',
  '| a | b |',
  '|---|---|',
  '| 1 | long cell text here |',
  '',
  '```',
  'let x = "' + 'x'.repeat(120) + '"',
  '```',
  '<img src="x" onerror="document.title = 1">',
].join('\n');
const MESSAGES = 30;

// State, heard text, and whether the message can be sent again
const BAR_STATES = [
  ['listen', '', false],
  ['listen', '', true],
  ['capture', 'short', false],
  ['capture', LONG_TEXT, false],
  ['error', LONG_TEXT, true],
];

function sampleSession(number) {
  return {
    tool: 'claude',
    id: 'claude:s' + number,
    pid: 100 + number,
    title: 'Session with a long title ' + number,
    status: number === 1 ? 'busy' : 'idle',
  };
}

// User message, answer and tool call in turn
function sampleMessage(index) {
  const kind = ['u', 'a', 't'][index % 3];
  const isTool = kind === 't';
  return {
    i: index + 1,
    k: kind,
    t: isTool ? 'Bash' : LONG_TEXT,
    s: 'ok',
    d: isTool ? 'run tests' : undefined,
  };
}

function feedSessions(page, numbers) {
  if (page.H.work) page.H.work({ sessions: numbers.map(sampleSession) });
}

// Send a page what PhoneBox would send it. page is the window of the frame
function feed(page, state = 'listen', text = '', messages = MESSAGES, again = false) {
  feedSessions(page, [1, 2, 3, 4]);
  const status = {
    n: 1,
    voice: true,
    speaking: true,
    words: { wake: 'my own word', end: 'end word', cancel: 'cancel word' },
  };
  const chat = { items: Array.from({ length: messages }, (_, index) => sampleMessage(index)), queue: [] };
  const voice = { n: Math.random(), state, text, learn: true, again };
  page.H.push({
    items: {
      'claude-chat': { data: status },
      'claude-chat-s1': { data: chat },
      'claude-voice': { data: voice },
    },
  });
}

// ---- Frames ----

async function openPage(html) {
  const frame = document.createElement('iframe');
  frame.style.border = '0';
  resize(frame, FIRST_SIZE);
  document.body.append(frame);
  await new Promise((resolve) => {
    frame.onload = resolve;
    frame.srcdoc = html;
  });
  return frame;
}

function resize(frame, [width, height]) {
  frame.style.width = width + 'px';
  frame.style.height = height + 'px';
}

// ---- Clipped content ----

function isBarOpen(page) {
  const bar = page.document.getElementById('bar');
  return !!bar && !bar.hidden;
}

function checkElement(page, element) {
  const found = [];
  const id = element.id;
  const box = element.getBoundingClientRect();

  if (box.bottom > page.innerHeight + 1 || box.right > page.innerWidth + 1 || box.top < -1) {
    found.push(id + ' outside');
  }

  // The status line may end in "...", and the log hides what is too wide on purpose
  const mayClip = id === 'step' || (id === 'log' && page.getComputedStyle(element).overflowX === 'hidden');
  if (!mayClip && element.scrollWidth > element.clientWidth + 1) {
    found.push(id + ' x-clip ' + element.scrollWidth + '>' + element.clientWidth);
  }

  if (element.tagName === 'BUTTON' && element.scrollHeight > element.clientHeight + 2) {
    found.push(id + ' y-clip ' + element.scrollHeight + '>' + element.clientHeight);
  }
  const smallest = isBarOpen(page) ? 30 : 50; // the bar needs some of the space
  if (id === 'log' && box.height < smallest) found.push('log h=' + box.height);
  return found;
}

// The guide may scroll, but its first row must be visible. Very low tiles may cut it at the bottom
function isGuideClipped(page) {
  const guide = page.document.getElementById('guide');
  if (!guide || !guide.offsetHeight || isBarOpen(page)) return false; // in the bar it is above the button
  const firstRow = guide.children[0].getBoundingClientRect();
  const mic = page.document.getElementById('mic').getBoundingClientRect();
  const underMic = firstRow.top < mic.bottom - 1;
  const belowPage = firstRow.bottom > page.innerHeight + 1 && page.innerHeight >= 110;
  return underMic || belowPage;
}

function checkClipping(name, page) {
  const found = [];
  const body = page.document.body;
  if (body.scrollWidth > page.innerWidth + 1) found.push('body-x ' + body.scrollWidth);
  if (body.scrollHeight > page.innerHeight + 1) found.push('body-y ' + body.scrollHeight);

  for (const id of ['log', 'guide', 'said', 'step', 'mic', 'speak', 'stop', 'hidden', 'closing', 'restoring', 'head', 'talk', 'bar', 'learn', 'words', 'send', 'discard', 'again']) {
    const element = page.document.getElementById(id);
    if (element && element.offsetWidth) found.push(...checkElement(page, element));
  }
  if (isGuideClipped(page)) found.push('guide row clipped');

  checks++;
  if (found.length) {
    problems.push(name + ' ' + page.innerWidth + 'x' + page.innerHeight + ': ' + found.join('; '));
  }
}

async function checkSizes(name, frame, sizes) {
  const page = frame.contentWindow;
  for (const size of sizes) {
    resize(frame, size);
    await wait(RESIZE_TIME);
    checkClipping(name, page);
    const log = page.document.getElementById('log');
    if (log && log.scrollHeight - log.scrollTop - log.clientHeight > 4) {
      problems.push(name + ' ' + size.join('x') + ': not at bottom');
    }
  }
}

// ---- Listen page ----

async function checkListenPage(language, frame) {
  const page = frame.contentWindow;
  const shows = (id) => page.document.getElementById(id).textContent.includes('my own word');
  if (!shows('wake') || !shows('mic')) problems.push(language + ' does not show the user\'s words');

  // The first tap turns the app off, and a double tap must not turn it on again
  feed(page);
  page.document.getElementById('mic').click();
  page.document.getElementById('mic').click();
  check(language + '/listen', page.calls.join() === 'claude-listen', 'mic ran: ' + page.calls);

  for (const state of LISTEN_STATES) {
    for (const size of LISTEN_STATE_SIZES) {
      resize(frame, size);
      feed(page, state, LONG_TEXT);
      await wait(300);
      const said = page.document.getElementById('said');
      check(language + '/listen:' + state, said.textContent === LONG_TEXT, 'does not show the text');
      check(language + '/listen:' + state, said.clientHeight >= 14, 'text is only ' + said.clientHeight + ' high');
      checkClipping(language + '/listen:' + state, page);
    }
  }
  for (const state of ['error', 'listen']) {
    for (const size of LISTEN_STATE_SIZES) {
      resize(frame, size);
      feed(page, state, LONG_TEXT, 0, true);
      await wait(300);
      checkClipping(language + '/listen:' + state + ' again', page);
    }
  }
  checkMessageButtons(language + '/listen', page);

  const said = page.document.getElementById('said');
  feed(page, 'capture', LONG_TEXT + ' end');
  const end = said.scrollHeight - said.clientHeight;
  check(language + '/listen', end > 0 && said.scrollTop > end - 2, 'does not follow the speech');
  feed(page, 'error', LONG_TEXT);
  check(language + '/listen', said.scrollTop === 0, 'does not show the start of a problem');
}

// The buttons for a message are only there while they can do something
function checkMessageButtons(name, page) {
  const isShown = (id) => page.document.getElementById(id).offsetWidth > 0;
  const shown = () => ['send', 'discard', 'again'].filter(isShown).join();
  for (const state of ['listen', ...LISTEN_STATES]) {
    feed(page, state, 'text');
    check(name + ':' + state, shown() === (state === 'capture' ? 'send,discard' : ''), 'shows ' + shown());
  }
  feed(page, 'error', 'text', 0, true);
  check(name + ':error', shown() === 'again', 'shows ' + shown() + ' after a failure');

  page.calls.length = 0;
  page.document.getElementById('again').click();
  feed(page, 'capture', 'text');
  page.document.getElementById('send').click();
  page.document.getElementById('discard').click();
  const expected = 'claude-message-again,claude-message-send,claude-message-discard';
  check(name, page.calls.join() === expected, 'ran: ' + page.calls);
}

// ---- Chat pages ----

function checkMessages(name, page) {
  const count = (selector) => page.document.querySelectorAll('#log ' + selector).length;
  check(name, count('.row') === MESSAGES, 'shows ' + count('.row') + ' messages');
  for (const tag of ['strong', 'code', 'table', 'pre']) check(name, count(tag) > 0, 'has no <' + tag + '>');
  check(name, count('img') === 0, 'runs HTML from a message');
  check(name, page.document.getElementById('step').textContent !== '', 'has no status line');
}

function checkMarkdown(name, page) {
  const show = (text) => page.markdown(page.document.createElement('div'), text);
  const code = show('````\n```\ninside\n```\n````\nafter');
  check(name, code.querySelector('pre').textContent === '```\ninside\n```', 'splits nested code');
  check(name, show('```one line```\nafter').textContent.includes('one line'), 'loses one-line code');
  const cells = show('| a | b |\n|---|---|\n| x \\| y | z |').querySelectorAll('td');
  check(name, cells.length === 2 && cells[0].textContent === 'x | y', 'splits a cell at an escaped pipe');
}

function touch(page, type, target, y) {
  const event = new page.Event(type, { bubbles: true });
  event.targetTouches = [{ clientY: y }];
  target.dispatchEvent(event);
}

// The old chat may still be moving, or have a finger on it, when the session changes
async function checkTouch(name, page) {
  const log = page.document.getElementById('log');
  const tabs = () => page.document.querySelectorAll('.tab');
  tabs()[0].click();
  log.scrollTop = 500;
  touch(page, 'touchstart', log.children[5], 100);
  touch(page, 'touchmove', log.children[5], 60);
  check(name, log.scrollTop === 540, 'does not scroll by touch');
  tabs()[1].click();
  tabs()[0].click();
  feed(page, 'listen', '', MESSAGES + 2);
  await wait(50);
  check(name, log.querySelectorAll('.row').length === MESSAGES + 2, 'stays frozen after a switch');
}

// Any number of sessions can be reached by a swipe over the tabs
async function checkManyTabs(name, page) {
  const tabs = page.document.getElementById('tabs');
  const isInView = (tab) => {
    const box = tab.getBoundingClientRect();
    const view = tabs.getBoundingClientRect();
    return box.left >= view.left - 1 && box.right <= view.right + 1;
  };
  const numbers = Array.from({ length: 20 }, (_, index) => index + 1);
  feedSessions(page, numbers);
  check(name, tabs.children.length === 20, 'does not show all tabs: ' + tabs.children.length);
  check(name, tabs.scrollWidth > tabs.clientWidth * 2, 'squeezes the tabs together');

  tabs.children[19].click();
  check(name, isInView(tabs.children[19]), 'does not scroll to the chosen tab');
  tabs.children[0].click();
  check(name, isInView(tabs.children[0]), 'does not scroll back to the chosen tab');

  // News about a session must not stop a swipe
  const first = tabs.children[0];
  tabs.scrollLeft = 300;
  const sessions = numbers.map(sampleSession);
  sessions[5].status = 'busy';
  page.H.work({ sessions });
  check(name, tabs.scrollLeft === 300, 'moves the tabs while the user looks at them');
  check(name, tabs.children[0] === first, 'replaces the tabs');
  feedSessions(page, [1, 2, 3, 4]);
  check(name, tabs.children.length === 4, 'keeps tabs of closed sessions');
}

// The cross asks first. A session can be ended on the Mac, or only lose its tab until it is needed again
async function checkClosing(name, page) {
  const get = (id) => page.document.getElementById(id);
  const names = () => [...page.document.querySelectorAll('.tab')].map((tab) => tab.textContent.slice(-1)).join('');
  const shown = () => page.document.querySelector('.tab.on').textContent.slice(-1);
  const pressCross = async (index) => {
    get('tabs').children[index].click();
    await wait(600);
    get('tabs').children[index].querySelector('.close').click();
  };
  const ended = () => page.calls.filter((call) => call[0] === 'claude-close').join();
  feedSessions(page, [1, 2, 3, 4]);

  await pressCross(1);
  check(name, get('close-ask').offsetHeight > 0 && get('close-ask').textContent.includes('title 2'), 'does not ask');
  checkClipping(name + ' closing', page);
  for (const id of ['close-end', 'close-hide', 'close-keep']) {
    const box = get(id).getBoundingClientRect();
    check(name, box.right <= page.innerWidth && box.height >= 30, id + ' does not fit');
  }
  get('close-keep').click();
  check(name, closed() && names() === '1234' && !ended(), 'closes after Cancel');

  await pressCross(1);
  get('close-hide').click();
  check(name, closed() && names() === '134' && shown() === '3', 'hides wrongly: ' + names() + shown());
  check(name, get('hidden').textContent === '+1' && !ended(), 'does not count the hidden tab');
  await pressCross(2);
  get('close-hide').click();
  check(name, names() === '13' && shown() === '3', 'hides the last one wrongly: ' + names() + shown());
  const choices = () => [...get('choices').children];
  get('hidden').click();
  check(name, choices().map((choice) => choice.textContent.slice(-1)).join('') === '24', 'does not offer both');
  checkClipping(name + ' restoring', page);
  choices()[1].click();
  check(name, names() === '134' && shown() === '4', 'brings back another tab: ' + names() + shown());
  check(name, !get('restoring').offsetHeight, 'keeps asking which tab');
  get('hidden').click();
  choices()[0].click();
  check(name, names() === '1234' && !get('hidden').offsetWidth, 'does not bring the last one back');

  // A busy session stays hidden until it starts to work again
  await pressCross(0);
  get('close-hide').click();
  feedSessions(page, [1, 2, 3, 4]);
  check(name, names() === '234', 'shows a busy session again at once: ' + names());
  const sessions = [1, 2, 3, 4].map(sampleSession);
  sessions[0].status = 'idle';
  page.H.work({ sessions });
  check(name, names() === '234', 'shows an idle session again: ' + names());
  sessions[0].waitingFor = 'permission';
  page.H.work({ sessions });
  check(name, names() === '1234', 'keeps a waiting session hidden: ' + names());

  // The other way: it waits while it works, without a break
  feedSessions(page, [1, 2, 3, 4]);
  await pressCross(0);
  get('close-hide').click();
  check(name, names() === '234', 'does not hide it again');
  page.H.work({ sessions: [{ ...sampleSession(1), waitingFor: 'permission' }, ...[2, 3, 4].map(sampleSession)] });
  check(name, names() === '1234', 'keeps a busy session hidden when it waits: ' + names());
  check(name, get('tabs').querySelector('.on .name').getAttribute('aria-pressed') === 'true', 'does not say which tab is chosen');
  // Hidden while it waits, the edge still tells
  await pressCross(0);
  get('close-hide').click();
  check(name, names() === '234' && page.document.body.classList.contains('waiting'), 'hides that one waits');
  // It works again after the answer
  page.H.work({ sessions: [{ ...sampleSession(1), status: 'busy' }, ...[2, 3, 4].map(sampleSession)] });
  check(name, names() === '1234', 'keeps a session hidden when it goes on: ' + names());
  feedSessions(page, [1, 2, 3, 4]);
  await pressCross(0);
  get('close-hide').click();
  // After a new id it is still the same session
  page.H.work({ sessions: [{ ...sampleSession(1), id: 'claude:new' }, ...[2, 3, 4].map(sampleSession)] });
  check(name, names() === '234', 'shows a hidden session with a new id: ' + names());

  for (const index of [0, 0, 0]) {
    await pressCross(index);
    get('close-hide').click();
  }
  check(name, get('hidden').textContent === '+4' && get('log').textContent.includes('+'), 'says nothing is running');
  while (!get('hidden').hidden) {
    get('hidden').click();
    choices()[0].click();
  }

  // A double tap on another tab only chooses it
  feedSessions(page, [1, 2, 3, 4]);
  get('tabs').children[2].click();
  get('tabs').children[2].querySelector('.close').click();
  check(name, closed(), 'asks after a double tap');

  // PhoneBox leaves out a hidden session just when the user switches to it by voice
  await pressCross(1);
  get('close-hide').click();
  feedSessions(page, [1, 3, 4]);
  page.H.push({ items: { 'claude-voice': { at: 1900000, data: { pick: { id: 'claude:s2', at: 1900 } } } } });
  feedSessions(page, [1, 2, 3, 4]);
  check(name, names() === '1234' && shown() === '2', 'loses a switch by voice: ' + names() + ' ' + shown());

  // A switch by voice leaves the question behind
  await pressCross(1);
  const push = (at) => page.H.push({ items: { 'claude-voice': { at: at * 1000, data: { pick: { id: 'claude:s4', at } } } } });
  push(2000);
  check(name, closed() && shown() === '4', 'still asks after a switch by voice: ' + shown());
  feed(page);

  await pressCross(3);
  feedSessions(page, [1, 2, 3]);
  check(name, closed(), 'still asks about a session that is gone');

  await pressCross(1);
  get('close-end').click();
  check(name, ended() === 'claude-close,102' && names() === '13', 'does not end the session: ' + ended());
  feedSessions(page, [1, 2, 3, 4]);
  await wait(16000);
  check(name, names() === '1234', 'hides a session that did not end: ' + names());

  function closed() {
    return !get('closing').offsetHeight;
  }
}

// The edge of the card tells that any session waits for the user, and must not catch taps
async function checkWaiting(name, page) {
  const edge = () => page.getComputedStyle(page.document.body, '::after');
  const isMarked = () => edge().content !== 'none';
  check(name, !isMarked(), 'marks the card while nobody waits');
  const sessions = [1, 2, 3, 4].map(sampleSession);
  sessions[3].waitingFor = 'permission';
  page.H.work({ sessions });
  check(name, isMarked(), 'does not mark the card while another session waits');
  check(name, edge().pointerEvents === 'none', 'the mark catches taps');
  checkClipping(name + ' waiting', page);
  // The line at the bottom names it and leads to it, also if its tab is hidden
  const step = page.document.getElementById('step');
  const shown = () => page.document.querySelector('.tab.on').textContent.slice(-1);
  check(name, !step.disabled && step.textContent.includes('4'), 'does not say who waits: ' + step.textContent);
  sessions[2].waitingFor = 'permission';
  page.H.work({ sessions });
  check(name, step.textContent.endsWith('+1'), 'does not count who waits: ' + step.textContent);
  page.document.querySelectorAll('.tab')[3].click();
  await wait(600);
  page.document.querySelectorAll('.tab')[3].querySelector('.close').click();
  page.document.getElementById('close-hide').click();
  page.document.querySelectorAll('.tab')[0].click();
  delete sessions[2].waitingFor;
  page.H.work({ sessions });
  step.click();
  check(name, shown() === '4' && step.disabled, 'does not go to who waits: ' + shown());
  page.document.querySelectorAll('.tab')[0].click();
  feedSessions(page, [1, 2, 3, 4]);
  check(name, !isMarked(), 'keeps the mark after the answer');
}

// PhoneBox may leave out a session for a moment
async function checkMissingSession(name, page) {
  const shown = () => {
    const tab = page.document.querySelector('.tab.on');
    return tab && tab.textContent.slice(-1);
  };
  page.document.querySelectorAll('.tab')[1].click();
  feedSessions(page, [1, 3]);
  await wait(3000);
  feedSessions(page, [1, 2, 3]);
  check(name, shown() === '2', 'left the session after a short gap: ' + shown());
  feedSessions(page, [1, 3]);
  await wait(12000);
  check(name, shown() === '1', 'waits for a session that ended: ' + shown());

  // The clock of the phone may be wrong, so only the times from the Mac count
  const at = 1000;
  page.H.push({ 'claude-voice': { at: at * 1000 + 500, data: { pick: { id: 'claude:s3', at } } } });
  check(name, shown() === '3', 'ignores a switch by voice: ' + shown());
}

// Reading older messages while resizing: the message at the top must stay
async function checkReading(name, frame) {
  const page = frame.contentWindow;
  const log = page.document.getElementById('log');
  const topMessage = () => {
    const isVisible = (row) => row.offsetTop + row.offsetHeight > log.scrollTop + 1;
    return [...log.children].find(isVisible).dataset.i;
  };

  log.dispatchEvent(new page.WheelEvent('wheel'));
  log.scrollTop = log.scrollHeight * 0.5;
  await wait(200);
  const before = topMessage();
  feed(page, 'listen', '', MESSAGES + 1);
  check(name, topMessage() === before, 'reading jumped when a message arrived');

  for (const size of READING_SIZES) {
    resize(frame, size);
    await wait(RESIZE_TIME);
    checks++;
    const after = topMessage();
    if (after !== before) {
      problems.push(name + ' reading jumped ' + before + '->' + after + ' at ' + size.join('x'));
    }
  }
}

// A brush of the finger must not stop the log, and reading stops it only for a while
async function checkFollowing(name, page) {
  const log = page.document.getElementById('log');
  const distance = () => log.scrollHeight - log.scrollTop - log.clientHeight;
  const moveUp = (pixels) => {
    log.dispatchEvent(new page.WheelEvent('wheel'));
    log.scrollTop = log.scrollHeight - log.clientHeight - pixels;
  };

  feed(page);
  page.document.querySelectorAll('.tab')[0].click();
  moveUp(40);
  feed(page, 'listen', '', MESSAGES + 2);
  check(name, distance() < 4, 'stops following after a brush: ' + distance());

  moveUp(200);
  feed(page, 'listen', '', MESSAGES + 3);
  check(name, distance() > 150, 'does not stay while the user reads: ' + distance());
  // A long answer takes minutes to read. Move the clock of the page instead of waiting
  const realNow = page.Date.now;
  const later = async (minutes) => {
    page.Date.now = () => realNow() + minutes * 60000;
    await wait(1100);
  };
  await later(4);
  check(name, distance() > 150, 'jumps to the end while the user reads: ' + distance());
  await later(6);
  check(name, distance() < 4, 'does not follow again after reading: ' + distance());
  page.Date.now = realNow;
}

// The voice page may only choose the speech target while it is visible.
// A tap chooses the session, but must not bring its tab to the front on the Mac
async function checkVoicePage(page) {
  const calls = () => JSON.stringify(page.calls.filter((call) => call[0] !== 'claude-chat-sync'));
  if (calls() !== '[]') problems.push('ran while hidden: ' + calls());

  page.show(1);
  await wait(50);
  if (calls() !== '[["claude-target",101]]') problems.push('shown page ran: ' + calls());

  page.document.querySelectorAll('.tab')[1].click();
  await wait(50);
  const lastCall = page.calls[page.calls.length - 1];
  if (lastCall.join() !== 'claude-target,102') problems.push('tap: ' + lastCall);

  const callsBefore = page.calls.length;
  page.document.querySelectorAll('.tab')[1].click();
  await wait(50);
  const again = page.calls.slice(callsBefore).join();
  if (again !== 'claude-target,102') problems.push('second tap on the same session ran: ' + again);

  const stop = page.document.getElementById('stop');
  check('stop button', stop.offsetWidth > 0, 'is not shown while an answer is read');
  stop.click();
  await wait(50);
  const stopCall = page.calls[page.calls.length - 1].join();
  check('stop button', stopCall === 'claude-voice-stop', 'ran: ' + stopCall);
  check('stop button', stop.offsetWidth === 0, 'stays after a tap');
}

// The bar of the chat page: closed at first, and the log must fit and keep its place in every state and size
async function checkTalkBar(name, frame) {
  const page = frame.contentWindow;
  const get = (id) => page.document.getElementById(id);
  const log = get('log');
  const isShown = (id) => get(id).offsetWidth > 0;
  const distance = () => log.scrollHeight - log.scrollTop - log.clientHeight;
  const calls = () => page.calls.map((call) => call.join()).filter((call) => call !== 'claude-chat-sync').join(' ');

  page.calls.length = 0;
  page.show(1);
  check(name, !isShown('bar'), 'shows the bar before a tap');
  check(name, isShown('speak') && isShown('stop'), 'cannot turn reading off while the bar is closed');
  page.document.querySelectorAll('.tab')[1].click();
  check(name, calls() === '', 'chooses a session while the bar is closed: ' + calls());
  page.document.querySelectorAll('.tab')[0].click();

  get('down').click();
  get('talk').click();
  await wait(RESIZE_TIME);
  check(name, isShown('bar'), 'does not open the bar');
  check(name, get('talk').getAttribute('aria-expanded') === 'true', 'does not say the bar is open');
  check(name, calls() === 'claude-target,101', 'opening the bar ran: ' + calls());

  // The button must look different when the bar is closed, also while the Mac listens
  const look = () => page.getComputedStyle(get('talk')).borderColor + page.getComputedStyle(get('talk')).backgroundColor;
  const openLook = look();
  get('talk').click();
  check(name, !isShown('bar') && look() !== openLook, 'the button looks the same with the bar closed');
  get('talk').click();
  check(name, isShown('bar') && look() === openLook, 'the button does not show that the bar is open');

  for (const [state, text, again] of BAR_STATES) {
    for (const size of BAR_SIZES) {
      const label = name + '/bar:' + state + (again ? ' again ' : ' ') + size.join('x');
      resize(frame, size);
      await wait(RESIZE_TIME);
      feed(page, state, text, MESSAGES, again);
      await wait(RESIZE_TIME);
      checkClipping(label, page);
      check(label, distance() < 4, 'not at bottom: ' + distance());
      const rows = [get('head'), get('box'), get('step'), get('bar')]
        .filter((row) => row.offsetHeight).map((row) => row.getBoundingClientRect());
      check(label, rows.every((row, i) => !i || row.top >= rows[i - 1].bottom - 1), 'parts overlap');
      if (state !== 'listen') check(label, get('said').clientHeight >= 14, 'hides the heard text');
    }
  }
  checkMessageButtons(name + '/bar', page);

  // Opening, closing and resizing while reading older messages
  resize(frame, FIRST_SIZE);
  feed(page);
  await wait(RESIZE_TIME);
  const topMessage = () => [...log.children].find((row) => row.offsetTop + row.offsetHeight > log.scrollTop + 1).dataset.i;
  log.dispatchEvent(new page.WheelEvent('wheel'));
  log.scrollTop = log.scrollHeight * 0.5;
  await wait(RESIZE_TIME);
  const before = topMessage();
  for (const size of [[320, 240], [900, 700], [560, 380]]) {
    resize(frame, size);
    get('talk').click();
    await wait(RESIZE_TIME);
    check(name + '/bar', topMessage() === before, 'reading jumped ' + before + '->' + topMessage() + ' at ' + size);
  }

  // Closed again: listening goes on, and the microphone shows it
  check(name, !isShown('bar') && isShown('speak'), 'does not close only the bar');
  const dot = page.getComputedStyle(get('talk'), '::after');
  check(name, dot.backgroundColor === 'rgb(74, 222, 128)', 'does not show that the Mac listens');
  check(name, !page.calls.some((call) => call[0] === 'claude-listen'), 'turned listening on or off');
  get('down').click();
}

// The page starts the sync script when it is silent, but not while the Mac is away
async function checkSyncStart(name, page) {
  const isStarted = () => page.calls.some((call) => call[0] === 'claude-chat-sync');
  page.H.online(false);
  await wait(46000);
  check(name, !isStarted(), 'starts the sync script while the Mac is away');
  page.H.online(true);
  await wait(1100);
  check(name, isStarted(), 'never starts the sync script');
}

// A screen reader would read only the emoji of these buttons
function checkLabels(name, page) {
  for (const button of page.document.querySelectorAll('button')) {
    const hasWords = /\p{L}/u.test(button.textContent + (button.getAttribute('aria-label') || ''));
    check(name, hasWords, button.id + ' has no name');
  }
  // The page holds listen.html too, so the same id could be used twice
  const ids = [...page.document.querySelectorAll('[id]')].map((element) => element.id);
  check(name, new Set(ids).size === ids.length, 'uses an id twice: ' + ids.sort());
  const toggle = page.document.querySelector('#learn, #speak');
  if (toggle) check(name, toggle.getAttribute('aria-pressed') === 'true', toggle.id + ' does not say it is on');
}

// ---- Run and report ----

async function checkPage(language, kind, html) {
  const name = language + '/' + kind;
  const frame = await openPage(html);
  const page = frame.contentWindow;
  feed(page);
  await wait(LOAD_TIME);
  checkLabels(name, page);

  if (kind === 'listen') {
    await checkSizes(name, frame, LISTEN_SIZES);
    await checkListenPage(language, frame);
  } else {
    await checkSizes(name, frame, CHAT_SIZES);
    checkMessages(name, page);
    checkMarkdown(name, page);
    await checkReading(name, frame);
    page.document.getElementById('down').click();
    const log = page.document.getElementById('log');
    check(name, log.scrollHeight - log.scrollTop - log.clientHeight < 4, 'button does not go to the newest');
    if (kind === 'voice-chat') await checkVoicePage(page);
    else await checkTalkBar(name, frame);
    await checkWaiting(name, page);
    await checkTouch(name, page);
    await checkManyTabs(name, page);
    await checkMissingSession(name, page);
    await checkSyncStart(name, page);
    await checkFollowing(name, page);
    await checkClosing(name, page); // last, because it takes longer than the sync script may be silent
  }
  for (const error of page.errors) problems.push(name + ' error: ' + error);
  frame.remove();
}

function report(text) {
  const result = document.createElement('pre');
  result.id = 'r';
  result.textContent = text;
  document.body.replaceChildren(result);
}

async function run() {
  for (const [language, pages] of Object.entries(PAGES)) {
    for (const [kind, html] of Object.entries(pages)) await checkPage(language, kind, html);
  }
  report('checks ' + checks + '\n' + (problems.join('\n') || 'all ok'));
}

run().catch((error) => report('ERR ' + error.stack));
