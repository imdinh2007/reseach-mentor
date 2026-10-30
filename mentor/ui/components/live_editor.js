export function remapMarks(marks, oldText, newText) {
  let prefix = 0;
  while (prefix < oldText.length && prefix < newText.length && oldText[prefix] === newText[prefix]) prefix += 1;
  let suffix = 0;
  while (suffix < oldText.length - prefix && suffix < newText.length - prefix &&
    oldText[oldText.length - 1 - suffix] === newText[newText.length - 1 - suffix]) suffix += 1;
  const delta = newText.length - oldText.length;
  return marks.flatMap((mark) => {
    if (mark.end <= prefix) return [mark];
    if (mark.start >= oldText.length - suffix) return [{ ...mark, start: mark.start + delta, end: mark.end + delta }];
    return [];
  });
}

export function applyReplacement(text, mark, replacement, marks = []) {
  if (text.slice(mark.start, mark.end) !== mark.original) return null;
  const changed = text.slice(0, mark.start) + replacement + text.slice(mark.end);
  const remaining = marks.filter((item) => item.id !== mark.id);
  return { text: changed, marks: remapMarks(remaining, text, changed), caret: mark.start + replacement.length };
}

export function makePayload(type, text, seq, extra = {}) {
  return { type, text, seq, ...extra };
}

export function codePointToUtf16(text, offset) {
  return Array.from(text).slice(0, Math.max(0, offset)).join('').length;
}

export function characterCount(text) { return Array.from(text).length; }

export function incomingCharacterCount(inputType, data) {
  if (data) return characterCount(data);
  return ['insertLineBreak', 'insertParagraph'].includes(inputType) ? 1 : 0;
}

export function offsetToNode(nodes, offset) {
  const found = nodes.find((item) => offset >= item.start && offset <= item.end);
  return found ? { node: found.node, offset: Math.min(found.node.textContent.length, offset - found.start) } : null;
}

export function nodeOffset(nodes, node, offset) {
  const found = nodes.find((item) => item.node === node);
  return found ? found.start + offset : null;
}

export function locateMark(offset, marks) {
  // Caret APIs can return null for blank lines or element boundaries.
  if (typeof offset !== 'number' || !Number.isFinite(offset)) return null;
  return marks.find((mark) => offset >= mark.start && offset < mark.end) || null;
}

export function preparePopover(state, mark) {
  clearTimeout(state.hideTimer);
  state.hideTimer = null;
  return state.active?.id === mark.id && !state.popover.hidden;
}

const instances = new WeakMap();

export function readEditor(root) {
  let value = '';
  const nodes = [];
  const visit = (node) => {
    if (node.nodeType === 3) {
      const start = value.length;
      value += node.nodeValue;
      nodes.push({ node, start, end: value.length });
    } else if (node.nodeName === 'BR') {
      if (!node.hasAttribute?.('data-live-sentinel')) value += '\n';
    }
    else {
      const block = node !== root && ['DIV', 'P'].includes(node.nodeName);
      if (block && value && !value.endsWith('\n')) value += '\n';
      for (const child of node.childNodes) visit(child);
    }
  };
  for (const child of root.childNodes) visit(child);
  return { text: value, nodes };
}

function plainText(root) { return readEditor(root).text; }

export function writeText(editor, text) {
  editor.replaceChildren();
  const lines = text.split('\n');
  lines.forEach((line, index) => {
    if (index) editor.append(document.createElement('br'));
    if (line) editor.append(document.createTextNode(line));
  });
  if (text.endsWith('\n')) {
    const sentinel = document.createElement('br');
    sentinel.setAttribute('data-live-sentinel', 'true');
    editor.append(sentinel);
  }
}

function textNodes(root) { return readEditor(root).nodes; }

function rangeFor(editor, mark) {
  const nodes = textNodes(editor);
  const first = offsetToNode(nodes, mark.start);
  const last = offsetToNode(nodes, mark.end);
  if (!first || !last) return null;
  const range = document.createRange();
  range.setStart(first.node, first.offset);
  range.setEnd(last.node, last.offset);
  return range;
}

function getCaretOffset(editor, event) {
  let range;
  if (document.caretPositionFromPoint) {
    const point = document.caretPositionFromPoint(event.clientX, event.clientY);
    if (point) { range = document.createRange(); range.setStart(point.offsetNode, point.offset); }
  } else if (document.caretRangeFromPoint) range = document.caretRangeFromPoint(event.clientX, event.clientY);
  if (!range || !editor.contains(range.startContainer)) return null;
  const nodes = textNodes(editor);
  return nodeOffset(nodes, range.startContainer, range.startOffset);
}

