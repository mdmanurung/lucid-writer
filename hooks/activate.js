// SessionStart and SubagentStart: inject the ruleset when always-on is set.
// The event name comes from argv because SubagentStart needs the JSON form.
const { readMode, render, writeOutput, readStdin } = require('./lib');

readStdin(payload => {
  try {
    const mode = readMode();
    const cwd = (typeof payload.cwd === 'string' && payload.cwd.trim()) ? payload.cwd.trim() : process.cwd();
    if (mode !== 'off') writeOutput(process.argv[2] || 'SessionStart', render(mode, cwd));
  } catch (e) {}
  process.exit(0);
});
