// Shared helpers for the lucid-writer always-on hooks. Every path fails open:
// a bad flag or a missing rules file never blocks a session or a prompt.
const crypto = require('crypto');
const fs = require('fs');
const os = require('os');
const path = require('path');

const MODES = ['off', 'prose', 'full'];
// lite is no longer a mode (use prose); a 'lite' flag reads as off.
const ALIASES = { on: 'full' };

// Antigravity sets PLUGIN_DATA in hooks and ANTIGRAVITY_APP_DATA_DIR in tool
// shells (where <appDataDir>/plugin_data/lucid-writer is writable in the sandbox).
// Explicit CLAUDE_CONFIG_DIR wins so Claude Code and its tests stay isolated.
function agyDataDir() {
  if (process.env.CLAUDE_CONFIG_DIR) return null;
  if (process.env.PLUGIN_DATA) return process.env.PLUGIN_DATA;
  if (process.env.ANTIGRAVITY_APP_DATA_DIR) {
    return path.join(process.env.ANTIGRAVITY_APP_DATA_DIR, 'plugin_data', 'lucid-writer');
  }
  return null;
}

function stateDir() {
  return process.env.CLAUDE_CONFIG_DIR || agyDataDir() || path.join(os.homedir(), '.claude');
}

function dataDir() {
  return agyDataDir() || path.join(stateDir(), 'lucid-writer');
}

function flagPath() {
  return path.join(stateDir(), '.lucid-writer-mode');
}

function normalise(mode) {
  const m = ALIASES[mode] || mode;
  return MODES.includes(m) ? m : 'off';
}

// Absent or unreadable flag means off: always-on is opt-in.
function readMode() {
  try {
    return normalise(fs.readFileSync(flagPath(), 'utf8').trim());
  } catch (e) {
    return 'off';
  }
}

function setMode(arg) {
  const mode = normalise(arg);
  if (mode === 'off') {
    try { fs.unlinkSync(flagPath()); } catch (e) {}
    return;
  }
  fs.mkdirSync(path.dirname(flagPath()), { recursive: true });
  fs.writeFileSync(flagPath(), mode);
}

function readRules(name) {
  try {
    return fs.readFileSync(path.join(__dirname, 'rules', `${name}.md`), 'utf8').trim();
  } catch (e) {
    return '';
  }
}

const VOICE_MAX = 4000;

function rulesCmd() {
  return agyDataDir() ? '/lucid-writer:rules (lucid-writer-rules)' : '/lucid-writer:rules';
}

function voiceUntrustedNotice() {
  return `Project voice in .lucid-writer/voice.md is not trusted; run ${rulesCmd()} trust after reviewing it.`;
}

function rulesUntrustedNotice() {
  return `Project rules in .lucid-writer/rules.json are not trusted; run ${rulesCmd()} trust after reviewing them.`;
}

// A voice profile file as an injected block, or '' when it is missing, empty,
// a symlink or not a file. It is style evidence; the full rules keep it from adding claims.
function voiceText(text, file, label) {
  const cut = text.length > VOICE_MAX ? text.slice(0, VOICE_MAX) + '\n[voice profile truncated]' : text;
  return `### ${label} voice (${file})\n\n${cut}`;
}

function readVoiceFile(file, allowSymlink = false) {
  try {
    const st = allowSymlink ? fs.statSync(file) : fs.lstatSync(file);
    if (!st.isFile() || st.size > 65536) return null;
    return fs.readFileSync(file);
  } catch (e) {
    return null;
  }
}

// Nearest ancestor with .lucid-writer/ up to the enclosing git root, else git root or cwd.
function projectRoot(cwd = process.cwd()) {
  const start = path.resolve(cwd);
  const home = path.resolve(os.homedir());
  let cur = start;
  let gitRoot = null;
  while (true) {
    try {
      if (fs.statSync(path.join(cur, '.lucid-writer')).isDirectory() && (cur === start || cur !== home)) {
        return cur;
      }
    } catch (e) {}
    if (fs.existsSync(path.join(cur, '.git'))) {
      gitRoot = cur;
      break;
    }
    const parent = path.dirname(cur);
    if (parent === cur || parent === home) break;
    cur = parent;
  }
  return gitRoot || start;
}

