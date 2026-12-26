const fs = require("fs"), vm = require("vm"), assert = require("assert"), path = require("path");
const nodes = new Map();
const element = () => ({textContent: "", hidden: false, dataset: {}, children: [], append() {}, replaceChildren(...kids) { this.children = kids; }, get firstChild() { return this.children[0]; }, setAttribute() {}, removeAttribute(name) { delete this[name]; },
  addEventListener(name, run) { (this.on = this.on || {})[name] = run; }, classList: {add() {}, remove() {}, toggle() {}}, style: {}});
const document = {body: element(), addEventListener() {}, querySelector(s) { if (!nodes.has(s)) nodes.set(s, element()); return nodes.get(s); }, querySelectorAll: () => [], createElement: element};
const window = {addEventListener() {}};
const context = {window, document, location: {hash: "", search: ""}, navigator: {platform: process.env.PLATFORM || "test"}, api: {project: async () => context.S.project, document: async () => null, built: async () => null}, console, clearTimeout() {}, setTimeout() {}, confirm: () => true};
let source = fs.readFileSync(path.join(process.argv[1], "js/app.js"), "utf8");
source = source.replace("  start();", `
  renderTabs = renderSide = refreshAll = onSelection = () => {};
  showViewer = async () => {};
  window.test = {S, takeCommands, openFile, closeTab, save, mountEditor, anyDirty, checkDisk, resolveConflict, renderNotice, findPdf, showPdf, scheduleDiskCheck, saveSoon, newFile, showProjectStart, chooseMain, treeNote, runBuild, buildHint, reload, menuItems, pageKeys, onKey, keyLabel, useKeys, COMMANDS};
`);
vm.runInNewContext(fs.readFileSync(path.join(process.argv[1], "js/keys.js"), "utf8"), context); context.AppKeys = window.AppKeys;
vm.runInNewContext(fs.readFileSync(path.join(process.argv[1], "js/outline.js"), "utf8"), context); context.AppOutline = window.AppOutline;
vm.runInNewContext(fs.readFileSync(path.join(process.argv[1], "js/insert.js"), "utf8"), context); context.AppInsert = window.AppInsert;
vm.runInNewContext(fs.readFileSync(path.join(process.argv[1], "js/merge.js"), "utf8"), context); context.AppMerge = window.AppMerge;
vm.runInNewContext(fs.readFileSync(path.join(process.argv[1], "js/counts.js"), "utf8"), context); context.AppCounts = window.AppCounts;
vm.runInNewContext(fs.readFileSync(path.join(process.argv[1], "js/header.js"), "utf8"), context); context.AppHeader = window.AppHeader;
vm.runInNewContext(source, context);
const {S, takeCommands, openFile, closeTab, save, mountEditor, anyDirty, checkDisk, resolveConflict, renderNotice, findPdf, showPdf, scheduleDiskCheck, saveSoon, newFile, showProjectStart, chooseMain, treeNote, runBuild, buildHint, reload, menuItems, pageKeys, onKey, keyLabel, useKeys, COMMANDS} = window.test;
takeCommands(JSON.parse(fs.readFileSync(path.join(process.argv[1], "commands.json"), "utf8")));
useKeys({});
