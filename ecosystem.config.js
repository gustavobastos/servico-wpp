const path = require('path');
const fs = require('fs');

// Simple native dotenv parser to avoid dependency resolution issues
function loadDotEnv(filePath) {
  if (!fs.existsSync(filePath)) return {};
  const content = fs.readFileSync(filePath, 'utf8');
  const env = {};
  for (const line of content.split('\n')) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const eqIdx = trimmed.indexOf('=');
    if (eqIdx !== -1) {
      const key = trimmed.substring(0, eqIdx).trim();
      let val = trimmed.substring(eqIdx + 1).trim();
      if ((val.startsWith('"') && val.endsWith('"')) || (val.startsWith("'") && val.endsWith("'"))) {
        val = val.slice(1, -1);
      }
      env[key] = val;
    }
  }
  return env;
}

const envVars = loadDotEnv(path.join(__dirname, '.env'));
// Ports are configured in .env (section "PORTS")
const SERVER_PORT = envVars.SERVER_PORT || '28080';
const DB_PORT = envVars.DB_PORT || '5433';

module.exports = {
  apps: [
    {
      name: 'evolution-db',
      script: './scripts/embedded-db.js',
      args: '__run_daemon',
      cwd: __dirname,
      autorestart: true,
      restart_delay: 2000,
      max_restarts: 10,
      error_file: './logs/db-error.log',
      out_file: './logs/db-out.log',
      time: true
    },
    {
      name: 'evolution-api',
      script: './dist/main.js',
      cwd: path.join(__dirname, 'evolution-api'),
      autorestart: true,
      restart_delay: 3000,
      max_restarts: 10,
      env: {
        ...process.env,
        ...envVars,
        SERVER_HOST: '127.0.0.1',
        SERVER_PORT: SERVER_PORT,
        SERVER_URL: `http://127.0.0.1:${SERVER_PORT}`,
        CORS_ORIGIN: `http://127.0.0.1:${SERVER_PORT},http://localhost:${SERVER_PORT}`,
        DATABASE_CONNECTION_URI: `postgresql://postgres:postgres@127.0.0.1:${DB_PORT}/evolution_db`,
        NODE_ENV: 'production'
      },
      error_file: '../logs/api-error.log',
      out_file: '../logs/api-out.log',
      time: true
    },
    {
      name: 'whatsapp-consumer',
      script: 'python3',
      args: './client/rabbitmq_consumer.py',
      cwd: __dirname,
      autorestart: true,
      restart_delay: 3000,
      max_restarts: 10,
      env: {
        ...process.env,
        ...envVars,
        PYTHONUNBUFFERED: '1'
      },
      error_file: './logs/consumer-error.log',
      out_file: './logs/consumer-out.log',
      time: true
    },
    {
      name: 'whatsapp-webhook',
      script: 'python3',
      args: './client/webhook_server.py',
      cwd: __dirname,
      autorestart: true,
      restart_delay: 3000,
      max_restarts: 10,
      env: {
        ...process.env,
        ...envVars,
        PYTHONUNBUFFERED: '1'
      },
      error_file: './logs/webhook-error.log',
      out_file: './logs/webhook-out.log',
      time: true
    },
    {
      name: 'whatsapp-health',
      script: 'python3',
      args: './scripts/health_check.py --loop',
      cwd: __dirname,
      autorestart: true,
      restart_delay: 5000,
      max_restarts: 10,
      env: {
        ...process.env,
        ...envVars,
        PYTHONUNBUFFERED: '1'
      },
      error_file: './logs/health-error.log',
      out_file: './logs/health-out.log',
      time: true
    }
  ]
};
