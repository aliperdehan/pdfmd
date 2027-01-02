// node tests/inline-browser.cjs PYTHON from the checkout, with Playwright and Pandoc.
const {chromium} = require('playwright'), fs = require('node:fs'), path = require('node:path');
const {spawn} = require('node:child_process'), readline = require('node:readline'), assert = require('node:assert/strict');

async function test() {
  const scratch = fs.mkdtempSync(path.join(require('node:os').tmpdir(), 'inline-'));
  const project = path.join(scratch, 'project'), file = 'report.md';
  fs.mkdirSync(project);
  const source = '# Method\n\nAcid and **acid** in *water*.\n\n1. First\n2. Second\n\n$$\nx=y\n$$\n\nEnd.';
  fs.writeFileSync(path.join(project, file), source);
  const server = spawn(process.argv[2] || 'python', ['-B', '-X', 'utf8', path.resolve('pdfmd.py'), '--serve', project], {
    windowsHide: true, stdio: ['ignore', 'pipe', 'inherit'],
    env: {...process.env, TMP: scratch, TEMP: scratch, APPDATA: scratch, LOCALAPPDATA: scratch,
      XDG_CACHE_HOME: scratch, XDG_CONFIG_HOME: scratch, XDG_DATA_HOME: scratch, XDG_STATE_HOME: scratch,
      PDFMD_SERVE_PARENT: String(process.pid)}
  });
  let browser;
  try {
    const url = new URL(await new Promise((resolve, reject) => {
      const lines = readline.createInterface({input: server.stdout});
      lines.on('line', s => { if (s.startsWith('{')) resolve(JSON.parse(s).url); });
      server.on('exit', () => reject(Error('server stopped')));
      setTimeout(() => reject(Error('server startup timed out')), 25000).unref();
    }));
    assert.ok(['127.0.0.1', 'localhost'].includes(url.hostname));
    url.searchParams.set('open', file);
    browser = await chromium.launch({executablePath: process.env.EDGE_EXE, headless: true});
    const page = await browser.newPage();
    const errors = [];
    page.on('pageerror', e => errors.push(e.message));
    await page.route('**/*', r => new URL(r.request().url()).origin === url.origin ? r.continue() : r.abort());
    page.setDefaultTimeout(5000);
    const command = id => page.evaluate(id => window.appCommand(id), id);
    const rendered = page.locator('#editor .inl');
    const lines = page.locator('#editor .cm-line');
    await page.goto(url.href);
    await page.locator('#live strong').waitFor();
    await command('view.editorOnly');
    assert.equal(await rendered.count(), 0);
    await page.evaluate(() => localStorage.setItem('app.inlineEditing', 'true'));
    await page.reload();
    await page.locator('#live strong').waitFor({state: 'attached'});
    assert.deepEqual(errors, []);
    assert.equal(await rendered.locator('strong').count(), 1, 'inactive paragraph renders in the editor');
    await rendered.locator('strong').click();
    assert.ok((await lines.allTextContents()).includes('Acid and **acid** in *water*.'));
    const open = lines.filter({hasText: 'water'});
    assert.equal(await open.evaluate(n => getComputedStyle(n).fontFamily.includes('Georgia')), true);
    assert.equal(await open.locator('.inl-dim').count(), 4);
    assert.notEqual(await open.evaluate(n => getComputedStyle(n).backgroundColor), 'rgba(0, 0, 0, 0)');
    await page.keyboard.type('Z');
    assert.match(await lines.filter({hasText: 'water'}).innerText(), /[*][*]a[c]?Z/);
    await page.keyboard.press('Control+z');
    await page.keyboard.press('ArrowDown');
    await page.keyboard.press('ArrowDown');
    assert.ok((await lines.allTextContents()).includes('1. First'));
    assert.deepEqual(await rendered.locator('li').allTextContents(), ['Second']);
    await page.keyboard.press('ArrowDown');
    assert.deepEqual(await rendered.locator('li').allTextContents(), ['First']);
    await rendered.locator('math').click();
    assert.equal(await page.locator('.inl-under math').count(), 1);
    assert.ok((await lines.allTextContents()).includes('x=y'));
    await page.keyboard.press('Control+a');
    assert.equal((await lines.allTextContents()).join('\n'), source);
    await command('view.split');
    assert.equal(await rendered.count(), 0);
    assert.deepEqual(errors, []);
    console.log('Inline editing passed');
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
}
test().catch(e => { console.error(e); process.exitCode = 1; });
