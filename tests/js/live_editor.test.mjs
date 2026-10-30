import test from 'node:test';
import assert from 'node:assert/strict';
import { applyReplacement, characterCount, codePointToUtf16, incomingCharacterCount, locateMark, makePayload, nodeOffset, offsetToNode, preparePopover, readEditor, remapMarks, writeText } from '../../mentor/ui/components/live_editor.js';

test('remapMarks keeps prefix marks, shifts suffix marks, and drops edited marks', () => {
  const marks = [
    { id: 'a', start: 1, end: 3 },
    { id: 'b', start: 8, end: 10 },
    { id: 'c', start: 10, end: 12 },
  ];
  assert.deepEqual(remapMarks(marks, 'abcde fghij klmno', 'abcde Xfghij klmno'), [
    marks[0], { ...marks[1], start: 9, end: 11 }, { ...marks[2], start: 11, end: 13 },
  ]);
});

test('applyReplacement checks the old span and shifts later marks', () => {
  const mark = { id: 'fix', start: 5, end: 8, original: 'bad' };
  const marks = [mark, { id: 'later', start: 9, end: 13 }];
  const result = applyReplacement('A is bad text.', mark, 'good', marks);
  assert.equal(result.text, 'A is good text.');
  assert.equal(result.caret, 9);
  assert.deepEqual(result.marks, [{ id: 'later', start: 10, end: 14 }]);
  assert.equal(applyReplacement('A is fine.', mark, 'good'), null);
});

test('offset helpers map document text nodes and payloads keep the sequence', () => {
  const first = { textContent: 'one' }, second = { textContent: 'two' };
  const nodes = [{ node: first, start: 0, end: 3 }, { node: second, start: 4, end: 7 }];
  assert.deepEqual(offsetToNode(nodes, 5), { node: second, offset: 1 });
  assert.equal(nodeOffset(nodes, second, 2), 6);
  assert.deepEqual(makePayload('check', 'A sentence.', 12), { type: 'check', text: 'A sentence.', seq: 12 });
});

test('hovering a mark cancels a pending hide even when that popover is already open', () => {
  const state = { hideTimer: 123, active: { id: 'same' }, popover: { hidden: false } };
  assert.equal(preparePopover(state, { id: 'same' }), true);
  assert.equal(state.hideTimer, null);
});

test('null caret offsets from blank lines and element boundaries do not select offset zero', () => {
  const mark = { id: 'first', start: 0, end: 3 };
  assert.equal(locateMark(null, [mark]), null);
  assert.equal(locateMark(undefined, [mark]), null);
  assert.equal(locateMark(0, [mark]), mark);
  const text = { textContent: 'abc' }, elementBoundary = { nodeType: 1 };
  assert.equal(nodeOffset([{ node: text, start: 0, end: 3 }], elementBoundary, 0), null);
  assert.equal(locateMark(null, [mark]), null);
});

const textNode = (value) => ({ nodeType: 3, nodeValue: value, textContent: value });
const element = (name, ...childNodes) => ({ nodeType: 1, nodeName: name, childNodes,
  hasAttribute: () => false });
const br = (sentinel = false) => ({ nodeType: 1, nodeName: 'BR', childNodes: [],
  hasAttribute: (name) => name === 'data-live-sentinel' && sentinel });

test('one traversal keeps block serialization and node offsets aligned', () => {
  const two = textNode('two');
  const root = element('DIV', textNode('one'), element('DIV', br()), element('DIV', two));
  const result = readEditor(root);
  assert.equal(result.text, 'one\n\ntwo');
  assert.equal(result.nodes.find((item) => item.node === two).start, 5);
});

test('line breaks, blank lines, trailing newline sentinels, and empty text round trip', () => {
  assert.equal(readEditor(element('DIV', textNode('a'), br(), br(), textNode('b'))).text, 'a\n\nb');
  assert.equal(readEditor(element('DIV', textNode('a'), br(), br(true))).text, 'a\n');
  assert.equal(readEditor(element('DIV')).text, '');
  const oldDocument = globalThis.document;
  globalThis.document = { createElement: (name) => ({ nodeType: 1, nodeName: name.toUpperCase(), childNodes: [],
    attrs: {}, hasAttribute(key) { return Boolean(this.attrs[key]); }, setAttribute(key, value) { this.attrs[key] = value; } }),
  createTextNode: (value) => textNode(value) };
  const editor = { childNodes: [], replaceChildren() { this.childNodes = []; }, append(node) { this.childNodes.push(node); } };
  try {
    for (const value of ['a\n', 'a\n\nb', '']) {
      writeText(editor, value);
      assert.equal(readEditor(element('DIV', ...editor.childNodes)).text, value);
    }
  } finally { globalThis.document = oldDocument; }
});

test('Python code-point offsets convert to UTF-16 for emoji and astral math text', () => {
  const text = 'a𝑥🙂b';
  assert.equal(codePointToUtf16(text, 0), 0);
  assert.equal(codePointToUtf16(text, 2), 3);
  assert.equal(codePointToUtf16(text, 3), 5);
  assert.equal(codePointToUtf16(text, 4), 6);
});

test('character limits count line breaks and astral characters as one character each', () => {
  assert.equal(characterCount('a𝑥\n'), 3);
  assert.equal(incomingCharacterCount('insertLineBreak', null), 1);
  assert.equal(incomingCharacterCount('insertParagraph', null), 1);
  assert.equal(incomingCharacterCount('insertText', '🙂'), 1);
  assert.equal(incomingCharacterCount('deleteContentBackward', null), 0);
});
