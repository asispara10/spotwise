import { spawn, type ChildProcess } from 'node:child_process';
import fs from 'node:fs';
import http from 'node:http';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import express, { type Request, type Response } from 'express';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);

const PORT = 3000;
const PYTHON_PORT = Number(process.env.SPOTWISE_PY_PORT || 18000);
const IS_PROD = process.env.NODE_ENV === 'production';

let pythonProc: ChildProcess | null = null;
let pythonReady = false;
let shuttingDown = false;

function checkPythonHealth(): Promise<boolean> {
  return new Promise((resolve) => {
    const req = http.request(
      {
        hostname: '127.0.0.1',
        port: PYTHON_PORT,
        path: '/api/health',
        method: 'GET',
        timeout: 1500,
      },
      (res) => {
        res.resume();
        resolve(res.statusCode === 200);
      }
    );
    req.on('error', () => resolve(false));
    req.on('timeout', () => {
      req.destroy();
      resolve(false);
    });
    req.end();
  });
}

function startPythonBackend(): void {
  if (shuttingDown) return;
  pythonReady = false;
  pythonProc = spawn(
    'python3',
    ['-m', 'backend.app', '--host', '127.0.0.1', '--port', String(PYTHON_PORT)],
    {
      cwd: __dirname,
      env: { ...process.env, PYTHONPATH: __dirname },
      stdio: ['ignore', 'pipe', 'pipe'],
    }
  );

  pythonProc.stdout?.on('data', (chunk: Buffer) => {
    process.stdout.write(chunk.toString());
  });
  pythonProc.stderr?.on('data', (chunk: Buffer) => {
    const text = chunk.toString();
    process.stderr.write(text);
    if (text.includes('Listening on')) {
      pythonReady = true;
    }
  });
  pythonProc.on('exit', (code) => {
    pythonReady = false;
    if (!shuttingDown) {
      console.error(`[SpotWise] Python backend exited with code ${code}; restarting in 1s...`);
      setTimeout(startPythonBackend, 1000);
    }
  });
}

async function ensurePythonReady(timeoutMs = 8000): Promise<boolean> {
  if (pythonReady && (await checkPythonHealth())) return true;
  const deadline = Date.now() + timeoutMs;
  while (Date.now() < deadline) {
    if (await checkPythonHealth()) {
      pythonReady = true;
      return true;
    }
    await new Promise((resolve) => setTimeout(resolve, 150));
  }
  return false;
}

async function readRawBody(req: Request): Promise<Buffer | undefined> {
  if (req.method === 'GET' || req.method === 'HEAD') return undefined;
  const chunks: Buffer[] = [];
  for await (const chunk of req) {
    chunks.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk));
  }
  return chunks.length > 0 ? Buffer.concat(chunks) : undefined;
}

async function proxyToPython(req: Request, res: Response): Promise<void> {
  const ready = await ensurePythonReady(8000);
  if (!ready) {
    res.status(503).json({ error: 'Python analysis service is starting up, please retry.' });
    return;
  }

  let body: Buffer | undefined;
  try {
    body = await readRawBody(req);
  } catch (err) {
    const message = err instanceof Error ? err.message : 'Failed to read request body';
    res.status(400).json({ error: message });
    return;
  }

  const headers: Record<string, string | number> = {};
  if (req.headers['content-type']) {
    headers['content-type'] = String(req.headers['content-type']);
  }
  if (req.headers.accept) {
    headers.accept = String(req.headers.accept);
  }
  if (body) {
    headers['content-length'] = body.length;
  }

  await new Promise<void>((resolve) => {
    const upstreamReq = http.request(
      {
        hostname: '127.0.0.1',
        port: PYTHON_PORT,
        path: req.originalUrl,
        method: req.method,
        headers,
        timeout: 25000,
      },
      (upstreamRes) => {
        res.status(upstreamRes.statusCode || 502);
        const contentType = upstreamRes.headers['content-type'];
        if (contentType) res.setHeader('Content-Type', contentType);
        const disposition = upstreamRes.headers['content-disposition'];
        if (disposition) res.setHeader('Content-Disposition', disposition);
        res.setHeader('Cache-Control', 'no-store');

        const chunks: Buffer[] = [];
        upstreamRes.on('data', (chunk: Buffer) => chunks.push(chunk));
        upstreamRes.on('end', () => {
          res.send(Buffer.concat(chunks));
          resolve();
        });
      }
    );

    upstreamReq.on('error', (err) => {
      if (!res.headersSent) {
        res.status(502).json({ error: `Python backend error: ${err.message}` });
      }
      resolve();
    });

    upstreamReq.on('timeout', () => {
      upstreamReq.destroy();
      if (!res.headersSent) {
        res.status(504).json({ error: 'Python backend request timed out.' });
      }
      resolve();
    });

    if (body) {
      upstreamReq.write(body);
    }
    upstreamReq.end();
  });
}

async function bootstrap(): Promise<void> {
  // Spawn Python backend without blocking port 3000 readiness
  startPythonBackend();

  const app = express();
  app.disable('x-powered-by');

  app.all('/api/*', (req, res) => {
    void proxyToPython(req, res);
  });

  if (!IS_PROD) {
    const { createServer: createViteServer } = await import('vite');
    const vite = await createViteServer({
      server: { middlewareMode: true },
      appType: 'spa',
    });
    app.use(vite.middlewares);
  } else {
    const distDir = path.resolve(__dirname, 'dist');
    app.use(express.static(distDir));
    app.get('*', (_req, res) => {
      const indexFile = path.join(distDir, 'index.html');
      if (fs.existsSync(indexFile)) {
        res.sendFile(indexFile);
      } else {
        res.status(404).send('Build output not found.');
      }
    });
  }

  const server = app.listen(PORT, '0.0.0.0', () => {
    console.log(`[SpotWise] Server running at http://localhost:${PORT} (Python API on :${PYTHON_PORT})`);
  });

  const cleanup = () => {
    shuttingDown = true;
    server.close();
    if (pythonProc && !pythonProc.killed) {
      pythonProc.kill('SIGTERM');
    }
    process.exit(0);
  };

  process.on('SIGINT', cleanup);
  process.on('SIGTERM', cleanup);
}

bootstrap().catch((err) => {
  console.error('[SpotWise] Failed to start server:', err);
  process.exit(1);
});
