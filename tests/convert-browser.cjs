// From the checkout, node tests/convert-browser.cjs PYTHON [SCREENSHOT_FOLDER]. Needs Playwright, Pandoc and a PDF engine.
const {chromium}=require('playwright'), fs=require('node:fs'),path=require('node:path'),cp=require('node:child_process'),rl=require('node:readline'),assert=require('node:assert/strict');
async function test(){
const py=process.argv[2]||'python',out=process.argv[3];
const scratch=fs.mkdtempSync(path.join(require('node:os').tmpdir(),'convert-'));
const project=path.join(scratch,'project');fs.mkdirSync(project);
const file='report.md';
fs.writeFileSync(path.join(project,file),'# Hydrolysis\n\nRates of reaction.');
fs.writeFileSync(path.join(project,'report.txt'),'keep');
fs.writeFileSync(path.join(project,'report-2.txt'),'keep too');
if(process.argv.includes('--space-picture'))fs.writeFileSync(path.join(project,file),
  '# The harbour\n\n![A harbour](<D:\\Photos\\old harbour.png> "The bay")\n');
else if(process.argv.includes('--copy-picture'))fs.writeFileSync(path.join(project,file),
  '# The harbour\n\nAralsk was a fishing port, until the water drew back.\n\n![The harbour in 1960](D:\\Photos\\harbour.png)\n\nThe boats stood on the sand.\n' +
  (process.argv.includes('--repeat-picture') ? '![Again](<D:\\Photos\\harbour.png> "Summer")\n\n`![Example](D:\\Photos\\harbour.png)`\n\n[Ordinary link](D:\\Photos\\harbour.png)\n\n![From reference][photo]\n\n[See also][photo]\n\n[photo]: D:\\Photos\\harbour.png\n' : ''));
const word=process.argv.includes('--word');
const wordPage=process.argv.includes('--word-page');
if(word){
  const dir=path.join(project,'Letters');fs.mkdirSync(dir);
  fs.writeFileSync(path.join(dir,'image.png'),Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=','base64'));
  cp.execFileSync('pandoc',['-o','Invitation.docx'],{cwd:dir,input:'# Invitation\n\n![garden](image.png)'});
  fs.writeFileSync(path.join(dir,'Invitation.md'),'Keep me');
}
const viewer=process.argv.includes('--viewer');
if(viewer){
  fs.writeFileSync(path.join(project,'slides.pptx'),'presentation');
  fs.writeFileSync(path.join(project,'letter.rtf'),'{\\rtf1 Letter}');
}
if(viewer)fs.writeFileSync(path.join(project,'chart.svg'),'<svg xmlns="http://www.w3.org/2000/svg" width="80" height="60"><circle r="20"/></svg>');
const many=process.argv.includes('--many');
if(process.argv.includes('--programs'))cp.execFileSync('pandoc',[path.join(project,file),'-o',path.join(project,'letter.docx')]);
if(many)for(const folder of ['Coast','Rivers','Valleys']){
  fs.mkdirSync(path.join(project,folder));
  fs.writeFileSync(path.join(project,folder,'notes.md'),'# '+folder+'\n\nField notes.');
}
const server=cp.spawn(py,['-B','-X','utf8',path.resolve('pdfmd.py'),'--serve',project],{windowsHide:true,stdio:['ignore','pipe','ignore'],env:{...process.env,TMP:scratch,TEMP:scratch,APPDATA:scratch,LOCALAPPDATA:scratch,XDG_CACHE_HOME:scratch,XDG_CONFIG_HOME:scratch,XDG_DATA_HOME:scratch,XDG_STATE_HOME:scratch,PDFMD_SERVE_PARENT:String(process.pid)}});
let browser;
try{
const u=new URL(await Promise.race([new Promise((resolve,reject)=>{
const lines=rl.createInterface({input:server.stdout});lines.on('line',s=>{if(s.startsWith('{'))resolve(JSON.parse(s).url)});server.on('exit',()=>reject(new Error('server stopped')));
}),new Promise((_,reject)=>setTimeout(()=>reject(new Error('server startup timed out')),25000).unref())]));
if(u.hostname!=='127.0.0.1'&&u.hostname!=='localhost')throw Error('unexpected host');
browser=await chromium.launch({executablePath:process.env.EDGE_EXE,headless:true,args:['--no-first-run','--disable-background-networking']});
const page=await browser.newPage({locale:'en-US',viewport:{width:1480,height:840},colorScheme:'light'});
page.setDefaultTimeout(12000);
await page.route('**/*',r=>new URL(r.request().url()).origin===u.origin?r.continue():r.abort());
const errors=[];
const previewCalls=[];
if(wordPage){
  await page.route('**/api/formats',async r=>{
    const response=await r.fetch(), json=await response.json();
    json.formats.find(f=>f.id==='pdf').office=[{name:'soffice',found:true}];
    await r.fulfill({response,json});
  });
  await page.route('**/api/word-page*',async r=>{
    const method=r.request().method();
    previewCalls.push(method);
    if(method==='PUT'&&previewCalls.length>2){
      await page.waitForEvent('request',{predicate:req=>req.method()==='DELETE',timeout:5000});
      return r.fulfill({status:409,json:{error:'Stopped'}});
    }
    await r.fulfill({json:method==='POST'?{id:'page'}:{pdf:fs.readFileSync('gui/web/fixtures/report.pdf','base64')}});
  });
}
if(process.argv.includes('--shell-keys'))await page.addInitScript(()=>{
  window.folders=0;
  window.webkit={messageHandlers:{colophon:{postMessage(m){if(m.command==='openFolder')window.folders++;}}}};
  window.__colophonHost={openFolder:true,editableFolder:true,openFolderLabel:'Alt+F7'};
});
page.on('pageerror',e=>errors.push(e.stack));
if(viewer){
  await page.setContent('<h1>Hydrolysis</h1>');
  await page.pdf({path:path.join(project,'report.pdf')});
}
if(process.argv.includes('--studio-colours')){
  fs.copyFileSync('gui/web/fixtures/report.pdf',path.join(project,'sample.pdf'));
  await page.goto(u.href);
  await page.locator('#tabs .tab.on').waitFor();
  await page.locator('#rail [data-panel=settings]').click();
  await page.locator('#side .stabs').getByText('Colours',{exact:true}).click();
  const row=page.locator('#side .field[data-key="color.heading"]');
  await row.waitFor();
  const well=row.locator('.colourWell').first();
  assert.ok(await well.isVisible(),'Settings uses Colophon colour wells');
  await well.click();
  const pop=page.locator('.cpop'),code=pop.locator('.ccode input');
  await code.fill('102030');await code.press('Enter');
  await page.keyboard.press('Escape');
  await row.locator('.link').waitFor();
  assert.equal(await well.evaluate(w=>w.value),'#102030');
  await row.locator('.link').click();
  assert.notEqual(await well.evaluate(w=>w.value),'#102030');
  await page.evaluate(()=>window.appOpen('sample.pdf'));
  await page.locator('.pdfPage canvas').first().waitFor();
  await page.locator('.pdfBar button[title="Pen"]').click();
  const extra=page.locator('.swatches .colourWell');
  await extra.click();
  await code.fill('123456');await code.press('Enter');
  await page.keyboard.press('Escape');
  assert.equal(await extra.evaluate(w=>w.value),'#123456');
  assert.equal(await page.evaluate(()=>api.store.get('pdf.colour.pen')),'#123456');
  assert.deepEqual(errors,[]);
  return;
}
if(process.argv.includes('--beside')){
  await page.goto(u.href);
  await page.locator('#tabs .tab.on').waitFor();
  const toggle=page.locator('#viewSeg [data-view=convert]');
  assert.ok(await toggle.isVisible(),'Convert belongs beside Live and PDF');
  await toggle.click();
  const pane=page.locator('#convertView');
  const plain=pane.locator('.cvStrip .cvFormat').filter({hasText:'Plain text'}).first();
  assert.match(await pane.innerText(),/How else should it look/);
  await plain.click();
  await pane.locator('.cvPages').getByText('report-3.txt',{exact:true}).waitFor();
  assert.equal(await page.locator('#tabs .tab.on').innerText().then(t=>t.includes(file)),true);
  if(process.platform==='win32')assert.ok(await pane.getByRole('button',{name:'Undo',exact:true}).isVisible());
  const saved=path.join(project,'report-3.txt');
  const edit=async words=>page.evaluate(words=>{
    const e=window.__app.editor;e.setSelection(0);e.replaceSelection(words+'\n\n');
  },words);
  const again=pane.getByRole('button',{name:'Make It Again'});
  await edit('Second');
  assert.ok(await pane.locator('.cvStale').isVisible());
  await again.click();
  await page.waitForFunction(()=>!document.querySelector('#convertView .cvBar').inert);
  await again.waitFor({state:'hidden'});
  assert.match(fs.readFileSync(saved,'utf8'),/Second/);
  fs.writeFileSync(saved,'my edit');
  await edit('Third');
  await again.click();
  await pane.locator('.cvPages').getByText('report-4.txt',{exact:true}).waitFor();
  assert.equal(fs.readFileSync(saved,'utf8'),'my edit');
  assert.match(fs.readFileSync(path.join(project,'report-4.txt'),'utf8'),/Third/);
  await page.setViewportSize({width:650,height:850});
  assert.ok(await plain.isVisible());
  await page.setViewportSize({width:1440,height:900});
  await pane.locator('.cvStrip .cvFormat').filter({hasText:'PDF'}).first().click();
  await page.locator('#viewSeg [data-view=pdf].on').waitFor({timeout:60000});
  assert.deepEqual(fs.readdirSync(project).filter(x=>x.endsWith('.pdf')),['report.pdf']);
  assert.deepEqual(errors,[]);
  return;
}
if(process.argv.includes('--drops')){
  u.searchParams.set('open',file);
  await page.goto(u.href);
  await page.locator('#tabs .tab.on').waitFor();
  assert.equal(await page.locator('body').getAttribute('data-side'),'on','a project that begins with this file');
  u.searchParams.set('single','1');
  await page.goto(u.href);
  await page.locator('#tabs .tab.on').waitFor();
  assert.equal(await page.locator('body').getAttribute('data-side'),'off');
  assert.match(await page.locator('#sideBtn').getAttribute('title'),/folder/i);
  assert.equal(await page.title(),'report.md – Colophon');
  assert.equal(await page.evaluate(()=>window.appHas('file.pack')||window.appHas('file.share')),false);
  await page.evaluate(()=>window.appCommand('file.convert'));
  await page.locator('.convertTab').waitFor();
  assert.doesNotMatch(await page.locator('.convertTab').innerText(),/project/i);
  await page.locator('#tabs .tab.on .x').click();
  await page.click('#sideBtn');
  await page.locator('#side').getByText('report.txt',{exact:true}).first().waitFor();
  assert.equal(await page.locator('#side .pin').count(),0);
  await page.evaluate(()=>window.appOpen('report.txt'));
  assert.equal(await page.evaluate(()=>window.appHas('file.build')),false);
  await page.reload();
  await page.locator('#tabs .tab.on').waitFor();
  assert.deepEqual(await page.evaluate(()=>window.__app.tabs),[file]);
  u.searchParams.set('open','missing.md');
  await page.goto(u.href);
  await page.waitForFunction(()=>window.__app?.tabsKept!==undefined);
  assert.equal(await page.locator('#tabs .tab').count(),0);
  u.searchParams.delete('open');u.searchParams.delete('single');
  await page.goto(u.href);
  await page.locator('#tabs .tab.on').waitFor();
  assert.equal(await page.locator('body').getAttribute('data-side'),'on');
  assert.deepEqual(errors,[]);
  const drag=async (type,files,selector='#editor')=>page.locator(selector).evaluate((node,{type,files})=>{
    const data=new DataTransfer();
    for(const [name,mime] of files)data.items.add(new File(['# From outside'],name,{type:mime}));
    const e=new DragEvent(type,{bubbles:true,cancelable:true,dataTransfer:data});
    node.dispatchEvent(e);
    return e.defaultPrevented;
  },{type,files});
  const pdf=[['letter.pdf','application/pdf']], md=[['new.md','text/markdown']];
  assert.ok(await drag('dragover',pdf));
  assert.match(await page.locator('.fileDropHint').innerText(),/PDF/);
  assert.ok(await page.evaluate(()=>document.querySelector('.fileDropHint').getBoundingClientRect().top>=
    document.querySelector('#topbar').getBoundingClientRect().bottom));
  await drag('dragleave',pdf);
  assert.ok(await page.locator('.fileDropHint').isHidden());
  await drag('dragover',[['secret.foo','']]);
  assert.equal(await page.locator('.fileDropHint').innerText(),'Drop to open');
  await drag('drop',[...md,['two.md','']], '#topbar');
  await page.locator('.convertTab').getByText('two.md',{exact:true}).first().waitFor();
  assert.ok(await page.locator('.fileDropHint').isHidden());
  await page.evaluate(()=>window.appOpen('report.md'));
  const text=()=>page.evaluate(()=>window.__app.editor.getText());
  const original=await text();
  await drag('drop',[[file,'text/markdown']]);
  await page.getByRole('button',{name:'Cancel',exact:true}).filter({visible:true}).click();
  assert.equal(await text(),original);
  assert.ok(!fs.existsSync(path.join(project,'report-2.md')));
  await drag('drop',[[file,'text/markdown']]);
  await page.getByRole('button',{name:'Open a Copy',exact:true}).click();
  await page.waitForFunction(()=>window.__app.cur==='report-2.md');
  assert.equal(await text(),'# From outside');
  assert.equal(fs.readFileSync(path.join(project,file),'utf8'),original);
  await page.evaluate(()=>window.appOpen('report.md'));
  // Exercise the actual Windows hand-off with a recording WebView2 boundary.
  const script=fs.readFileSync('gui/win/Sources/Window/MainWindow.Page.cs','utf8')
    .split('NativeScriptTemplate = """')[1].split('"""')[0].replace(/@@[A-Z]+@@/g,'null');
  await page.evaluate(()=>{window.chrome.webview={postMessage(){},postMessageWithAdditionalObjects(message,files){
    window.sent=message.type==='dropped'?files.map(f=>f.name):[];
  }}});
  await page.evaluate(script);
  for(const files of [md,pdf,[['letter.docx','']], [...md,...pdf]]){
    assert.ok(await drag('drop',files));
    assert.deepEqual(await page.evaluate(()=>window.sent),files.map(f=>f[0]));
    assert.equal(await text(),original);
  }
  assert.deepEqual(errors,[]);
  await page.evaluate(async()=>{
    for(const item of (await window.api.outside()).files)await window.api.dropOutside(item.id);
  });
  u.searchParams.set('convert','1');
  await page.goto(u.href);
  await page.locator('#tabs .tab.on').waitFor();
  assert.deepEqual(await page.evaluate(()=>window.__app.tabs),['/Convert']);
  assert.equal(await page.locator('body').getAttribute('data-side'),'off');
  assert.equal(await page.evaluate(()=>window.appDirty()),false);
  assert.doesNotMatch(await page.locator('.convertTab').innerText(),/project/i);
  assert.deepEqual(errors,[]);
  await page.getByText('Drop files here',{exact:true}).waitFor();
  await drag('drop',md,'.convertTab');
  await page.locator('.convertTab').getByText('new.md',{exact:true}).first().waitFor();
  assert.ok(await page.locator('.cvEmpty').isHidden());
  assert.deepEqual(errors,[]);
  console.log('Single file and drops passed');
  return;
}
await page.goto(u.href);
await page.locator('#tabs .tab.on').waitFor();
if(process.argv.includes('--copy-picture')){
  await require('./copy-picture-browser.cjs')(page,project,out);
  assert.deepEqual(errors,[]);
  console.log('Outside picture passed');
  return;
}
if(process.argv.includes('--paste')){
  await require('./paste-picture-browser.cjs')(page,project);
  assert.deepEqual(errors,[]);
  console.log('Picture paste passed');
  return;
}
if(process.argv.includes('--shell-keys')){
  await page.evaluate(()=>window.appCommand('app.settings'));
  await page.locator('#settingFind').fill('Open Folder');
  const key=page.locator('.shortcut .key[data-id="file.openFolder"]');
  await key.click();
  await page.keyboard.press('Control+Shift+F8');
  assert.equal(await key.innerText(),'Ctrl+Shift+F8');
  await page.keyboard.press('Alt+F7');
  await page.keyboard.press('Control+Shift+F8');
  assert.equal(await page.evaluate(()=>window.folders),1);
  await key.locator('..').getByText('Default').click();
  assert.equal(await key.innerText(),'Alt+F7');
  await page.keyboard.press('Alt+F7');
  assert.equal(await page.evaluate(()=>window.folders),2);
  assert.deepEqual(errors,[]);
  return;
}
if(process.argv.includes('--trays')){
  await page.evaluate(()=>window.appCommand('file.convert'));
  const tab=page.locator('.convertTab');
  await tab.waitFor();
  const pdf=tab.locator('.cvViews').getByText('PDF',{exact:true});
  assert.ok(await pdf.isVisible(),'PDF belongs with Files, All Formats and Map');
  if(process.argv.includes('--jump-table')){
    await page.evaluate(()=>window.appPdfTable());
    await tab.locator('.ptTable').waitFor();
    assert.equal(await tab.locator('.ptTray').count(),0);
    return;
  }
  await pdf.click();
  const table=tab.locator('.ptTable');
  const tool=name=>table.getByRole('button',{name,exact:true});
  assert.ok(await tool('Turn').isDisabled());
  assert.ok(await tool('Split…').isVisible(),'Split belongs with Merge All');
  assert.ok(await tool('More').isVisible(),'More offers the additional page tools');
  const inputs=[];
  for(const [name,count] of [['cover',1],['lake',3],['map',2]]){
    const doc=await browser.newPage();
    await doc.setContent(Array.from({length:count},(_,i)=>'<div style="break-before:page"><h1>'+name+'</h1><p>Page '+(i+1)+'</p></div>').join(''));
    inputs.push({name:name+'.pdf',mimeType:'application/pdf',buffer:await doc.pdf({format:'A4'})});
    await doc.close();
  }
  if(process.argv.includes('--qpdf')||process.argv.includes('--without-qpdf')){
    await tool('More').click();
    const menu=table.locator('.ptMore');
    const actions=['Compress','Repair','Fast Web View','Add Password','Remove Password','Flatten Notes'];
    const active=process.argv.includes('--qpdf');
    await menu.getByText(active?'Original PDF':'These tools need qpdf.',{exact:true}).waitFor();
    for(const name of actions)assert.equal(await menu.getByRole('button',{name,exact:true}).isEnabled(),active);
    if(active){
      await menu.getByRole('button',{name:'Fast Web View',exact:true}).click();
      const dialog=table.locator('.ptWhole');
      await dialog.locator('input[type=file]').setInputFiles(inputs[1]);
      await dialog.getByRole('button',{name:'Save a copy'}).click();
      const link=table.getByRole('link',{name:'lake-2.pdf'});
      const download=page.waitForEvent('download');
      await link.click();
      assert.ok(fs.readFileSync(await (await download).path()).subarray(0,1024).includes('/Linearized'));
      await tool('More').click();
      await menu.getByRole('button',{name:'Add Password',exact:true}).click();
      assert.equal(await dialog.locator('input[type=password]').count(),2);
      await dialog.getByLabel('Reading password').fill('discard-this');
      await dialog.getByRole('button',{name:'Cancel'}).click();
      await dialog.waitFor({state:'detached'});
      assert.ok(!await page.evaluate(()=>JSON.stringify(localStorage).includes('discard-this')));
    }else await page.keyboard.press('Escape');
    assert.deepEqual(errors,[]);
    return;
  }
  const initial=fs.readdirSync(project);
  await table.locator('input[type=file]').setInputFiles(inputs);
  const pages=table.locator('.ptPage');
  await pages.nth(5).waitFor();
  await table.locator('canvas').nth(5).waitFor();
  assert.equal(await table.locator('.ptTray').count(),3);
  await pages.nth(1).click();
  await pages.nth(4).click({modifiers:['Control']});
  await tool('More').click();
  const more=table.locator('.ptMore');
  await more.getByRole('button',{name:'Fronts and Backs',exact:true}).click();
  assert.match(await pages.nth(2).getAttribute('aria-label'),/map.pdf, 2/);
  await tool('The backs are in order').click();
  assert.match(await pages.nth(2).getAttribute('aria-label'),/map.pdf, 1/);
  await tool('Undo').click();
  assert.equal(await table.locator('.ptTray').count(),3);
  await pages.nth(1).click();
  await tool('More').click();
  await more.getByRole('button',{name:'Blank Page',exact:true}).click();
  assert.equal(await pages.count(),7);
  assert.equal(await pages.nth(2).locator('canvas').count(),0);
  assert.match(await pages.nth(2).getAttribute('aria-label'),/Blank Page/);
  await tool('Undo').click();
  await pages.nth(1).click();
  await tool('More').click();
  await more.getByRole('button',{name:'Page Numbers…',exact:true}).click();
  await table.getByLabel('Font size (pt)').fill('40');
  await tool('Apply').click();
  const numbered=pages.nth(1).locator('[data-number] canvas');
  await numbered.waitFor();
  assert.ok(await numbered.evaluate(c=>{
    const {width:w,height:h}=c;
    return c.getContext('2d').getImageData(w/2-12,h-32,24,32).data.some(v=>v<128);
  }), 'A dark page number must be visible on the white bottom margin');
  await tool('Undo').click();
  assert.equal(await table.locator('[data-number]').count(),0);
  await pages.nth(1).click();
  await tool('More').click();
  await more.getByRole('button',{name:'Page Labels…',exact:true}).click();
  assert.ok(await tool('Cancel').isVisible());
  await table.getByLabel('Opening pages in Roman numerals').fill('1');
  await table.getByLabel('Prefix').fill('A-');
  await tool('Apply').click();
  assert.equal(await pages.nth(1).innerText(),'i');
  assert.equal(await pages.nth(2).innerText(),'A-1');
  await tool('More').click();
  await more.getByRole('button',{name:'Hidden Details…',exact:true}).click();
  await tool('Remove document details').click();
  await tool('Undo').click();
  await tool('Undo').click();
  assert.equal(await pages.nth(1).innerText(),'1');
  await pages.nth(1).click();
  await tool('More').click();
  await more.getByRole('button',{name:'Attachments…',exact:true}).click();
  const attachments=table.locator('.ptAttachments');
  await attachments.locator('input[type=file]').setInputFiles({name:'notes.txt',mimeType:'text/plain',buffer:Buffer.from('hello')});
  await attachments.getByText('notes.txt',{exact:true}).waitFor();
  await tool('Apply').click();
  assert.ok(await table.locator('.ptNames').filter({hasText:'notes.txt'}).isVisible());
  await tool('Undo').click();
  await pages.nth(1).click();
  await tool('More').click();
  await more.getByRole('button',{name:'Same Size…',exact:true}).click();
  await table.getByLabel('Paper size').selectOption('Letter');
  await tool('Apply').click();
  await table.locator('[data-paper=Letter] canvas').waitFor();
  await tool('Undo').click();
  await pages.nth(1).click();
  await tool('More').click();
  await more.getByRole('button',{name:'Crop Margins…',exact:true}).click();
  await tool('Apply').click();
  await table.locator('[data-cropped] canvas').waitFor();
  await tool('Undo').click();
  await pages.nth(1).click();
  await tool('More').click();
  await more.getByRole('button',{name:'Watermark…',exact:true}).click();
  await table.getByLabel('Watermark text').fill('DRAFT');
  await tool('Apply').click();
  await table.locator('[data-mark] canvas').first().waitFor();
  assert.equal(await table.locator('[data-mark]').count(),3);
  await tool('Undo').click();
  await pages.nth(1).click();
  await tool('More').click();
  await more.getByRole('button',{name:'Letterhead…',exact:true}).click();
  await table.locator('.ptDetails input[type=file]').setInputFiles(inputs[0]);
  await tool('Apply').click();
  await table.locator('[data-letter] canvas').first().waitFor();
  assert.equal(await table.locator('[data-letter]').count(),3);
  await tool('Undo').click();
  await pages.nth(1).click();
  await tool('More').click();
  await more.locator('input').fill('cop');
  await more.locator('input').press('Enter');
  assert.equal(await pages.count(),7);
  await tool('Undo').click();
  await pages.nth(1).click();
  await pages.nth(2).click({modifiers:['Shift']});
  assert.equal(await table.locator('.ptPage[aria-pressed=true]').count(),2);
  await pages.nth(2).press('Alt+ArrowDown');
  assert.equal(await table.locator('.ptTray').last().locator('.ptPage').count(),4);
  await tool('Undo').click();
  await pages.nth(1).click();
  await tool('Turn').click();
  assert.ok(await tool('Save 1 PDF').isVisible());
  await tool('Undo').click();
  await table.locator('.ptCut').first().focus();
  await page.keyboard.press('Enter');
  assert.equal(await table.locator('.ptTray').count(),4);
  await tool('Undo').click();
  await table.locator('.ptJoin').first().click();
  assert.equal(await table.locator('.ptTray').count(),2);
  assert.deepEqual(fs.readdirSync(project),initial);
  await pages.first().click();
  await tool('More').click();
  await more.getByRole('button',{name:'Watermark…',exact:true}).click();
  await table.getByLabel('Watermark text').fill('Sample');
  await tool('Apply').click();
  await pages.first().click();
  await tool('More').click();
  await more.getByRole('button',{name:'Letterhead…',exact:true}).click();
  await table.locator('.ptDetails input[type=file]').setInputFiles(inputs[0]);
  await tool('Apply').click();
  await table.locator('[data-letter][data-mark] canvas').first().waitFor();
  await pages.first().click();
  await tool('More').click();
  await more.getByRole('button',{name:'Page Numbers…',exact:true}).click();
  await table.getByLabel('Prefix').fill('Бет ');
  await table.getByLabel('Start at').fill('0');
  assert.ok(await tool('Apply').isDisabled());
  await table.getByLabel('Start at').fill('7');
  await table.getByLabel('Skip first page').check();
  await table.getByLabel('Format',{exact:true}).selectOption('total');
  await table.getByLabel('Position',{exact:true}).selectOption('top-right');
  await tool('Apply').click();
  assert.equal(await table.locator('[data-number]').count(),3);
  await tool('Save 1 PDF').click();
  const link=table.getByRole('link',{name:'lake-2.pdf'});
  await link.waitFor();
  const download=page.waitForEvent('download');
  await link.click();
  const result=await download;
  assert.equal(result.suggestedFilename(),'lake-2.pdf');
  cp.execFileSync(py,['-c',`from pypdf import PdfReader
import sys
pages = PdfReader(sys.argv[1]).pages
assert len(pages) == 4
assert "Бет " not in pages[0].extract_text()
for n in range(1, 4):
    assert f"Бет {6+n} / 9" in pages[n].extract_text()
for p in pages:
    content = p.get_contents().get_data()
    assert content.index(b'/Letter Do') < content.index(b'BT') < content.index(b'/Mark Do')
    assert p.extract_text().strip()
`, await result.path()]);
  assert.equal(await result.failure(),null);
  assert.deepEqual(fs.readdirSync(project),initial);
  await page.setViewportSize({width:720,height:810});
  assert.ok(await table.evaluate(t=>t.scrollWidth<=t.clientWidth+1));
  assert.ok(await tool('Project files…').isVisible(),'Adding another PDF must work in a narrow window');
  assert.ok(await table.locator('.ptNote').isVisible(),'Save instructions must stay visible');
  await tab.locator('.cvViews').getByText('Files',{exact:true}).click();
  assert.ok(await table.isHidden());
  await page.setViewportSize({width:1440,height:900});
  fs.writeFileSync(path.join(project,'existing.pdf'),inputs[1].buffer);
  await page.reload();
  await page.locator('#tabs .tab.on').waitFor();
  await page.evaluate(()=>window.appCommand('file.convert'));
  await pdf.click();
  await tool('Project files…').click();
  await table.getByText('existing.pdf',{exact:true}).click();
  await tool('Add PDFs').click();
  await pages.first().click();
  await tool('Turn').click();
  await tool('Save 1 PDF').click();
  await tool('existing-2.pdf').waitFor();
  assert.deepEqual(fs.readFileSync(path.join(project,'existing.pdf')),inputs[1].buffer);
  assert.ok(fs.existsSync(path.join(project,'existing-2.pdf')));
  await tool('Split…').click();
  assert.equal(await tool('At each chapter').count(),0);
  await tool('Every page').click();
  assert.equal(await table.locator('.ptTray').count(),3);
  await tool('Tools').click();
  await tool('Undo').click();
  assert.equal(await table.locator('.ptTray').count(),1);
  const book=path.join(scratch,'atlas.pdf');
  cp.execFileSync(py,['-c',`from pypdf import PdfWriter, PdfReader
import sys
w=PdfWriter()
for i in range(36): w.add_page(PdfReader(sys.argv[1]).pages[0])
for i,title in enumerate(['Sea','Lake','Rivers','Shores','Ships','Dam'],1): w.add_outline_item(title,i)
w.add_attachment('../note.txt', b'original')
w.write(sys.argv[2])`,path.resolve('gui/web/fixtures/report.pdf'),book]);
  await table.locator('input[type=file]').setInputFiles(book);
  const fold=table.locator('.ptFold');
  await fold.waitFor();
  assert.equal(await table.locator('.ptTray').last().locator('.ptPage').count(),4);
  await fold.locator('canvas').waitFor();
  await tool('More').click();
  await more.getByRole('button',{name:'Attachments…',exact:true}).click();
  const extracted=page.waitForEvent('download');
  await attachments.locator('a[download]').first().click();
  const note=await extracted;
  assert.equal(note.suggestedFilename(),'note.txt');
  assert.equal(fs.readFileSync(await note.path(),'utf8'),'original');
  await tool('Cancel').click();
  await fold.press('Enter');
  assert.equal(await table.locator('.ptTray').last().locator('.ptPage').count(),36);
  await pages.nth(3).click();
  await tool('Split…').click();
  await table.getByLabel('Pages per PDF').fill('10');
  assert.equal(await table.locator('.ptTray').count(),5);
  await table.getByLabel('Ranges').fill('1-2, 4-36');
  assert.equal(await table.getByLabel('Ranges').getAttribute('aria-invalid'),'true');
  assert.ok(await table.locator('.cvSave').isDisabled());
  await table.getByLabel('Ranges').fill('1-2, 3-36');
  assert.equal(await table.locator('.ptTray').count(),3);
  await tool('At each chapter').click();
  assert.equal(await table.locator('.ptTray').count(),8);
  assert.ok(await table.getByText('3-lake.pdf',{exact:true}).isVisible());
  await tool('Undo').click();
  assert.equal(await table.locator('.ptTray').count(),2);
  await table.locator('.ptTray').last().locator('.ptPage').first().click();
  await tool('Split…').click();
  await tool('At each chapter').click();
  await tool('Save 7 PDFs').click();
  await table.getByRole('link',{name:'3-lake.pdf'}).waitFor();
  assert.equal(await table.locator('a[download]').count(),7);
  assert.deepEqual(errors,[]);
  return;
}
if(word){
  if(process.argv.includes('--auto-page')){
    const invalid=await page.evaluate(()=>window.api.setSetting('wordCacheMiB','-1'));
    assert.ok(invalid.error);
    const set=await page.evaluate(()=>window.api.setSetting('wordAutoPage','1'));
    assert.equal(set.value,'1');
    await page.reload();
    await page.locator('#tabs .tab.on').waitFor();
    await page.evaluate(()=>window.appOpen('Letters/Invitation.docx'));
    await page.locator('.wordPreview canvas').waitFor({timeout:4000});
    assert.deepEqual(previewCalls,['POST','PUT']);
    await page.evaluate(()=>window.appCommand('app.settings'));
    await page.locator('#settingFind').fill('Word preview cache');
    const cleared=page.waitForResponse(r=>r.url().includes('/api/word-cache')&&r.request().method()==='DELETE');
    await page.getByRole('button',{name:'Clear Word previews'}).click();
    assert.equal((await cleared).status(),200);
    return;
  }
  const source='Letters/Invitation.docx', original=fs.readFileSync(path.join(project,source));
  const button=name=>page.getByRole('button',{name,exact:true});
  await page.evaluate(p=>window.appOpen(p),source);
  assert.equal(await button('Edit as Text').count(),1,'a Word file has its own actions');
  const pdf=await page.evaluate(async()=> (await window.api.exports()).find(f=>f.id==='pdf'));
  if(pdf.office?.some(p=>p.found))assert.ok(await button('Save as PDF').isVisible());
  else {
    assert.equal(await button('Save as PDF').count(),0,'no unusable PDF button without LibreOffice');
    assert.ok(await page.locator('.wordPanel').getByText(/LibreOffice/).isVisible());
  }
  if(wordPage){
    assert.deepEqual(previewCalls,[]);
    await button('Show the Page').click({timeout:3000});
    await page.locator('.wordPreview canvas').waitFor();
    assert.deepEqual(previewCalls,['POST','PUT']);
    await page.evaluate(()=>window.appOpen('report.md'));
    await page.evaluate(p=>window.appOpen(p),source);
    const pending=page.waitForRequest(r=>r.url().includes('/api/word-page')&&r.method()==='PUT');
    await button('Show the Page').click();
    await pending;
    await page.evaluate(()=>window.appOpen('report.md'));
    for(let n=0;n<50&&!previewCalls.includes('DELETE');n++)await page.waitForTimeout(50);
    assert.deepEqual(previewCalls,['POST','PUT','POST','PUT','DELETE']);
    assert.deepEqual(errors,[]);
    return;
  }
  const panel=page.locator('.wordPanel');
  await panel.locator('img').evaluateAll(images=>Promise.all(images.map(i=>i.decode())));
  const bounds=await panel.boundingBox(), work=await page.locator('#viewer').boundingBox();
  assert.ok(bounds.height>=work.height-26,'actions fill the work area');
  assert.ok((await button('More Formats').boundingBox()).y>work.y+work.height*0.7,'formats stand near the foot');
  if(process.env.WORD_SHOTS)await page.screenshot({path:path.join(process.env.WORD_SHOTS,'word.png')});
  await button('Edit as Text').focus();
  await page.keyboard.press('Enter');
  await button('Open the Word File').waitFor({timeout:60000});
  assert.ok((await page.locator('#tabs .tab.on').innerText()).includes('Invitation-2.md'));
  const text=fs.readFileSync(path.join(project,'Letters/Invitation-2.md'),'utf8');
  assert.match(text,/Invitation/);
  const picture=text.match(/media\/[^)\s]+\.png/);
  assert.ok(picture && fs.existsSync(path.join(project,'Letters',picture[0])),text);
  assert.ok(!text.includes('base64'));
  assert.equal(fs.readFileSync(path.join(project,'Letters/Invitation.md'),'utf8'),'Keep me');
  assert.deepEqual(fs.readFileSync(path.join(project,source)),original);
  if(process.env.WORD_SHOTS)await page.screenshot({path:path.join(process.env.WORD_SHOTS,'text.png')});
  assert.equal(await page.locator('#wordNotice').getByRole('button',{name:'Close',exact:true}).count(),1);
  const undo=page.locator('#wordNotice').getByRole('button',{name:'Undo'});
  if(await undo.count()){
    await page.locator('#editor').click();
    await page.keyboard.type('New text');
    await undo.click();
    assert.ok(fs.existsSync(path.join(project,'Letters/Invitation-2.md')),'an edited text cannot be undone');
    assert.ok(await button('Open the Word File').isVisible());
  }
  await button('Open the Word File').click();
  await button('More Formats').click();
  await page.locator('.convertTab').getByText('Invitation.docx',{exact:true}).first().waitFor();
  assert.deepEqual(errors,[]);
  console.log('Word actions passed');return;
}
if(viewer){
  const row=name=>page.locator('#sidebar .row').filter({hasText:name});
  assert.equal(await row('slides.pptx').count(),1);
  assert.ok(await row('slides.pptx').evaluate(e=>e.classList.contains('dim')));
  assert.ok(!await row('letter.rtf').evaluate(e=>e.classList.contains('dim')));
  await row('letter.rtf').click();
  assert.equal(await page.locator('#buildBtn').isVisible(),false,'RTF opens as a document, not control words');
  const result=page.locator('#previewPane');
  await page.evaluate(()=>window.appOpen('report.md'));
  await result.waitFor();
  for(const width of [1480,650]){
    await page.setViewportSize({width,height:840});
    await page.evaluate(()=>window.appOpen('chart.svg'));
    await page.locator('#viewer img').waitFor();
    assert.equal(await result.isVisible(),false,'a picture has no separate result');
    assert.equal(await page.locator('#resultHead').isVisible(),false);
    const work=await page.locator('#work').boundingBox(), pane=await page.locator('#editorPane').boundingBox();
    assert.ok(pane.width>work.width*0.9 && pane.height>work.height*0.9,'picture fills the work area');
    if(width===650)await page.locator('#sidebar').getByText('report.md',{exact:true}).first().click();
    else await page.locator('#tabs .tab').filter({hasText:'report.md'}).click();
    await result.waitFor();
    assert.ok(await page.locator('#buildBtn').isVisible());
  }
  assert.deepEqual(errors,[]);
  await page.evaluate(()=>window.appOpen('report.pdf'));
  await page.getByRole('button',{name:'Mark Up a Copy'}).waitFor();
  const back=page.getByRole('button',{name:'Open the Text'});
  assert.equal(await back.count(),1,'the generated PDF links back to its source');
  await back.click();
  await page.locator('#tabs .tab.on').filter({hasText:'report.md'}).waitFor({state:'attached'});
  assert.deepEqual(errors,[]);
  console.log('Viewer layout passed');
  return;
}
if(process.argv.includes('--explorer')){
  const tab=page.locator('.convertTab');
  const send=async names=>page.evaluate(async names=>{
    const ids=[];
    for(const name of names){
      const held=await window.api.takeOutside(new File(['# Report'],name));
      ids.push(held.id);
    }
    if(!window.appConvertOutside)return false;
    await window.appConvertOutside(ids);
    return true;
  },names);
  assert.equal(await send(['Новый файл.md','report.md']),true,'The desktop host can open Convert with server ids');
  await tab.locator('.cvItem').nth(1).waitFor();
  assert.equal(await tab.locator('.cvPaper[aria-pressed=true]').count(),2);
  await send(['third.md']);
  await tab.getByText('third.md',{exact:true}).waitFor();
  assert.equal(await tab.count(),1);
  assert.equal(await tab.locator('.cvItem').count(),3);
  assert.equal(await tab.locator('.cvPaper[aria-pressed=true]').count(),1);
  // Two more commands while three files are being converted: the list stays until the run has ended, then both files are in it.
  await tab.getByRole('button',{name:'Choose All'}).click();
  await page.evaluate(()=>{
    window.seen=[];
    const tab=document.querySelector('.convertTab');
    new MutationObserver(()=>window.seen.push([tab.querySelector('.cvPages').inert,tab.querySelectorAll('.cvItem').length])).observe(tab,{childList:true,subtree:true});
  });
  await tab.locator('.cvStrip .cvFormat').filter({hasText:'Plain text'}).click();
  await Promise.all([send(['fourth.md']),send(['fifth.md'])]);
  await tab.getByText('fifth.md',{exact:true}).waitFor();
  assert.equal(await tab.locator('.cvItem').count(),5);
  assert.equal(await tab.getByRole('link',{name:'Download'}).count(),3,'The run that was under way keeps its results');
  const seen=await page.evaluate(()=>window.seen);
  assert.ok(seen.some(([busy,n])=>busy&&n===3)&&!seen.some(([busy,n])=>busy&&n>3),'The list must not change under a run: '+JSON.stringify(seen));
  assert.deepEqual(errors,[]);
  return;
}
const inspecting=process.argv.includes('--preview');
const programs=process.argv.includes('--programs');
if(!many && !inspecting && !programs){
  const preview=await page.evaluate(()=>window.api.build({file:'report.md',format:'txt',keep:false},()=>{}));
  assert.ok(preview.ok && preview.result?.id,JSON.stringify(preview));
  assert.equal(fs.readFileSync(path.join(project,'report.txt'),'utf8'),'keep');
  assert.ok(!fs.existsSync(path.join(project,'report-3.txt')));
  const text=await page.evaluate(async id=>{
    const bytes=await window.api.resultBytes(id);
    const saved=await window.api.saveResult(id,'copy.txt');
    if(!saved.undo)throw Error('missing Undo receipt');
    await window.api.discardResult(id);
    return new TextDecoder().decode(bytes);
  },preview.result.id);
  assert.match(text,/Rates of reaction/);
  assert.equal(await page.evaluate(()=>typeof window.api.undoExports),'function');
  assert.equal(fs.readFileSync(path.join(project,'copy.txt'),'utf8'),text);
}
if(many)await page.evaluate(()=>window.appOpen('report.md'));
await page.locator('#menus').getByText('File',{exact:true}).click();
await page.getByRole('menu').getByText('Convert',{exact:true}).click({timeout:3000});
const tab=page.locator('.convertTab');
await tab.getByText('report.md',{exact:true}).waitFor();
if(process.argv.includes('--keep')){
  // One run of three files counts as one; the next run lets it go, the rows say so, and Keep More takes a larger number.
  await page.evaluate(()=>window.api.keepResults(1));
  const add=async(...names)=>{
    const [picker]=await Promise.all([page.waitForEvent('filechooser'),tab.getByRole('button',{name:/Choose Files/}).click()]);
    await picker.setFiles(names.map(n=>({name:n+'.md',mimeType:'text/markdown',buffer:Buffer.from('# '+n)})));
    await tab.locator('.cvItem').filter({hasText:names[names.length-1]+'.md'}).waitFor();
    await tab.locator('.cvStrip .cvFormat').filter({hasText:'Plain text'}).click();
    await tab.locator('.cvItem').filter({hasText:names[names.length-1]}).getByRole('link',{name:'Download'}).waitFor();
    await tab.locator('.cvStatus').getByText(/^[0-9]+ converted$/).waitFor();
  };
  const links=tab.getByRole('link',{name:'Download'}),places=tab.locator('.cvPlaces');
  await add('one','two','three');
  assert.equal(await links.count(),3,'All files of one run keep their downloads');
  assert.ok(await places.isHidden(),'One run has nothing to lose yet');
  for(const href of await links.evaluateAll(a=>a.map(x=>x.href)))assert.equal(await page.evaluate(u=>fetch(u).then(r=>r.status),href),200);
  await add('four');
  assert.equal(await links.count(),1);
  assert.equal(await tab.locator('.cvGone').count(),3);
  await places.getByText(/: 1 of 1[.]/).waitFor();
  if(out)await page.screenshot({path:path.join(out,'keep.png')});
  await places.getByRole('button',{name:/Keep More/}).click();
  assert.equal(await tab.locator('.cvKeep input').inputValue(),'2');
  await tab.locator('.cvKeep input').fill('0');
  assert.ok(await tab.locator('.cvDialog').getByRole('button',{name:'Apply'}).isDisabled());
  await tab.locator('.cvKeep input').fill('5');
  if(out)await page.screenshot({path:path.join(out,'keep-more.png')});
  await tab.locator('.cvDialog').getByRole('button',{name:'Apply'}).click();
  await places.waitFor({state:'hidden'});
  await add('five');
  assert.equal(await links.count(),2);
  assert.ok(await places.isHidden());
  assert.deepEqual(errors,[]);
  return;
}
if(process.argv.includes('--outside')){
  const choose=tab.getByRole('button',{name:/Choose Files/});
  assert.equal(await choose.count(),1,'Convert must offer a system file picker');
  const [picker]=await Promise.all([page.waitForEvent('filechooser'),choose.click()]);
  await picker.setFiles([{name:'report.md',mimeType:'text/markdown',buffer:Buffer.from('# Outside only')},
    ...['Notes.mdz','Отчёт.MDZ'].map(name=>({name,mimeType:'application/zip',buffer:Buffer.from('unread')}))]);
  const outside=tab.locator('.cvItem').filter({hasText:'Outside the project'});
  await outside.waitFor();
  const refused=tab.locator('.cvRefused'),skipped=await refused.innerText();
  assert.ok(skipped.includes('Notes.mdz') && skipped.includes('Отчёт.MDZ'),skipped);
  assert.equal(await tab.locator('.cvItem').count(),2);
  // What Convert cannot take is named, dropped alone or beside a file that it can, and nothing else changes.
  const dropNamed=names=>tab.evaluate((node,names)=>{const data=new DataTransfer();for(const name of names)data.items.add(new File(['# x'],name));node.dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:data}))},names);
  await dropNamed(['Статья.pdf']);
  await tab.locator('.ptNote').getByText(/Could not open.*Статья.pdf/).waitFor();
  await tab.locator('.cvViews').getByText('Files',{exact:true}).click();
  await dropNamed(['Статья.xls']);
  await refused.getByText('Not added: Статья.xls.').waitFor();
  assert.equal(await tab.locator('.cvItem').count(),2);
  const wide=await refused.locator('span').evaluate(e=>e.scrollWidth<=e.clientWidth&&e.getBoundingClientRect().right<=innerWidth);
  assert.ok(wide,'The whole line must be readable');
  if(out)await page.screenshot({path:path.join(out,'refused.png')});
  assert.match(await outside.innerText(),/report.md/);
  assert.equal(await outside.locator('.cvPaper').getAttribute('aria-pressed'),'true','New outside files must be the only targets until project files are selected');
  await dropNamed(['beside.md','table.xlsx']);
  await tab.locator('.cvItem').filter({hasText:'beside.md'}).waitFor();
  await refused.getByText('Not added: table.xlsx.').waitFor();
  await tab.getByRole('button',{name:'Remove beside.md'}).click();
  await page.waitForFunction(()=>document.querySelectorAll('.cvItem').length===2);
  await dropNamed(['report-again.md']);
  await tab.locator('.cvItem').filter({hasText:'report-again.md'}).waitFor();
  assert.ok(await refused.isHidden(),'The line must go with the next files');
  await tab.getByRole('button',{name:'Remove report-again.md'}).click();
  await page.waitForFunction(()=>document.querySelectorAll('.cvItem').length===2);
  await outside.locator('.cvPaper').click();
  assert.equal(await outside.locator('.cvPaper').getAttribute('aria-pressed'),'true');
  const plain=tab.locator('.cvStrip .cvFormat').filter({hasText:'Plain text'});
  await plain.click();
  await tab.locator('.cvItem .cvActions, .cvItem .cvError').first().waitFor();
  await outside.locator('.cvPaper').getByText(/Outside only/).first().waitFor();
  const download=outside.getByRole('link',{name:'Download'});
  assert.equal(await download.count(),1,'Outside conversions must offer a private download');
  const [copy]=await Promise.all([page.waitForEvent('download'),download.click()]);
  assert.match(fs.readFileSync(await copy.path(),'utf8'),/Outside only/);
  assert.equal(copy.suggestedFilename(),'report.txt');
  assert.ok(!fs.existsSync(path.join(project,'report-3.txt')));
  await outside.getByRole('button',{name:'Save into the Project'}).click();
  await tab.locator('.cvStatus').getByText('report-3.txt').waitFor();
  assert.match(fs.readFileSync(path.join(project,'report-3.txt'),'utf8'),/Outside only/);
  assert.equal(fs.readFileSync(path.join(project,'report.txt'),'utf8'),'keep');
  await page.reload();
  await page.locator('#tabs .tab.on').waitFor();
  if(!await tab.isVisible()){
    await page.locator('#menus').getByText('File',{exact:true}).click();
    await page.getByRole('menu').getByText('Convert',{exact:true}).click();
  }
  await tab.getByText('Outside the project',{exact:true}).first().waitFor();
  await tab.getByRole('button',{name:/Remove report.md/}).click();
  await tab.getByText('Outside the project',{exact:true}).waitFor({state:'detached'});
  assert.deepEqual((await page.evaluate(()=>window.api.outside())).files,[]);
  const session=await page.context().newCDPSession(page);
  async function drop(files){
    const box=await tab.boundingBox();
    const data={items:[],files,dragOperationsMask:1};
    for(const type of ['dragEnter','dragOver','drop'])
      await session.send('Input.dispatchDragEvent',{type,x:box.x+60,y:box.y+70,data});
  }
  const folder=path.join(scratch,'Папка'),images=path.join(folder,'img');
  fs.mkdirSync(images,{recursive:true});
  const png=Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/aXkAAAAASUVORK5CYII=','base64');
  fs.writeFileSync(path.join(images,'a.png'),png);
  fs.writeFileSync(path.join(folder,'notes.md'),'# Notes\n\n![A](img/a.png) ![B](img/b.png) ![C](https://example.org/web.png)');
  await drop([folder]);
  await tab.getByText('notes.md',{exact:true}).first().waitFor({timeout:4000});
  const held=await page.evaluate(()=>window.api.outside());
  assert.equal(held.files[0].pictures[0].name,'img/a.png');
  assert.equal(await outside.locator('.cvPaper').getAttribute('aria-pressed'),'true');
  await tab.locator('.cvStrip .cvFormat').filter({hasText:'Web page'}).first().click();
  await outside.getByText(/Missing pictures.*b.png/).waitFor();
  await outside.getByText(/Web.*web.png/).waitFor();
  const picture=path.join(scratch,'b.png');
  fs.writeFileSync(picture,png);
  await drop([picture]);
  await outside.getByText(/Missing pictures/).waitFor({state:'detached'});
  const [html]=await Promise.all([page.waitForEvent('download'),download.click()]);
  assert.equal((fs.readFileSync(await html.path(),'utf8').match(/data:image\/png/g)||[]).length,2);
  const catalogue=tab.locator('.cvCatalogue');
  await tab.getByText('All Formats',{exact:true}).click();
  await catalogue.locator('[data-format=html]').click();
  await catalogue.locator('.cvTools button:enabled').last().waitFor();
  await catalogue.locator('.cvTools strong').getByText('notes.html').waitFor();
  assert.equal(await catalogue.getByRole('link',{name:'Download'}).count(),1,'Download also comes first in All Formats');
  await catalogue.getByText(/Web.*web.png/).waitFor();
  await tab.getByRole('button',{name:'Files',exact:true}).click();
  const doc=path.join(scratch,'letter.docx');
  cp.execFileSync('pandoc',['-o',doc],{input:'![test](img/a.png)',cwd:folder});
  await drop([doc]);
  const letter=outside.filter({hasText:'letter.docx'});
  await letter.locator('.cvPaper[aria-pressed=true]').waitFor();
  assert.equal(await outside.filter({hasText:'notes.md'}).getByRole('link',{name:'Download'}).count(),1,
    'Adding a file must leave earlier outside downloads available');
  await tab.getByText('All Formats',{exact:true}).click();
  await catalogue.locator('[data-format=md]').click();
  const [markdown]=await Promise.all([page.waitForEvent('download'),catalogue.getByRole('link',{name:'Download'}).click()]);
  assert.equal(markdown.suggestedFilename(),'letter.md');
  assert.match(fs.readFileSync(await markdown.path(),'utf8'),/encoding: base64/);
  await catalogue.locator('[data-format=latex]').click();
  const [archive]=await Promise.all([page.waitForEvent('download'),catalogue.getByRole('link',{name:'Download'}).click()]);
  assert.equal(archive.suggestedFilename(),'letter.zip');
  const listing=cp.execFileSync(py,['-m','zipfile','-l',await archive.path()],{encoding:'utf8'});
  assert.match(listing,/letter[.]tex/);
  assert.match(listing,/media.*png/);
  assert.ok(!fs.existsSync(path.join(project,'letter.md')));
  await tab.getByRole('button',{name:'Files',exact:true}).click();
  const book=path.join(scratch,'Книга.mdz');
  cp.execFileSync(py,['-c',"import sys,zipfile;z=zipfile.ZipFile(sys.argv[1],'w');z.writestr('index.md','# Book text\\n\\n![](b.png)');z.writestr('style.lua','-- ignored');z.close()",book]);
  const original=fs.readFileSync(book);
  await drop([book,picture]);
  const volume=outside.filter({hasText:'Книга.mdz'});
  await volume.locator('.cvPaper[aria-pressed=true]').waitFor({timeout:5000});
  await tab.locator('.cvStrip .cvFormat').filter({hasText:'Web page'}).first().click();
  await volume.getByText(/Missing pictures.*b.png/).waitFor();
  await volume.getByText(/style.lua/).waitFor();
  assert.equal(await volume.locator('.cvDrop').count(),0);
  const [pageCopy]=await Promise.all([page.waitForEvent('download'),volume.getByRole('link',{name:'Download'}).click()]);
  assert.equal(pageCopy.suggestedFilename(),'Книга.html');
  assert.match(fs.readFileSync(await pageCopy.path(),'utf8'),/Book text/);
  assert.deepEqual(fs.readFileSync(book),original);
  assert.equal(fs.existsSync(path.join(project,'Книга.html')),false);
  const [mdzPicker]=await Promise.all([page.waitForEvent('filechooser'),choose.click()]);
  assert.match(await mdzPicker.element().getAttribute('accept'),/\.mdz/);
  await mdzPicker.setFiles(book);
  await tab.locator('.cvOutside').nth(3).waitFor();
  assert.equal(await volume.count(),2);
  assert.match(fs.readFileSync(path.join(project,file),'utf8'),/Hydrolysis/);
  assert.deepEqual(errors,[]);
  return;
}
if(programs){
  const requests=[];
  page.on('request',r=>{if(r.url().endsWith('/api/build'))requests.push(r.postDataJSON())});
  const map=tab.getByRole('button',{name:'Map',exact:true});
  assert.equal(await map.count(),1);
  await map.click();
  const routes=tab.locator('.cvMap');
  await routes.getByText('report.md',{exact:true}).waitFor();
  const pandoc=routes.getByRole('button',{name:'Pandoc',exact:true});
  await pandoc.click();
  assert.ok(await routes.locator('svg path').count()>=2);
  assert.equal(await routes.locator('[data-format=epub]').count(),1);
  assert.equal(await routes.locator('[data-format=pdf]').count(),0);
  assert.equal(await routes.locator('[data-format=mediawiki]').count(),1);
  assert.equal(requests.length,0);
  await pandoc.click();
  if(out)await page.screenshot({path:path.join(out,'map.png')});
  await routes.locator('[data-format=txt]').click();
  await tab.locator('.cvResult').getByText(/Rates of reaction/).first().waitFor();
  assert.equal(requests.at(-1).keep,false);
  await tab.getByRole('button',{name:'Files',exact:true}).click();
  requests.length=0;
  const plain=tab.locator('.cvStrip .cvFormat').filter({hasText:'Plain text'});
  const menu=tab.locator('.cvPrograms');
  await plain.click({button:'right'});
  assert.equal(await menu.count(),1);
  if(out)await page.screenshot({path:path.join(out,'programs.png')});
  await menu.getByText('Pandoc',{exact:true}).click();
  assert.equal(requests.length,0);
  await plain.click();
  await tab.locator('.cvStatus').getByText('report-3.txt',{exact:true}).waitFor({timeout:30000});
  assert.equal(requests.at(-1).program,'pandoc');
  const made=tab.locator('.cvHead .cvWriter');
  assert.match(await made.innerText(),/Pandoc/);
  await made.click();
  await menu.getByText('Auto',{exact:true}).click();
  await tab.locator('.cvStatus').getByText('report-4.txt',{exact:true}).waitFor({timeout:30000});
  assert.ok(!('program' in requests.at(-1)));
  await tab.getByText('All Formats',{exact:true}).click();
  await tab.locator('[data-format=txt]').click();
  const result=tab.locator('.cvResult');
  await result.getByText(/Rates of reaction/).first().waitFor();
  await tab.locator('.cvTools .cvWriter').click();
  await menu.getByText('Pandoc',{exact:true}).click();
  await result.getByText(/Rates of reaction/).first().waitFor();
  assert.equal(requests.at(-1).program,'pandoc');
  assert.equal(requests.at(-1).keep,false);
  await tab.locator('[data-format=html]').click();
  assert.equal(await tab.locator('.cvTools .cvWriter').count(),0);
  await result.getByText(/Rates of reaction/).first().waitFor();
  assert.equal(await page.evaluate(()=>window.api.store.get('convertPrograms',{}).txt),'pandoc');
  // An office file: a PDF of it has one program, so there is no choice, and the one kept for Markdown is not sent.
  await page.evaluate(()=>{const kept=window.api.store.get('convertPrograms',{});kept.pdf='typst';kept.odt='gone';window.api.store.set('convertPrograms',kept)});
  await page.reload();
  await page.locator('#side .row').filter({hasText:'letter.docx'}).first().click({button:'right'});
  await page.getByRole('menu').getByText('Convert',{exact:true}).last().click();
  await tab.getByText('letter.docx',{exact:true}).first().waitFor();
  requests.length=0;
  await tab.getByRole('button',{name:'Map',exact:true}).click();
  assert.equal(await routes.locator('.cvWriters button').filter({hasText:'engines'}).count(),0);
  assert.equal(await routes.locator('[data-format=pdf]').getAttribute('title'),'LibreOffice');
  if(out)await page.screenshot({path:path.join(out,'map-word.png')});
  await routes.locator('[data-format=pdf]').click();
  await page.waitForFunction(()=>!document.querySelector('.cvTools button:last-child').disabled||document.querySelector('.cvResult')?.textContent.length>3,null,{timeout:60000}).catch(()=>{});
  assert.equal(await tab.locator('.cvTools .cvWriter').count(),0);
  assert.ok(requests.length&&!('program' in requests.at(-1)),JSON.stringify(requests));
  assert.equal(await tab.locator('[data-format=odt]').count()>0,true);
  assert.deepEqual(errors,[]);
  console.log('Program selection passed');
  return;
}
if(inspecting){
  const jobs=[];
  page.on('request',r=>{if(r.url().endsWith('/api/build'))jobs.push(r.postDataJSON())});
  const view=tab.getByRole('button',{name:'All Formats',exact:true});
  assert.equal(await view.count(),1);
  await view.click();
  const search=tab.getByRole('searchbox'),paper=tab.locator('.cvResult');
  await search.fill('txt');
  assert.equal(jobs.length,0);
  await tab.locator('[data-format=txt]').click();
  await paper.getByText(/Rates of reaction/).first().waitFor();
  assert.deepEqual(jobs,[{file:'report.md',format:'txt',keep:false}]);
  assert.ok(!fs.existsSync(path.join(project,'report-3.txt')));
  await search.fill('');
  if(out)await page.screenshot({path:path.join(out,'all.png')});
  await tab.getByRole('button',{name:'Save',exact:true}).click();
  await tab.locator('.cvStatus').getByText('report-3.txt',{exact:true}).waitFor();
  assert.match(fs.readFileSync(path.join(project,'report-3.txt'),'utf8'),/Rates of reaction/);
  assert.equal(fs.readFileSync(path.join(project,'report.txt'),'utf8'),'keep');
  for(const format of ['docx','epub']){
    await tab.locator('[data-format='+format+']').click();
    await paper.getByText(/Rates of reaction/).first().waitFor({timeout:30000});
    assert.equal(await paper.locator('.cvApprox').count(),0);
    assert.ok(!fs.existsSync(path.join(project,'report.'+format)));
    if(out)await page.screenshot({path:path.join(out,format+'.png')});
  }
  await tab.locator('[data-format=pdf]').click();
  await paper.locator('canvas').waitFor({timeout:30000});
  assert.ok(!fs.existsSync(path.join(project,'report.pdf')));
  await tab.getByRole('button',{name:'Files',exact:true}).click();
  assert.equal(await paper.count(),0);
  await view.click();
  assert.match(await tab.locator('[data-format=pdf-cropped]').innerText(),/cut to the text/);
  await tab.getByRole('button',{name:'Files',exact:true}).click();

  await view.click();
  const before=jobs.length;
  let resume;
  const gate=new Promise(resolve=>{resume=resolve});
  await page.route('**/api/build',async r=>{await gate; await r.continue()},{times:1});
  const started=page.waitForRequest('**/api/build');
  await tab.locator('[data-format=txt]').click();
  await started;
  await tab.locator('[data-format=html]').click();
  await page.locator('#tabs .tab').getByText('report.md',{exact:true}).click();
  resume();
  await page.waitForFunction(()=>!document.body.classList.contains('converting'));
  await page.locator('#tabs .tab').getByText('Convert',{exact:true}).click();
  await page.waitForFunction(()=>!document.querySelector('.cvBar').inert);
  assert.equal(jobs.length,before+1,'do not start waiting previews after leaving');
  await view.click();
  await tab.locator('[data-format=txt]').click();
  await paper.getByText(/Rates of reaction/).first().waitFor();
  await page.route('**/api/result',async route=>{
    fs.writeFileSync(path.join(project,file),'# Hydrolysis\n\nRevised text.');
    await route.continue();
  },{times:1});
  await tab.getByRole('button',{name:'Save',exact:true}).click();
  await paper.getByText(/Revised text/).first().waitFor();
  assert.ok(!fs.existsSync(path.join(project,'report-4.txt')));
  await tab.getByRole('button',{name:'Files',exact:true}).click();
  await page.evaluate(()=>window.api.store.set('set.convertLayout','cards'));
  await page.reload();
  await page.locator('#tabs .tab.on').waitFor();
  if(!await tab.isVisible()){
    await page.evaluate(()=>window.appOpen('report.md'));
    await page.locator('#menus').getByText('File',{exact:true}).click();
    await page.getByRole('menu').getByText('Convert',{exact:true}).click();
  }
  await view.click();
  assert.ok(await tab.locator('.cvCards [data-format]').count()>60);
  assert.ok(!await tab.locator('.cvInspect').isVisible());
  await tab.locator('[data-format=txt]').click();
  await paper.getByText(/Revised text/).first().waitFor();
  await tab.locator('.cvCards [data-format=txt] .cvThumb pre').waitFor();
  if(out)await page.screenshot({path:path.join(out,'cards.png')});
  await tab.getByRole('button',{name:'Files',exact:true}).click();
  const plain=tab.locator('.cvStrip .cvFormat').filter({hasText:'Plain text'});
  await plain.hover();
  const count=jobs.length;
  await page.mouse.down();
  await page.mouse.move(400,300);
  await page.mouse.up();
  await page.waitForTimeout(250);
  assert.equal(jobs.length,count,'releasing off the button must not export');
  await plain.hover();
  await page.mouse.down();
  await tab.locator('.cvHold .cvPage:last-child').getByText(/Revised text/).last().waitFor({timeout:6000});
  if(out)await page.screenshot({path:path.join(out,'hold.png')});
  await page.mouse.up();
  assert.equal(await tab.locator('.cvHold').count(),0);
  assert.ok(!fs.existsSync(path.join(project,'report-4.txt')));
  assert.equal(jobs.at(-1).keep,false);
  await plain.press('Space',{delay:600});
  assert.equal(jobs.length,count+2);
  assert.ok(jobs.slice(count).every(r=>r.keep===false));
  assert.equal(await tab.locator('.cvHold').count(),0);
  await page.waitForFunction(()=>!document.querySelector('.cvStrip').inert && !document.querySelector('.cvBar').inert);
  assert.ok(!fs.existsSync(path.join(project,'report-4.txt')));
  assert.deepEqual(errors,[]);
  console.log('Convert preview passed');
  return;
}
if(many){
  await tab.getByText('Project files…').click({timeout:2000});
  const dialog=tab.getByRole('dialog');
  for(const folder of ['Coast','Rivers','Valleys'])await dialog.getByLabel(folder+'/notes.md').check();
  await dialog.getByText('Apply').click();
  const cards=tab.locator('.cvItem'), papers=cards.locator('button.cvPaper');
  assert.equal(await cards.count(),4);
  if(process.argv.includes('--combine-uploads')){
    await page.evaluate(async()=>{
      const ids=[];
      for(const title of ['North','South'])ids.push((await window.api.takeOutside(new File(['# '+title+'\n\nBody.'],'same.md'))).id);
      await window.appConvertOutside(ids);
    });
    await tab.getByRole('button',{name:'One result each'}).click({timeout:3000});
    await tab.getByRole('menuitemradio',{name:'All in one file'}).click();
    assert.equal(await tab.locator('.cvNumber').count(),2);
    await papers.last().press('Alt+ArrowLeft');
    await tab.getByText('Plain text',{exact:true}).click();
    const link=tab.locator('.cvStatus a[download]');
    await link.waitFor({timeout:20000});
    const download=page.waitForEvent('download');
    await link.click();
    const made=fs.readFileSync(await (await download).path(),'utf8');
    assert.ok(made.includes('South')&&made.indexOf('North')>made.indexOf('South'),made);
    assert.ok(!fs.existsSync(path.join(project,'same.txt')));
    await tab.getByText('Save into the Project',{exact:true}).click({timeout:2500});
    const undo=tab.getByRole('button',{name:'Undo',exact:true});
    await undo.waitFor({timeout:4000});
    assert.equal(fs.readFileSync(path.join(project,'same.txt'),'utf8'),made);
    await undo.click({timeout:4000});
    await undo.waitFor({state:'hidden',timeout:4000});
    assert.ok(!fs.existsSync(path.join(project,'same.txt')));
    await tab.getByText('Choose All').click({timeout:2500});
    assert.equal(await tab.locator('.cvNumber').count(),6);
    await tab.getByText('Plain text',{exact:true}).click();
    await link.waitFor({timeout:15000});
    const mixed=page.waitForEvent('download');
    await link.click();
    const text=fs.readFileSync(await (await mixed).path(),'utf8');
    assert.ok(text.includes('Hydrolysis')&&text.indexOf('South')>text.indexOf('Hydrolysis')&&text.indexOf('North')>text.indexOf('South'),text);
    assert.equal(fs.readFileSync(path.join(project,'report.txt'),'utf8'),'keep');
    assert.deepEqual(errors,[]);
    console.log('Ordered uploads and mixed report passed');
    return;
  }
  if(process.argv.includes('--combine')){
    await tab.getByRole('button',{name:'One result each'}).click({timeout:2500});
    await tab.getByRole('menuitemradio',{name:'All in one file'}).click();
    assert.equal(await tab.locator('.cvNumber').count(),4);
    await tab.getByRole('button',{name:'All Formats',exact:true}).click();
    await tab.locator('dialog.cvPicker').waitFor({timeout:2000});
    await page.keyboard.press('Escape');
    await papers.nth(3).press('Alt+ArrowLeft');
    await papers.nth(2).dragTo(papers.first());
    assert.equal(await papers.first().getAttribute('aria-label'),'Valleys/notes.md');
    await tab.getByRole('button',{name:'All in one file'}).click();
    if(out)await page.screenshot({path:path.join(out,'convert-37.png')});
    await page.keyboard.press('Escape');
    await tab.getByText('Plain text',{exact:true}).click();
    const output=path.join(project,'Valleys','notes.txt');
    await tab.locator('.cvStatus').getByText('notes.txt').waitFor({timeout:15000});
    const made=fs.readFileSync(output,'utf8');
    let last=-1;
    for(const name of ['Valleys','Hydrolysis','Coast','Rivers']){
      const i=made.indexOf(name);
      assert.ok(i>last,made);last=i;
    }
    assert.equal(fs.readFileSync(path.join(project,'report.txt'),'utf8'),'keep');
    assert.ok(!fs.existsSync(path.join(project,'Rivers','notes.txt')));
    assert.deepEqual(errors,[]);
    console.log('Ordered report passed');return;
  }
  await tab.getByText('from Coast').waitFor();
  assert.equal(await cards.first().locator('.cvFolder').count(),0);
  const position=async()=>papers.first().evaluate(e=>e.getBoundingClientRect().top);
  const top=await position();
  if(out)await page.screenshot({path:path.join(out,'convert-36.png')});
  await papers.nth(1).click();
  await papers.nth(3).click({modifiers:['Shift']});
  await papers.nth(2).press('Space');
  assert.equal(await tab.locator('.cvPaper[aria-pressed=true]').count(),2);
  if(out)await page.screenshot({path:path.join(out,'convert-38.png')});
  await tab.getByText('Plain text',{exact:true}).click();
  await cards.nth(3).getByText('notes.txt').waitFor({timeout:30000});
  assert.ok(fs.existsSync(path.join(project,'Coast','notes.txt')));
  assert.ok(!fs.existsSync(path.join(project,'Rivers','notes.txt')));
  assert.ok(!fs.existsSync(path.join(project,'report-3.txt')));
  await tab.getByText('Choose All').click();
  const started=[];
  let unblock;
  const gate=new Promise(resolve=>{unblock=resolve});
  await page.route('**/api/build',async route=>{
    const data=route.request().postDataJSON();
    started.push(data.file);
    if(started.length===1)await gate;
    if(data.file==='Rivers/notes.md')return route.fulfill({status:400,json:{error:'Test rejection',code:'body'}});
    await route.continue();
  });
  await tab.getByText('Web page',{exact:true}).click();
  if(out)await page.screenshot({path:path.join(out,'convert-10.png')});
  await tab.getByText('Stop',{exact:true}).click();
  unblock();
  await cards.first().getByText('report.html').waitFor({timeout:30000});
  await tab.getByText(/Stopped/).waitFor();
  assert.deepEqual(started,['report.md']);
  await tab.getByText('Web page',{exact:true}).click();
  await cards.last().getByText('notes.html').waitFor({timeout:45000});
  await cards.nth(2).getByText(/Test rejection/).waitFor();
  await cards.first().locator('.cvPaper').getByText('Rates of reaction.',{exact:true}).first().waitFor({timeout:2500});
  assert.equal(await position(),top);
  if(out)await page.screenshot({path:path.join(out,'convert-11.png')});
  const undo=tab.getByRole('button',{name:'Undo',exact:true});
  assert.equal(await undo.count(),1);
  let receipts;
  await page.route('**/api/undo',route=>{
    receipts=route.request().postDataJSON().ids;
    return route.fulfill({json:{moved:['report-2.html','Coast/notes.html'],left:[{file:'Valleys/notes.html',why:'changed'}]}});
  });
  await undo.click();
  await tab.locator('.cvStatus').getByText(/Valleys.*changed/).waitFor();
  assert.equal(new Set(receipts).size,3);
  assert.equal(await undo.isVisible(),false);
  await papers.nth(1).click();
  await papers.nth(3).click();
  await tab.getByRole('button',{name:'All Formats',exact:true}).click();
  await tab.locator('[data-format=txt]').click();
  await tab.getByRole('button',{name:'Save All 2'}).click();
  await cards.nth(3).getByText('notes-2.txt').waitFor({timeout:12000});
  assert.ok(fs.existsSync(path.join(project,'Coast','notes-2.txt')));
  assert.ok(!fs.existsSync(path.join(project,'Rivers','notes.txt')));
  assert.ok(!fs.existsSync(path.join(project,'report-3.txt')));
  assert.deepEqual(errors,[]);
  console.log('Batch conversion passed');
  return;
}
assert.match(await tab.locator('.cvPaper').innerText(),/Hydrolysis/);
assert.ok(await tab.locator('.cvPaper pre span').count());
await tab.locator('.cvFormat img').evaluateAll(images=>Promise.all(images.map(img=>img.decode())));
assert.equal(await tab.locator('.cvStrip .cvFormat').count(),5);
if(out)await page.screenshot({path:path.join(out,'convert-02.png')});
await tab.getByText('Plain text',{exact:true}).click();
await tab.locator('[role=status]').getByText('report-3.txt',{exact:true}).waitFor({timeout:30000});
assert.equal(fs.readFileSync(path.join(project,'report.txt'),'utf8'),'keep');
assert.match(fs.readFileSync(path.join(project,'report-3.txt'),'utf8'),/Rates of reaction/);
if(out)await page.screenshot({path:path.join(out,'convert-35.png')});
await tab.getByText('report.txt was there already and stays',{exact:true}).waitFor();
await tab.locator('[role=status] button').click();
await page.locator('#tabs .tab.on').getByText('report-3.txt').waitFor();
await page.locator('#tabs .tab').getByText('Convert').click();
assert.equal(await tab.locator('.cvPaper').count(),2);
const more=tab.getByText('More',{exact:true});
await more.click({timeout:2000});
const search=tab.getByRole('searchbox');
await search.fill('jira');
await tab.getByRole('button',{name:'Star Jira',exact:true}).click();
await search.press('Escape');
assert.equal(await tab.locator('.cvStrip .cvFormat').count(),6);
await more.click();
await tab.getByText('Wikis and forums',{exact:true}).click();
if(out)await page.screenshot({path:path.join(out,'convert-07.png')});
await search.fill('epub');
await search.press('Enter');
await tab.locator('[role=status]').getByText('report.epub',{exact:true}).waitFor({timeout:30000});
assert.ok(fs.statSync(path.join(project,'report.epub')).size);
assert.equal(await tab.locator('.cvStrip .cvFormat').count(),7);
await page.setViewportSize({width:650,height:650});
await tab.locator('.cvNext').click();
assert.ok(await tab.locator('.cvStrip').evaluate(e=>e.scrollLeft>0));
await more.click();
assert.ok(await search.isVisible());
await search.press('Escape');
await page.setViewportSize({width:1480,height:840});
await page.reload();
await page.locator('#tabs .tab.on').waitFor();
await page.locator('#side .row').filter({hasText:'report.md'}).first().click({button:'right'});
await page.locator('.mi').getByText('Convert',{exact:true}).click();
await tab.getByText('Jira',{exact:true}).waitFor();
await tab.locator('.cvStrip').getByText('PDF',{exact:true}).click();
await tab.locator('canvas').waitFor({timeout:45000}).catch(async e=>{
  throw Error((await tab.locator('[role=status]').innerText())+' '+e.message);
});
assert.ok(fs.readFileSync(path.join(project,'report.pdf')).subarray(0,5).equals(Buffer.from('%PDF-')));
if(out)await page.screenshot({path:path.join(out,'convert-03.png')});
await tab.getByText('Word',{exact:true}).click();
await page.waitForFunction(()=>!document.querySelector('.cvStatus').textContent.includes('Converting'),null,{timeout:30000});
assert.match(await tab.locator('.cvStatus').innerText(),/report[.]docx/);
await tab.locator('.cvSample').getByText('Hydrolysis',{exact:false}).first().waitFor();
await tab.getByText('Approximate preview',{exact:true}).waitFor();
if(out)await page.screenshot({path:path.join(out,'convert-word.png')});
const docx=page.locator('#side .row').filter({hasText:'report.docx'}).first();
await docx.dragTo(tab.locator('.cvPages'));
await tab.locator('.cvItem').getByText('report.docx',{exact:true}).waitFor();
const offers=name=>tab.locator('.cvFormat').filter({hasText:name}).count();
assert.equal(await offers('Word'),1);
await tab.locator('.cvItem').first().locator('button.cvPaper').click();
await tab.getByText('Plain text',{exact:true}).waitFor();
await docx.click({button:'right'});
await page.locator('.mi').getByText('Convert',{exact:true}).click();
await tab.locator('.cvPage').getByText('report.docx',{exact:true}).waitFor();
await tab.locator('.cvStrip').getByText('PDF',{exact:true}).waitFor();
assert.equal(await offers('Word'),0);
assert.equal(await offers('Plain text'),1);
await tab.getByText('No preview available',{exact:true}).waitFor();
await page.locator('#tabs .tab.on .x').click();
await tab.waitFor({state:'detached'});
assert.ok(await page.locator('#editor').isVisible());
assert.deepEqual(errors,[]);
console.log('Convert tab passed');
}finally{if(browser)await browser.close();server.kill()}
}
test().catch(e=>{console.error(e);process.exitCode=1});