function installHighlights(marks, active, editor) {
  if (!window.CSS?.highlights || typeof Highlight === 'undefined') return;
  editor?.classList.toggle('mentor-live-hover-spelling', active?.kind === 'spelling');
  editor?.classList.toggle('mentor-live-hover-grammar', active?.kind === 'grammar' || active?.kind === 'punctuation');
  const spelling = [], grammar = [], hover = [];
  for (const mark of marks) {
    const range = rangeFor(editor, mark);
    if (!range) continue;
    if (mark.kind === 'spelling') spelling.push(range); else grammar.push(range);
    if (active?.id === mark.id) hover.push(range);
  }
  CSS.highlights.set('mentor-spelling', new Highlight(...spelling));
  CSS.highlights.set('mentor-grammar', new Highlight(...grammar));
  CSS.highlights.set('mentor-hover', new Highlight(...hover));
}

function makeButton(label, action) {
  const button = document.createElement('button');
  button.type = 'button'; button.textContent = label; button.addEventListener('click', action);
  return button;
}

export default function (component) {
  const { parentElement, data, setTriggerValue } = component;
  let instance = instances.get(parentElement);
  if (!instance) {
    const shell = document.createElement('div'); shell.className = 'mentor-live-shell';
    const editor = document.createElement('div'); editor.id = 'mentor-live-editor'; editor.className = 'mentor-live-editor';
    editor.contentEditable = 'plaintext-only'; editor.setAttribute('role', 'textbox');
    editor.setAttribute('aria-multiline', 'true');
    const status = document.createElement('div'); status.id = 'mentor-live-status';
    status.className = 'mentor-live-status'; status.setAttribute('aria-live', 'polite');
    const popover = document.createElement('div'); popover.id = 'mentor-live-popover';
    popover.className = 'mentor-live-popover'; popover.hidden = true;
    shell.append(editor, status, popover); parentElement.append(shell);
    instance = { shell, editor, status, popover, marks: [], active: null, seq: Date.now(),
      lastSent: '', lastCheckText: '', changedAt: Date.now(), lastCheckAt: 0, checkInFlight: false,
      data: null, timer: null, hideTimer: null, pointerInPopover: false, listenersAdded: false };
    instances.set(parentElement, instance);
  }
  const state = instance;
  state.data = data;
  state.setTriggerValue = setTriggerValue;
  const oldDataText = state.lastDataText;
  if (oldDataText === undefined || state.rev !== data.rev) {
    writeText(state.editor, data.text || '');
    state.rev = data.rev;
    state.lastSent = data.text || '';
    if (oldDataText === undefined) state.lastCheckText = data.text || '';
    state.lastInputText = data.text || '';
    state.changedAt = Date.now();
  }
  state.lastDataText = data.text || '';
  state.editor.dataset.placeholder = data.labels?.placeholder || '';
  state.editor.setAttribute('aria-label', data.labels?.aria_label || '');
  state.editor.setAttribute('contenteditable', 'plaintext-only');
  if (state.editor.contentEditable !== 'plaintext-only') state.editor.contentEditable = 'true';
  state.editor.setAttribute('data-max-chars', String(data.max_chars || 3000));
  state.status.textContent = data.status_text || '';
  const localText = plainText(state.editor);
  const receivedMarks = (data.marks || []).map((mark) => ({
    ...mark, start: codePointToUtf16(data.text || '', mark.start), end: codePointToUtf16(data.text || '', mark.end),
  }));
  state.marks = data.text === localText ? receivedMarks : remapMarks(receivedMarks, data.text || '', localText);
  if (state.checkInFlight && Number(data.ack_seq || 0) >= (state.checkSeq || Infinity)) state.checkInFlight = false;
  if (state.checkInFlight) {
    state.status.classList.add('mentor-live-checking');
    state.status.textContent = data.labels?.checking || '';
  } else state.status.classList.remove('mentor-live-checking');

  const currentText = () => plainText(state.editor);
  const emit = (type, extra = {}) => {
    const text = currentText(); state.seq += 1;
    state.setTriggerValue('event', makePayload(type, text, state.seq, extra));
    state.lastSent = text;
    if (type === 'check') { state.lastCheckText = text; state.lastCheckAt = Date.now(); state.checkInFlight = true; state.checkSeq = state.seq;
      state.status.classList.add('mentor-live-checking');
      state.status.textContent = state.data.labels?.checking || ''; }
  };
  const closePopover = () => { state.popover.hidden = true; state.active = null; installHighlights(state.marks, null, state.editor); };
  const showPopover = (mark) => {
    if (preparePopover(state, mark)) return;
    state.active = mark; state.popover.replaceChildren();
    const chip = document.createElement('span'); chip.className = `mentor-live-chip mentor-live-kind-${mark.kind}`;
    chip.textContent = state.data.labels?.[`kind_${mark.kind}`] || ''; state.popover.append(chip);
    const change = document.createElement('div'); change.className = 'mentor-live-change';
    const old = document.createElement('del'); old.textContent = mark.original;
    const next = document.createElement('strong'); next.textContent = ` → ${mark.replacement}`;
    change.append(old, next); state.popover.append(change);
    if (mark.reason) { const reason = document.createElement('div'); reason.className = 'mentor-live-reason';
      reason.textContent = mark.reason; state.popover.append(reason); }
    if (mark.kind === 'spelling' && !mark.candidates?.length) {
      const none = document.createElement('div'); none.className = 'mentor-live-reason';
      none.textContent = state.data.labels?.no_candidates || ''; state.popover.append(none); }
    const actions = document.createElement('div'); actions.className = 'mentor-live-actions';
    if (mark.kind === 'spelling') {
      for (const candidate of (mark.candidates || []).slice(0, 3)) actions.append(makeButton(candidate, () => accept(candidate)));
    } else actions.append(makeButton(state.data.labels?.accept || '', () => accept(mark.replacement)));
    actions.append(makeButton(state.data.labels?.ignore || '', () => {
      state.marks = state.marks.filter((item) => item.id !== mark.id); closePopover();
      emit('ignore', { mark_id: mark.id }); installHighlights(state.marks, null, state.editor);
    }));
    if (mark.kind === 'spelling') actions.append(makeButton(state.data.labels?.add_word || '', () => {
      state.marks = state.marks.filter((item) => !(item.kind === 'spelling' && item.original.toLowerCase() === mark.original.toLowerCase()));
      closePopover(); emit('add_word', { word: mark.original.replace(/’/g, "'") });
      installHighlights(state.marks, null, state.editor);
    }));
    state.popover.append(actions); state.popover.hidden = false;
    const range = rangeFor(state.editor, mark);
    const rects = range?.getClientRects?.();
    const rect = rects?.length ? (state.pointerPoint
      ? Array.from(rects).find((item) => state.pointerPoint.x >= item.left && state.pointerPoint.x <= item.right
        && state.pointerPoint.y >= item.top && state.pointerPoint.y <= item.bottom) || rects[0]
      : rects[0]) : range?.getBoundingClientRect();
    if (rect) { const width = state.popover.offsetWidth, height = state.popover.offsetHeight;
      const left = Math.max(10, Math.min(innerWidth - width - 10, rect.left));
      const top = rect.top >= height + 12 ? rect.top - height - 8 : Math.min(innerHeight - height - 10, rect.bottom + 8);
      state.popover.style.left = `${left}px`; state.popover.style.top = `${Math.max(10, top)}px`; }
    installHighlights(state.marks, mark, state.editor);
  };
  const accept = (replacement) => {
    const mark = state.active; if (!mark) return;
    const before = currentText();
    const wasLastChecked = before === state.lastCheckText;
    const next = applyReplacement(before, mark, replacement, state.marks);
    if (!next) return closePopover();
    if (characterCount(next.text) > Number(state.data?.max_chars || 3000)) return;
    writeText(state.editor, next.text); state.marks = next.marks;
    state.lastInputText = next.text;
    state.editor.focus();
    const point = offsetToNode(textNodes(state.editor), next.caret);
    if (point) { const selection = getSelection(), range = document.createRange(); range.setStart(point.node, point.offset); range.collapse(true); selection.removeAllRanges(); selection.addRange(range); }
    closePopover(); emit('accept', { mark_id: mark.id, replacement }); installHighlights(state.marks, null, state.editor);
    if (wasLastChecked) state.lastCheckText = next.text;
  };
  const scheduleHide = () => { clearTimeout(state.hideTimer); state.hideTimer = setTimeout(() => {
    const focused = state.popover.contains(document.activeElement);
    const selection = getSelection();
    const caretMark = selection?.anchorNode && state.editor.contains(selection.anchorNode)
      ? locate(nodeOffset(textNodes(state.editor), selection.anchorNode, selection.anchorOffset)) : null;
    if (!state.pointerInPopover && !state.popover.matches(':hover') && !focused
      && !(state.keyboardActive && caretMark?.id === state.active?.id)) closePopover(); }, 200); };
  const locate = (offset) => locateMark(offset, state.marks);
  if (!state.listenersAdded) {
    const maxChars = () => Number(state.data?.max_chars || 3000);
    state.editor.addEventListener('beforeinput', (event) => {
      if (!event.inputType?.startsWith('insert')) return;
      const selection = getSelection(); const selected = Array.from(selection?.toString() || '').length;
      const incoming = incomingCharacterCount(event.inputType, event.data);
      if (characterCount(currentText()) - selected + incoming > maxChars()) event.preventDefault();
    });
    state.editor.addEventListener('paste', (event) => {
      event.preventDefault(); const pasted = event.clipboardData?.getData('text/plain') || '';
      const selection = getSelection(); const selected = Array.from(selection?.toString() || '').length;
      const room = Math.max(0, maxChars() - characterCount(currentText()) + selected);
      document.execCommand('insertText', false, Array.from(pasted).slice(0, room).join(''));
    });
    state.editor.addEventListener('input', () => {
      const text = currentText();
      const previousText = state.lastInputText !== undefined ? state.lastInputText : state.lastSent;
      state.marks = remapMarks(state.marks, previousText, text);
      state.lastInputText = text; state.changedAt = Date.now(); state.checkInFlight = false;
      if (state.data?.paused) state.data = { ...state.data, paused: false };
      installHighlights(state.marks, state.active, state.editor);
    });
    state.editor.addEventListener('mousemove', (event) => {
      state.keyboardActive = false;
      state.pointerPoint = { x: event.clientX, y: event.clientY };
      const mark = locate(getCaretOffset(state.editor, event)); if (mark) showPopover(mark); else scheduleHide();
    });
    state.editor.addEventListener('pointerdown', (event) => {
      state.pointerPoint = { x: event.clientX, y: event.clientY };
      const mark = locate(getCaretOffset(state.editor, event)); if (mark) showPopover(mark);
    });
    state.selectionHandler = () => {
      const selection = getSelection(); if (!selection?.anchorNode || !state.editor.contains(selection.anchorNode)) return;
      state.pointerPoint = null;
      const offset = nodeOffset(textNodes(state.editor), selection.anchorNode, selection.anchorOffset);
      const mark = locate(offset); if (mark) { state.keyboardActive = true; showPopover(mark); }
      else { state.keyboardActive = false; scheduleHide(); }
    };
    state.editor.addEventListener('blur', () => { if (currentText() !== state.lastSent) emit('sync'); scheduleHide(); });
    state.editor.addEventListener('keydown', (event) => { if (event.key === 'Escape') closePopover(); });
    state.popover.addEventListener('mouseenter', () => { state.pointerInPopover = true; clearTimeout(state.hideTimer); });
    state.popover.addEventListener('mouseleave', () => { state.pointerInPopover = false; scheduleHide(); });
    state.popover.addEventListener('focusout', () => setTimeout(scheduleHide, 0));
    state.editor.addEventListener('mouseleave', scheduleHide);
    state.shell.addEventListener('scroll', closePopover, true);
    state.scrollHandler = closePopover;
    state.listenersAdded = true;
  }
  document.removeEventListener('selectionchange', state.selectionHandler);
  document.addEventListener('selectionchange', state.selectionHandler);
  window.removeEventListener('scroll', state.scrollHandler, true);
  window.addEventListener('scroll', state.scrollHandler, true);
  if (state.timer) clearInterval(state.timer);
  state.timer = setInterval(() => {
    const now = Date.now(), text = currentText(), changed = text !== state.lastCheckText;
    const ready = now - state.changedAt >= 2000 && now - state.lastCheckAt >= state.data.interval_ms;
    if (!state.data.paused && ready && (changed || state.data.more_pending)) emit('check');
    else if (text !== state.lastSent && now - state.changedAt >= 2000) emit('sync');
  }, 1000);
  installHighlights(state.marks, state.active, state.editor);
  return () => {
    clearInterval(state.timer); state.timer = null; clearTimeout(state.hideTimer);
    document.removeEventListener('selectionchange', state.selectionHandler);
    window.removeEventListener('scroll', state.scrollHandler, true);
  };
}
