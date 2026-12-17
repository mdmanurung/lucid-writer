// Antigravity hook entrypoint: SessionStart (`session`) and PreInvocation (`prompt`).
// Emits strict protojson on stdout ({} when silent).
const fs = require('fs');
const path = require('path');
const { readMode, render, readStdin, sha256 } = require('./lib');
const { handlePrompt } = require('./prompt');

function writeAgyOutput(text) {
  try {
    if (!text) {
      process.stdout.write('{}');
      return;
    }
    process.stdout.write(JSON.stringify({
      injectSteps: [{ systemMessage: { systemMessage: text } }],
    }));
  } catch (e) {
    // stdout closed at hook exit must not surface as a hook failure
  }
}

function workspaceCwd(payload) {
  if (typeof payload.cwd === 'string' && payload.cwd.trim()) return payload.cwd.trim();
  if (Array.isArray(payload.workspacePaths) && typeof payload.workspacePaths[0] === 'string' && payload.workspacePaths[0].trim()) {
    return payload.workspacePaths[0].trim();
  }
  return process.cwd();
}

function extractUserPrompt(payload) {
  const raw = String(payload.lastUserInput ?? payload.prompt ?? '');
  if (/^\s*\[plan review\]/.test(raw)) return '';
  const match = raw.match(/<USER_REQUEST>\s*([\s\S]*?)\s*<\/USER_REQUEST>/);
  return (match ? match[1] : raw).trim();
}

function lastUserStepKey(transcriptPath, promptText) {
  if (transcriptPath) {
    try {
      const fd = fs.openSync(transcriptPath, 'r');
      try {
        const size = fs.fstatSync(fd).size;
        const length = Math.min(size, 64 * 1024);
        const buf = Buffer.alloc(length);
        fs.readSync(fd, buf, 0, length, size - length);
        const lines = buf.toString('utf8').split('\n');
        for (let i = lines.length - 1; i >= 0; i--) {
          let entry;
          try { entry = JSON.parse(lines[i]); } catch (e) { continue; }
          if (!entry) continue;
          if ((entry.type === 'USER_INPUT' || entry.source === 'USER_EXPLICIT') &&
              typeof entry.content === 'string' && !/^\s*\[plan review\]/.test(entry.content)) {
            return `step:${entry.step_index ?? i}`;
          }
        }
      } finally {
        fs.closeSync(fd);
      }
    } catch (e) {}
  }
  return `prompt:${sha256(Buffer.from(promptText || ''))}`;
}

function alreadyNudgedThisTurn(payload, promptText, transcriptPath) {
  const artDir = typeof payload.artifactDirectoryPath === 'string' ? payload.artifactDirectoryPath.trim() : '';
  const convId = typeof payload.conversationId === 'string' ? payload.conversationId.trim() : '';
  if (!artDir || !convId) return false;
  const key = lastUserStepKey(transcriptPath, promptText);
  const stateFile = path.join(artDir, 'scratch', '.lucid-writer-hook.json');
  try {
    const prev = JSON.parse(fs.readFileSync(stateFile, 'utf8'));
    if (prev && prev.conversationId === convId && prev.key === key) return true;
  } catch (e) {}
  try {
    fs.mkdirSync(path.dirname(stateFile), { recursive: true });
    fs.writeFileSync(stateFile, JSON.stringify({ conversationId: convId, key }));
  } catch (e) {}
  return false;
}

const mode = process.argv[2];

readStdin(payload => {
  let out = '';
  try {
    if (mode === 'session') {
      const m = readMode();
      if (m !== 'off') out = render(m, workspaceCwd(payload));
    } else if (mode === 'prompt') {
      // PreInvocation fires before every model call; gate turn-level commands and nudges on invocationNum === 0.
      if ((payload.invocationNum || 0) === 0) {
        const promptText = extractUserPrompt(payload);
        const transcriptPath = payload.transcriptPath || payload.transcript_path || '';
        out = handlePrompt({ prompt: promptText, transcriptPath });
        if (out && out.includes('/lucid-writer:learn') && alreadyNudgedThisTurn(payload, promptText, transcriptPath)) {
          out = '';
        }
      }
    }
  } catch (e) {
    // fail open
  }
  writeAgyOutput(out);
  process.exit(0);
});
