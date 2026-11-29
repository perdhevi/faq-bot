const assert = require('node:assert/strict');
const fs = require('node:fs');
const vm = require('node:vm');
const test = require('node:test');

const source = fs.readFileSync(require('node:path').join(__dirname, '../static/widget.js'), 'utf8');
class Element {
  constructor(tag) { this.tag = tag; this.children = []; this.value = ''; }
  set textContent(value) { this.value = value; this.children = []; }
  get textContent() { return this.value + this.children.map(c => c.textContent).join(''); }
  appendChild(child) { this.children.push(child); }
}
const context = vm.createContext({ URL, document: {
  createElement: tag => new Element(tag),
  createTextNode: text => ({ textContent: text }),
} });
vm.runInContext(source.slice(source.indexOf('  function renderAnswer('), source.indexOf('  function bubble(')), context);
function render(text) {
  const result = new Element('div');
  context.renderAnswer(result, text);
  return result;
}

test('FAQ example links are clickable and sentence punctuation stays outside', () => {
  const faq = JSON.parse(fs.readFileSync(require('node:path').join(__dirname, '../data/faq.json'), 'utf8'));
  const text = faq.faqs.find(e => e.question === 'What do you do?').answer;
  const result = render(text);
  assert.equal(result.textContent, "I'm Raditya, a software engineer and support architect who builds AI-powered tools and agents: MCP servers, RAG pipelines and automation bots.\n\nI also make games and explainer videos.\nTry my short game Landed, or watch an example explainer video.");
  const links = result.children.filter(c => c.tag === 'a');
  assert.deepEqual(links.map(l => l.textContent), ['Landed', 'explainer video']);
  assert.deepEqual(links.map(l => l.href), [
    'https://perdhevi1.itch.io/landed',
    'https://x.com/perdhevi/status/2115660025364680842',
  ]);
  for (const link of links) {
    assert.equal(link.target, '_blank');
    assert.equal(link.rel, 'noopener noreferrer');
  }
});

test('labeled links preserve newlines and reject unsafe destinations', () => {
  const result = render('First line\n\n[Example](https://example.com/path)\n[Unsafe](javascript:evil) [Relative](/local)');
  assert.equal(result.textContent, 'First line\n\nExample\n[Unsafe](javascript:evil) [Relative](/local)');
  assert.equal(result.children.filter(c => c.tag === 'a').length, 1);
  assert.match(source, /white-space:pre-wrap/);
});

test('HTML and unsafe schemes remain text; valid query strings survive', () => {
  const text = '<img src=x onerror=alert(1)> javascript:alert(1) https://example.com/?a=1&b=2.';
  const result = render(text);
  assert.equal(result.textContent, text);
  assert.deepEqual(result.children.filter(c => c.tag).map(c => c.tag), ['a']);
  assert.equal(result.children.find(c => c.tag === 'a').href, 'https://example.com/?a=1&b=2');
  assert.equal(render('https:// invalid URL').children.filter(c => c.tag).length, 0);
});
