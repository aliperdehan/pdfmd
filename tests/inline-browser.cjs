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
    await page.evaluate(() => {
      localStorage.setItem('app.inlineEditing', 'true');
      localStorage.setItem('app.set.autosaveDelayMs', JSON.stringify('0'));
    });
    await page.reload();
    await page.locator('#live strong').waitFor({state: 'attached'});
    assert.deepEqual(errors, []);
    assert.equal(await rendered.locator('strong').count(), 1, 'inactive paragraph renders in the editor');
    await command('edit.find');
    const query = page.locator('#findText');
    await query.fill('e');
    const hits = page.locator('#editor .cm-found');
    await hits.first().waitFor();
    await page.waitForFunction(() => document.querySelector('#findSays').textContent.includes(' of '));
    assert.equal(await hits.count(), source.match(/e/gi).length, 'every source hit remains visible in inline mode');
    assert.equal(await page.locator('#editor .cm-found-now').count(), 1);
    await query.press('Enter');
    assert.equal(await page.locator('#editor .cm-found-now').count(), 1);
    await query.press('Escape');
    await page.locator('#find').waitFor({state: 'hidden'});
    await page.keyboard.press('Control+Home');
    await rendered.locator('strong').waitFor();
    // A fresh render must not cover the changed line or its clickable gutter.
    fs.writeFileSync(path.join(project, file), source.replace('End.', 'Revised ending.'));
    await command('checkDisk');
    await page.locator('#live').getByText('Revised ending.', {exact: true}).waitFor({state: 'attached'});
    const changed = page.locator('#editor .cm-outside.taken');
    assert.deepEqual(await changed.allTextContents(), ['Revised ending.']);
    const bar = page.locator('#editor .cm-bar.taken');
    assert.ok(await bar.isVisible(), 'outside change can be inspected from the gutter');
    await bar.click();
    assert.equal(await page.locator('#editor .cm-card pre').innerText(), 'End.');
    await page.locator('#editor .cm-card').getByText('Keep', {exact: true}).click();
    assert.equal(await changed.count(), 0);
    await rendered.getByText('Revised ending.', {exact: true}).waitFor();
    fs.writeFileSync(path.join(project, file), source);
    await page.reload();
    await rendered.locator('strong').waitFor();
    await page.locator('#editor .cm-content').focus();
    await page.keyboard.press('Control+Home');
    assert.equal(await page.locator('#editor .cm-lineNumbers').isVisible(), false, 'inline mode hides source line numbers');
    const toggleFold = page.locator('#editor .cm-foldGutter [title="Fold line"]').first();
    assert.ok(await toggleFold.isVisible(), 'the fold control is available in inline mode');
    await toggleFold.click();
    const folded = page.locator('#editor .cm-foldPlaceholder');
    assert.equal(await folded.count(), 1, 'heading can fold over rendered paragraphs');
    assert.equal(await rendered.count(), 0, 'fold hides every widget inside it');
    await page.locator('#editor .cm-content').focus();
    await page.keyboard.press('ArrowDown');
    assert.equal(await folded.count(), 1, 'vertical navigation respects folded source');
    await command('edit.find');
    await query.fill('water');
    await page.locator('#editor .cm-found-now').waitFor();
    assert.equal(await folded.count(), 0, 'finding a word reveals it inside the fold');
    await query.press('Escape');
    await page.keyboard.press('Control+Home');
    await rendered.locator('strong').waitFor();
    await command('edit.replace');
    await query.fill('acid');
    await page.waitForFunction(() => document.querySelectorAll('#editor .cm-found').length === 2);
    await page.locator('#findBy').fill('salt');
    await page.locator('#findReplaceAll').click();
    await page.locator('#findClose').click();
    const content = page.locator('#editor .cm-content');
    await content.focus();
    await page.keyboard.press('Control+a');
    assert.equal((await lines.allTextContents()).join('\n'), source.replace(/acid/gi, 'salt'));
    await page.keyboard.press('Control+z');
    await page.keyboard.press('Control+a');
    assert.equal((await lines.allTextContents()).join('\n'), source, 'one undo restores the Markdown');
    await page.keyboard.press('Control+End');
    await page.keyboard.type(' Local.');
    fs.writeFileSync(path.join(project, file), source.replace('End.', 'Disk version.'));
    await command('checkDisk');
    const conflict = page.locator('#editor .cm-card.both');
    await conflict.waitFor();
    assert.equal(await conflict.locator('pre').innerText(), 'Disk version.');
    assert.ok((await lines.allTextContents()).includes('End. Local.'));
    await conflict.getByText('Keep Mine', {exact: true}).click();
    await page.keyboard.press('Control+a');
    assert.equal((await lines.allTextContents()).join('\n'), source + ' Local.');
    assert.equal(await conflict.count(), 0);
    fs.writeFileSync(path.join(project, file), source);
    await page.reload();
    await rendered.locator('strong').waitFor();
    assert.deepEqual(errors, []);
    // A drag must not replace the block under the pointer until release.
    const point = async (locator, end = false) => {
      const r = await locator.boundingBox();
      return {x: r.x + (end ? r.width - 1 : 1), y: r.y + r.height / 2};
    };
    async function drag(start, end) {
      await page.mouse.move(start.x, start.y);
      await page.mouse.down();
      await page.mouse.move(end.x, end.y, {steps: 10});
      assert.equal(await rendered.locator('strong').count(), 1, 'source stays closed during drag');
      assert.equal(await page.locator('#editor .inl-drag').count(), 1);
      await page.mouse.up();
      assert.equal(await page.locator('#editor .inl-drag').count(), 0);
      assert.equal(await page.evaluate(() => String(getSelection())), 'acid** in *water');
      await page.keyboard.press('Control+Home');
    }
    const start = await point(rendered.locator('strong')), end = await point(rendered.locator('em'), true);
    await drag(start, end);
    await drag(end, start);
    const second = await point(rendered.locator('li').last());
    await page.mouse.move(start.x, start.y);
    await page.mouse.down();
    await page.mouse.move(second.x, second.y, {steps: 10});
    assert.equal(await page.locator('#editor .inl-drag').count(), 3);
    await page.mouse.up();
    assert.equal(await rendered.locator('li').count(), 0);
    assert.ok((await lines.allTextContents()).includes('2. Second'));
    await page.keyboard.press('Control+Home');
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
    await page.evaluate(() => localStorage.setItem('app.inlineMarks', JSON.stringify('cursor')));
    await page.reload();
    await page.locator('#live strong').waitFor();
    await command('view.editorOnly');
    await rendered.locator('strong').click();
    assert.equal(await open.locator('.inl-dim').count(), 2);
    assert.equal(await open.innerText(), 'Acid and **acid** in water.');
    await page.keyboard.press('Control+Home');
    for (const dir of [1, -1]) {
      const count = source.split('\n').length;
      for (let i = 1; i < count; i++) {
        await page.keyboard.press(dir > 0 ? 'ArrowDown' : 'ArrowUp');
        assert.equal(parseInt(await page.locator('#stPos').innerText()), dir > 0 ? i + 1 : count - i);
      }
    }
    await command('view.split');
    fs.writeFileSync(path.join(project, 'data.md'), '---\ntitle: Rates\n...\n\nBody.[^n]\n\n| A | B |\n|---|---|\n| 1 | 2 |\n\nAfter.\n\n[^n]: A note.');
    url.searchParams.set('open', 'data.md');
    await page.goto(url.href);
    await page.locator('#live table').waitFor();
    await command('view.editorOnly');
    await rendered.locator('td').first().click();
    assert.equal(await page.locator('.src-table').count(), 3);
    assert.equal(await rendered.locator('header').count(), 1);
    await rendered.locator('header').click();
    assert.equal(await page.locator('.src-front').count(), 3);
    assert.equal(await rendered.locator('.footnotes').count(), 1, 'generated footnotes follow the text');
    assert.ok((await lines.allTextContents()).includes('[^n]: A note.'));
    assert.deepEqual(errors, []);
    // Leave room on both sides for the scroller to compensate for the equation.
    const paragraphs = Array.from({length: 24}, (_, i) => 'Paragraph ' + i + '.').join('\n\n');
    fs.writeFileSync(path.join(project, 'long.md'), paragraphs + '\n\n$$\nx=y\n$$\n\nFollowing.\n\n' + paragraphs);
    url.searchParams.set('open', 'long.md');
    await page.goto(url.href);
    await page.locator('#live math').waitFor({state: 'attached'});
    await command('view.editorOnly');
    await rendered.first().waitFor();
    await page.locator('#editor .cm-scroller').evaluate(n => { n.scrollTop = (n.scrollHeight - n.clientHeight) / 2; });
    const equation = rendered.locator('math');
    await equation.evaluate(n => n.scrollIntoView({block: 'center'}));
    const pause = () => page.evaluate(() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(() => requestAnimationFrame(r)))));
    await pause();
    const centre = async loc => {
      const box = await loc.boundingBox();
      return box.y + box.height / 2;
    };
    const before = await centre(equation);
    await equation.click();
    await pause();
    const caret = page.locator('#editor .cm-cursor').first();
    assert.ok(Math.abs(await centre(caret) - before) < 3, 'clicked equation stays at the pointer');
    await page.keyboard.press('ArrowDown');
    await pause();
    const following = rendered.filter({hasText: 'Following.'});
    const below = await centre(following);
    await page.keyboard.press('ArrowDown');
    await pause();
    assert.ok(Math.abs(await centre(following) - below) < 3, 'closing the equation keeps the next line steady');
    assert.deepEqual(errors, []);
    console.log('Inline editing passed');
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
}
test().catch(e => { console.error(e); process.exitCode = 1; });
