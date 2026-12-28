import { spawn } from 'node:child_process';
import process from 'node:process';

const isWin = process.platform === 'win32';
const npmBin = isWin ? 'npm.cmd' : 'npm';

const children = [];
let shuttingDown = false;

function shutdown(code = 0) {
  if (shuttingDown) return;
  shuttingDown = true;
  for (const child of children) {
    if (!child.killed && child.exitCode === null) {
      if (isWin && child.pid) {
        spawn('taskkill', ['/pid', String(child.pid), '/T', '/F'], { stdio: 'ignore' });
      } else {
        child.kill('SIGTERM');
      }
    }
  }
  setTimeout(() => process.exit(code), 300);
}

function start(name, cmd, args, options = {}) {
  const child = spawn(cmd, args, {
    stdio: 'inherit',
    shell: isWin && cmd.endsWith('.cmd'),
    ...options,
  });
  children.push(child);
  child.on('error', (err) => {
    console.error(`[${name}] Failed to start:`, err.message);
    shutdown(1);
  });
  child.on('exit', (code) => {
    if (!shuttingDown && code !== null && code !== 0) {
      console.error(`[${name}] Exited with code ${code}`);
      shutdown(code);
    }
  });
  return child;
}

console.log('========================================');
console.log('   Starting ARISE AI (Backend + HUD)    ');
console.log('   Frontend: http://localhost:5173      ');
console.log('   Backend:  http://127.0.0.1:8000      ');
console.log('========================================');

start('backend', 'python', [
  '-m',
  'uvicorn',
  'backend.main:app',
  '--host',
  '127.0.0.1',
  '--port',
  '8000',
]);
start('frontend', npmBin, ['--prefix', 'frontend', 'run', 'dev']);

process.on('SIGINT', () => shutdown(0));
process.on('SIGTERM', () => shutdown(0));
