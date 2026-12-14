#!/usr/bin/env node
const path = require('path');
const fs = require('fs');
const net = require('net');
const { spawn } = require('child_process');

const PROJECT_ROOT = path.resolve(__dirname, '..');
const DATA_DIR = path.join(PROJECT_ROOT, 'data', 'db');
const PID_FILE = path.join(PROJECT_ROOT, 'data', 'embedded-db.pid');
const LOG_FILE = path.join(PROJECT_ROOT, 'data', 'embedded-db.log');
function readEnvPort() {
  if (process.env.DB_PORT) return parseInt(process.env.DB_PORT, 10);
  try {
    const m = fs.readFileSync(path.join(PROJECT_ROOT, '.env'), 'utf8').match(/^\s*DB_PORT\s*=\s*(\d+)/m);
    if (m) return parseInt(m[1], 10);
  } catch (e) {}
  return 5433;
}
const PORT = readEnvPort();
const DB_USER = 'postgres';
const DB_PASS = 'postgres';
const DB_NAME = 'evolution_db';

function isPortOpen(port, host = '127.0.0.1') {
  return new Promise((resolve) => {
    const socket = new net.Socket();
    socket.setTimeout(1000);
    socket.once('connect', () => {
      socket.destroy();
      resolve(true);
    });
    socket.once('timeout', () => {
      socket.destroy();
      resolve(false);
    });
    socket.once('error', () => {
      resolve(false);
    });
    socket.connect(port, host);
  });
}

function getPid() {
  if (fs.existsSync(PID_FILE)) {
    try {
      const pid = parseInt(fs.readFileSync(PID_FILE, 'utf8').trim(), 10);
      if (!isNaN(pid) && pid > 0) {
        process.kill(pid, 0);
        return pid;
      }
    } catch (e) {
      try { fs.unlinkSync(PID_FILE); } catch (_) {}
    }
  }
  return null;
}

async function runDaemon() {
  const EmbeddedPostgres = require('embedded-postgres').default;
  const { gracefulExit } = require('exit-hook');

  fs.mkdirSync(path.dirname(PID_FILE), { recursive: true });
  fs.writeFileSync(PID_FILE, String(process.pid));

  const pg = new EmbeddedPostgres({
    databaseDir: DATA_DIR,
    port: PORT,
    user: DB_USER,
    password: DB_PASS,
    persistent: true,
    postgresFlags: ['-h', '127.0.0.1', '-c', 'dynamic_shared_memory_type=mmap'],
    onLog: (msg) => {
      fs.appendFileSync(LOG_FILE, `[${new Date().toISOString()}] ${msg}\n`);
    },
    onError: (err) => {
      fs.appendFileSync(LOG_FILE, `[${new Date().toISOString()}] [ERROR] ${err && err.stack || err}\n`);
    }
  });

  if (!fs.existsSync(path.join(DATA_DIR, 'PG_VERSION'))) {
    await pg.initialise();
  }

  await pg.start();

  try {
    await pg.createDatabase(DB_NAME);
  } catch (err) {
    if (!err.message || !err.message.includes('already exists')) {
      fs.appendFileSync(LOG_FILE, `[${new Date().toISOString()}] Warning creating DB: ${err.message}\n`);
    }
  }

  let shuttingDown = false;
  const cleanup = async () => {
    if (shuttingDown) return;
    shuttingDown = true;
    try {
      await pg.stop();
    } catch (e) {}
    try {
      if (fs.existsSync(PID_FILE)) fs.unlinkSync(PID_FILE);
    } catch (e) {}
    gracefulExit(0);
  };

  process.on('SIGTERM', cleanup);
  process.on('SIGINT', cleanup);

  setInterval(() => {}, 60000);
}

async function start() {
  const existingPid = getPid();
  if (existingPid) {
    const open = await isPortOpen(PORT);
    if (open) {
      console.log(`Embedded Postgres already running (PID: ${existingPid}) on port ${PORT}`);
      process.exit(0);
    }
  }

  fs.mkdirSync(path.dirname(PID_FILE), { recursive: true });
  const logFd = fs.openSync(LOG_FILE, 'a');
  const child = spawn(process.execPath, [__filename, '__run_daemon'], {
    detached: true,
    stdio: ['ignore', logFd, logFd],
    cwd: PROJECT_ROOT
  });
  child.unref();

  const startTime = Date.now();
  while (Date.now() - startTime < 15000) {
    await new Promise((r) => setTimeout(r, 300));
    const open = await isPortOpen(PORT);
    if (open) {
      console.log(`Embedded Postgres started successfully on port ${PORT} (PID: ${child.pid})`);
      process.exit(0);
    }
  }

  console.error('Timed out waiting for Embedded Postgres to start. Check ' + LOG_FILE);
  process.exit(1);
}

async function stop() {
  const pid = getPid();
  if (!pid) {
    const open = await isPortOpen(PORT);
    if (!open) {
      console.log('Embedded Postgres is not running.');
      process.exit(0);
    }
    console.warn(`Port ${PORT} is open but PID file not found.`);
    process.exit(0);
  }

  console.log(`Stopping Embedded Postgres (PID: ${pid})...`);
  try {
    process.kill(pid, 'SIGTERM');
  } catch (e) {}

  const startTime = Date.now();
  while (Date.now() - startTime < 10000) {
    await new Promise((r) => setTimeout(r, 200));
    try {
      process.kill(pid, 0);
    } catch (e) {
      if (fs.existsSync(PID_FILE)) {
        try { fs.unlinkSync(PID_FILE); } catch (_) {}
      }
      console.log('Embedded Postgres stopped successfully.');
      process.exit(0);
    }
  }

  try {
    process.kill(pid, 'SIGKILL');
  } catch (e) {}
  if (fs.existsSync(PID_FILE)) {
    try { fs.unlinkSync(PID_FILE); } catch (_) {}
  }
  console.log('Embedded Postgres killed.');
  process.exit(0);
}

async function status() {
  const pid = getPid();
  const open = await isPortOpen(PORT);
  if (pid && open) {
    console.log(`Embedded Postgres is RUNNING (PID: ${pid}, Port: ${PORT})`);
    process.exit(0);
  } else if (open) {
    console.log(`Port ${PORT} is open, but PID file is not present.`);
    process.exit(0);
  } else {
    console.log('Embedded Postgres is STOPPED');
    process.exit(1);
  }
}

async function main() {
  const command = process.argv[2];
  if (command === '__run_daemon') {
    await runDaemon();
  } else if (command === 'start') {
    await start();
  } else if (command === 'stop') {
    await stop();
  } else if (command === 'status') {
    await status();
  } else {
    console.log('Usage: node scripts/embedded-db.js {start|stop|status}');
    process.exit(1);
  }
}

main().catch((err) => {
  console.error(err);
  process.exit(1);
});