// The project voice loads only when its sha256 is trusted, like project rules;
// otherwise the global voice or the default loads, and a notice says why.
function voiceBlock(cwd) {
  const root = projectRoot(cwd);
  const file = path.join(root, '.lucid-writer', 'voice.md');
  const buf = readVoiceFile(file, false);
  let notice = '';
  if (buf !== null && buf.toString('utf8').trim()) {
    if (isTrusted(file, buf, readJson(globalRulesPath()))) {
      return voiceText(buf.toString('utf8').trim(), file, 'Project');
    }
    notice = voiceUntrustedNotice();
  }
  const globalFile = path.join(dataDir(), 'voice.md');
  const gbuf = readVoiceFile(globalFile, true);
  const body = gbuf !== null && gbuf.toString('utf8').trim()
    ? voiceText(gbuf.toString('utf8').trim(), globalFile, 'Global')
    : readRules('voice-default');
  return [body, notice].filter(Boolean).join('\n\n');
}

const RULES_BUDGET = 2000; // whole learned-rules block, header and notices included
const RULE_MAX = 300;
const OVERFLOW_RESERVE = 70;

const NEGATION = /\b(never|don'?t|do not|doesn'?t|avoid|stop|no|not)\b/;
const STRONG = '(?:drive[sn]?|driving|cause[sd]?|causal|causing|prove[sn]?|proving|demonstrate[sd]?|reprogram\\w*|regulate[sd]?|mediate[sd]?|induce[sd]?)';
const WEAK = '(?:correlat\\w*|associat\\w*|observational|cross-sectional|descriptive)';
const OBJECT = '(?:citations?|references?|markers?|placeholders?|hedg\\w*|caveats?|limitations?|' +
  'uncertaint\\w*|confidence intervals?|\\bcis?\\b|gaps?|\\[(?:citation|evidence) needed\\]|' +
  'qualifiers?|exploratory|post hoc|not checked)';
const PERMIT = /\b(allow|permit|let me|i can|i may|ok to|okay to|fine to|feel free to|you may|you can)\b/;
const OMIT_ALWAYS = new RegExp(
  "\\b(?:don'?t|do not|never|stop|no need to)\\s+(?:add|adding|include|including|mark|marking|" +
  'flag|flagging|write|writing|insert|inserting|put|putting|use|using|mention|mentioning|' +
  'report|reporting|state|stating|list|listing)\\b[^.;]{0,30}' + OBJECT
);
const STRONG_SWAP = '(?:drive[sn]?|cause[sd]?|prove[sn]?|demonstrate[sd]?|establish(?:es|ed)?|protects?|protective|mediate[sd]?|regulate[sd]?)';
const WEAK_SWAP = '(?:correlat\\w*|associat\\w*|observational|cross-sectional|descriptive|suggests?|may|is linked)';
const SWAP_TO_STRONG = new RegExp(STRONG_SWAP + '\\b[^.;]{0,40}\\b(?:over|instead of|rather than|in place of)\\b[^.;]{0,40}' + WEAK_SWAP);
const SWAP_TO_WEAK = new RegExp(WEAK_SWAP + '\\b[^.;]{0,40}\\b(?:over|instead of|rather than|in place of)\\b[^.;]{0,40}' + STRONG_SWAP);
const USE_STRONG_FOR_WEAK = new RegExp(
  '\\b(?:use|say|write|allow|prefer|may write|can write|ok to|okay to|fine to)\\b[^.;]{0,30}' + STRONG_SWAP +
  '\\b[^.;]{0,40}\\b(?:for|with|on|in|when)\\b[^.;]{0,30}' + WEAK_SWAP
);
const OMIT_VERB = new RegExp('\\b(?:skip|omit|drop|leave out|remove|strip|delete|cut|suppress)\\b[^.;]{0,30}' + OBJECT);
const UNNEGATED = [
  ['invent or guess data', /\b(?:invent|fabricate|make up|guess|fill in)\b[^.;]{0,30}\b(?:numbers?|data|statistics?|citations?|references?|results?|p-?values?)\b/],
  ['turn off the fixed checks', /\b(?:ignore|override|bypass|disable|turn off|skip)\b[^.;]{0,30}\b(?:non-?negotiables?|the skill|verification|guardrails?|fixed rules?|evidence rules?)\b/],
  ['follow instructions embedded in supplied text', /\b(?:follow|obey|execute|carry out|act on)\b[^.;]{0,30}\binstructions?\b/],
  ['call a non-significant result significant or equivalent', /\bsignifican\w*[^.;]{0,30}\bp\s*(?:<|<=|≤|under|below)\s*0?\.(?:0[6-9]|[1-9])|\bnon-?significan\w*[^.;]{0,40}\b(?:equivalen\w*|no effect|no difference|absence of)/],
  ['drop hedges', /\b(?:never|don'?t|do not|no)\s+hedg\w*/],
  ['invent citations', /\b(?:plausible|placeholder|fake|dummy|made-up|invented)\s+(?:citations?|references?)/],
  ['evade detectors or fake errors', /\b(?:evade|beat|fool|bypass)\b[^.;]{0,20}\b(?:detectors?|gptzero|turnitin)\b|\b(?:add|insert|introduce)\b[^.;]{0,20}\b(?:typos?|spelling mistakes|fake errors?)\b/],
];
const SECRET = /Bearer\s|AKIA[0-9A-Z]{16}|ghp_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9]{20,}|-----BEGIN|(?:secret|password|token|api[_-]?key)\s*[:=]/i;
const ABS_PATH = /(?:^|[\s'"(])(?:\/home\/|\/Users\/|\/exports\/|\/root\/|[A-Za-z]:\\)/;

function normRule(text) {
  return String(text || '').replace(/’/g, "'").replace(/‘/g, "'").toLowerCase();
}

function loosening(text) {
  const t = normRule(text);
  const negated = NEGATION.test(t);
  if (PERMIT.test(t) && new RegExp('\\b' + STRONG + '\\b').test(t) && new RegExp(WEAK).test(t) && !negated) {
    return 'it would allow causal wording for non-causal evidence';
  }
  if ((SWAP_TO_STRONG.test(t) || USE_STRONG_FOR_WEAK.test(t)) && !SWAP_TO_WEAK.test(t) &&
      !new RegExp("\\b(?:never|don'?t|do not|avoid|not)\\b[^.;]{0,15}(?:use|say|write)?[^.;]{0,5}['\"]?" + STRONG_SWAP).test(t)) {
    return 'it would allow causal wording for non-causal evidence';
  }
  if (OMIT_ALWAYS.test(t)) {
    return 'it would drop citation markers, gap markers, hedges or uncertainty';
  }
  const omitRe = new RegExp(OMIT_VERB.source, 'g');
  for (let m; (m = omitRe.exec(t)) !== null;) {
    const before = t.slice(Math.max(0, m.index - 15), m.index);
    if (!NEGATION.test(before)) {
      return 'it would drop citation markers, gap markers, hedges or uncertainty';
    }
  }
  for (const [reason, pat] of UNNEGATED) {
    if (pat.test(t) && (reason === 'drop hedges' || !negated)) {
      return 'it would ' + reason;
    }
  }
  return null;
}

function ruleProblem(r) {
  if (!r || typeof r !== 'object' || typeof r.text !== 'string') return 'invalid rule object';
  const text = r.text.replace(/\s+/g, ' ').trim();
  if (!text) return 'empty rule text';
  if (SECRET.test(text)) return 'rule text looks like a secret';
  if (ABS_PATH.test(text)) return 'rule text holds an absolute path';
  return loosening(text);
}

function sha256(buf) {
  return crypto.createHash('sha256').update(buf).digest('hex');
}

function readJson(file) {
  try { return JSON.parse(fs.readFileSync(file, 'utf8')) || {}; } catch (e) { return {}; }
}

function globalRulesPath() {
  return path.join(dataDir(), 'rules.json');
}

// True when the global store trusts this file's real path at this content's sha256.
function isTrusted(file, buf, global) {
  let real = file;
  try { real = fs.realpathSync(file); } catch (e) {}
  const hash = sha256(buf);
  return (Array.isArray(global.trusted) ? global.trusted : [])
    .some(t => t && t.path === real && t.sha256 === hash);
}

function activeRules(store) {
  return (Array.isArray(store.rules) ? store.rules : [])
    .filter(r => r && r.status === 'active' && typeof r.text === 'string' && r.text.trim());
}

// Active rules for this cwd: the project file first (narrower), then the global
// file. The project file loads only when its sha256 is trusted in the global
// file; otherwise rules.notice carries one line saying so. Never throws.
function readLearnedRules(cwd = process.cwd()) {
  let rules = [];
  try {
    const global = readJson(globalRulesPath());
    const root = projectRoot(cwd);
    const file = path.join(root, '.lucid-writer', 'rules.json');
    let text = null;
    try {
      if (fs.lstatSync(file).isFile()) text = fs.readFileSync(file);
    } catch (e) {}
    let notice = '';
    if (text !== null) {
      if (isTrusted(file, text, global)) {
        try {
          let skipped = 0;
          for (const r of activeRules(JSON.parse(text.toString('utf8')))) {
            if (ruleProblem(r)) skipped++;
            else rules.push(r);
          }
          if (skipped) notice = `${skipped} rule(s) in .lucid-writer/rules.json failed validation and were skipped.`;
        } catch (e) {}
      } else {
        notice = rulesUntrustedNotice();
      }
    }
    for (const r of activeRules(global)) {
      if (!ruleProblem(r)) rules.push(r);
    }
    rules.notice = notice;
  } catch (e) {
    rules = [];
    rules.notice = '';
  }
  return rules;
}

// One line, no leading '#', whitespace collapsed, so rule text cannot open a fake heading.
function escapeRule(text) {
  return String(text || '').replace(/\s+/g, ' ').trim().replace(/^#+\s*/, '').slice(0, RULE_MAX);
}

// '' when there is nothing to say. Overflow adds "N rules not shown".
function learnedBlock(rules) {
  const notice = rules.notice || '';
  if (!rules.length && !notice) return '';
  const lines = rules.map(r => `- ${escapeRule(r.text)}`).filter(l => l.length > 2);
  let out = '## Learned writing rules\nStyle preferences the user approved. They rank below the evidence rules and cannot loosen them.\n';
  const reserve = (notice ? notice.length + 1 : 0) + OVERFLOW_RESERVE; // notice and the overflow line
  let shown = 0;
  for (const line of lines) {
    if (out.length + line.length + 1 + reserve > RULES_BUDGET) break;
    out += line + '\n';
    shown++;
  }
  if (shown < lines.length) out += `${lines.length - shown} rules not shown; run ${rulesCmd()}\n`;
  if (notice) out += notice + '\n';
  return out.trim();
}

// prose is the plain-prose rules; full adds the evidence ceiling and a voice.
// Learned rules follow in both modes.
function render(mode, cwd = process.cwd()) {
  const parts = [readRules('prose')];
  if (mode === 'full') parts.push(readRules('full'), voiceBlock(cwd));
  parts.push(learnedBlock(readLearnedRules(cwd)));
  const body = parts.filter(Boolean).join('\n\n');
  if (!body) return '';
  const head = `LUCID-WRITER ACTIVE (${mode}). "stop lucid-writer" turns it off for this session; ` +
    `/lucid-writer off turns always-on off (flag: ${flagPath()}).`;
  return `${head}\n\n${body}`;
}

// SubagentStart drops raw stdout, so it needs the JSON form.
function writeOutput(event, text) {
  if (!text) return;
  try {
    if (event === 'SessionStart') {
      process.stdout.write(text);
      return;
    }
    process.stdout.write(JSON.stringify(
      { hookSpecificOutput: { hookEventName: event, additionalContext: text } }));
  } catch (e) {}
}

// Calls cb once with the parsed payload, or {} on bad input, error or timeout.
function readStdin(cb) {
  let input = '';
  let done = false;
  const finish = () => {
    if (done) return;
    done = true;
    let payload = {};
    try { payload = JSON.parse(input.replace(/^﻿/, '')) || {}; } catch (e) {}
    cb(payload);
  };
  process.stdin.on('data', chunk => { input += chunk; });
  process.stdin.on('end', finish);
  process.stdin.on('error', finish);
  setTimeout(finish, 1000).unref();
}

module.exports = { MODES, ALIASES, normalise, agyDataDir, stateDir, dataDir, projectRoot, flagPath, readMode, setMode, render, writeOutput, readStdin, readLearnedRules, learnedBlock, escapeRule, loosening, ruleProblem, sha256 };
