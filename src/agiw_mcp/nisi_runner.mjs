// Copyright 2026 Louis Calata
// SPDX-License-Identifier: Apache-2.0
// agiw-mcp host for exactly one Nisi v0.3.3 workflow run.
//
// agiw-mcp copies this file and the hash-verified Nisi package into a private
// temporary directory and starts it there with Node's permission model. It reads
// one JSON request on stdin and writes progress records and a final result as
// line-delimited JSON on stdout. Candidate code
// is parsed by fixed checkers (node --check, Python's compile, JSON.parse) and
// is never executed. The only network destinations are the configured loopback
// chat endpoints (author, and the reviewer's if it differs), enforced here and
// by Nisi's local-chat adapter.
import { createHash } from 'node:crypto';
import { spawnSync } from 'node:child_process';
import { request as httpRequest } from 'node:http';
import { fileURLToPath } from 'node:url';
import { runWorkflow } from './nisi/package/workflow/engine.mjs';
import { createLocalChatAuthorAdapter, createLocalChatReviewerAdapter } from './nisi/package/adapters/local-chat.mjs';

const MAX_INPUT_BYTES = 8 * 1024 * 1024;
const MAX_RESPONSE_BYTES = 8 * 1024 * 1024;
const MESSAGE_LIMIT = 400;
const WORK_DIR = fileURLToPath(new URL('.', import.meta.url));
// The checker child gets this process's sandbox explicitly: Node versions differ in what they pass on.
const CHILD_SANDBOX = process.execArgv.filter(arg => /^--(?:experimental-permission|permission|allow-fs-read=|allow-fs-write=)/u.test(arg));
const PYTHON_CHECK = [
  'import sys',
  'source = sys.stdin.buffer.read()',
  'try:',
  '    compile(source, "<candidate>", "exec")',
  'except SyntaxError as error:',
  '    sys.stdout.buffer.write(("%s (line %s)" % (error.msg, error.lineno)).encode("utf-8", "replace"))',
  '    sys.exit(1)',
  'except (ValueError, MemoryError, RecursionError) as error:',
  '    sys.stdout.buffer.write(type(error).__name__.encode("utf-8"))',
  '    sys.exit(1)',
].join('\n');

const fail = code => { const error = new Error(code); error.code = code; throw error; };
const clip = text => (text.length > MESSAGE_LIMIT ? `${text.slice(0, MESSAGE_LIMIT)}...` : text);

async function readRequest() {
  const chunks = [];
  let total = 0;
  for await (const chunk of process.stdin) {
    total += chunk.length;
    if (total > MAX_INPUT_BYTES) fail('REQUEST_TOO_LARGE');
    chunks.push(chunk);
  }
  let request;
  try { request = JSON.parse(Buffer.concat(chunks).toString('utf8')); } catch { fail('REQUEST_INVALID'); }
  if (!request || typeof request !== 'object' || request.schema !== 1) fail('REQUEST_INVALID');
  return request;
}

function extension(path) {
  const base = path.split('/').pop();
  const dot = base.lastIndexOf('.');
  return dot > 0 ? base.slice(dot + 1).toLowerCase() : '';
}

// The source goes to `node --check` on stdin, never as a file path. The child inherits the permission
// model, and checking a path makes Node resolve every parent folder (/tmp, /var), which the model refuses.
function nodeCheck(path, content, inputType, timeout) {
  const result = spawnSync(process.execPath, [...CHILD_SANDBOX, `--input-type=${inputType}`, '--check'], {
    cwd: WORK_DIR, env: process.env, timeout, input: content, stdio: ['pipe', 'ignore', 'pipe'], maxBuffer: 65536,
  });
  if (result.error || result.signal || result.status === null) return { status: 'UNAVAILABLE' };
  if (result.status === 0) return { status: 'PASS' };
  const rows = String(result.stderr ?? '').split('\n');
  const line = rows.map(row => /^\[stdin\]:(\d+)\s*$/u.exec(row)?.[1]).find(Boolean);
  const reason = rows.find(row => /^[A-Za-z]*Error\b/u.test(row)) ?? 'SyntaxError';
  return { status: 'FAIL', message: clip(`${path}${line ? `:${line}` : ''}: ${reason.split('[stdin]').join(path)}`) };
}

function syntaxCheck(path, content, request) {
  const ext = extension(path);
  const timeout = request.checkTimeoutMs;
  if (ext === 'json') {
    try { JSON.parse(content); return { status: 'PASS' }; }
    catch (error) { return { status: 'FAIL', message: clip(`${path}: ${error.message}`) }; }
  }
  if (ext === 'mjs') return nodeCheck(path, content, 'module', timeout);
  if (ext === 'cjs') return nodeCheck(path, content, 'commonjs', timeout);
  if (ext === 'js') {
    const asScript = nodeCheck(path, content, 'commonjs', timeout);
    if (asScript.status !== 'FAIL') return asScript;
    const asModule = nodeCheck(path, content, 'module', timeout);
    return asModule.status === 'FAIL' ? asScript : asModule;
  }
  if (ext === 'py') {
    if (typeof request.python !== 'string' || request.python === '') return { status: 'NOT_SUPPORTED' };
    const result = spawnSync(request.python, ['-I', '-S', '-B', '-c', PYTHON_CHECK], {
      cwd: WORK_DIR, env: process.env, input: content, timeout, stdio: ['pipe', 'pipe', 'ignore'], maxBuffer: 65536,
    });
    if (result.error || result.signal || result.status === null) return { status: 'UNAVAILABLE' };
    if (result.status === 0) return { status: 'PASS' };
    if (result.status === 1) return { status: 'FAIL', message: clip(`${path}: ${String(result.stdout ?? '')}`) };
    return { status: 'UNAVAILABLE' };
  }
  return { status: 'NOT_SUPPORTED' };
}

// Adds reasoning_effort when configured and refuses reasoning-only answers without promoting hidden
// reasoning to content. Inspect the same capped stream Nisi reads; do not clone or eagerly buffer it.
// Preserve Nisi's adapter hash and report the hash of the final body passed to fetch.
function withReasoningEffort(effort, onReasoningOnly, wireHashes) {
  const configured = effort !== null && effort !== undefined;
  if (configured && !['none', 'low', 'medium', 'high'].includes(effort)) fail('REQUEST_INVALID');
  return async (url, init) => {
    const adapterHash = sha256(init.body);
    if (configured) {
      const body = JSON.parse(init.body);
      init = { ...init, body: JSON.stringify({ ...body, reasoning_effort: effort }) };
    }
    wireHashes.set(adapterHash, sha256(init.body));
    const response = await modelFetch(url, init);
    if (!response.ok || !response.body?.getReader) return response;
    const chunks = [];
    let total = 0;
    const inspected = response.body.pipeThrough(new TransformStream({
      transform(chunk, controller) {
        total += chunk.byteLength;
        if (total <= MAX_RESPONSE_BYTES) chunks.push(chunk);
        else chunks.length = 0;
        controller.enqueue(chunk);
      },
      flush() {
        if (total > MAX_RESPONSE_BYTES) return; // Nisi owns the oversized-response refusal.
        let envelope;
        try {
          envelope = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(Buffer.concat(chunks)));
        } catch { return; } // Leave malformed JSON and UTF-8 to Nisi's strict parser.
        const message = envelope?.choices?.[0]?.message;
        if ((message?.content == null || (typeof message.content === 'string' && message.content.trim() === ''))
            && typeof message?.reasoning_content === 'string' && message.reasoning_content.trim() !== '') {
          onReasoningOnly();
          fail('MODEL_ANSWER_IN_REASONING');
        }
      },
    }));
    return new Response(inspected, { status: response.status, statusText: response.statusText, headers: response.headers });
  };
}

// URL parsing canonicalizes other spellings (decimal, hex, octal or short IPv4, a trailing dot,
// long IPv6 forms, empty userinfo) to a loopback literal and keeps an empty ? or #. Match the raw
// string to exactly what configuration accepts before Nisi parses it.
const LOOPBACK_ENDPOINT = /^[Hh][Tt][Tt][Pp]:\/\/(?:127\.0\.0\.1|\[::1\])(?::([0-9]*))?\/[^?#\\\u0000-\u0020]*$/u;
// Configuration admits ports 1-65535, zero-padded or not, and an absent or empty port (the default).
// URL parsing keeps port 0, so the digits are checked here too.
const admittedPort = digits => {
  if (digits === undefined || digits === '') return true;
  const significant = digits.replace(/^0+/u, '');
  if (significant.length === 0 || significant.length > 5) return false;
  const port = Number(significant);
  return port >= 1 && port <= 65535;
};
const requireLoopbackEndpoint = value => {
  if (typeof value !== 'string') return;
  const match = LOOPBACK_ENDPOINT.exec(value);
  if (!match || !admittedPort(match[1])) fail('LOCAL_CHAT_DESTINATION_REFUSED');
};

function buildAdapters(request, onReasoningOnly, wireHashes) {
  requireLoopbackEndpoint(request.endpoint);
  const base = { destination: 'LOOPBACK_HTTP', endpoint: request.endpoint, timeoutMs: request.deadlineMs,
    maxOutputTokens: request.maxOutputTokens, maxRequestBytes: 8 * 1024 * 1024, maxResponseBytes: MAX_RESPONSE_BYTES };
  const innerAuthor = createLocalChatAuthorAdapter({ ...base, model: request.authorModel, id: 'agiw.author',
    fetch: withReasoningEffort(request.reasoningEffort, () => onReasoningOnly('author'), wireHashes) });
  // reviewerEndpoint lets the reviewer use a separate loopback server; it falls back to the author's endpoint.
  const reviewerEndpoint = typeof request.reviewerEndpoint === 'string' && request.reviewerEndpoint
    ? request.reviewerEndpoint : request.endpoint;
  requireLoopbackEndpoint(reviewerEndpoint);
  const reviewer = createLocalChatReviewerAdapter({ ...base, endpoint: reviewerEndpoint, model: request.reviewerModel, id: 'agiw.reviewer',
    fetch: withReasoningEffort(request.reasoningEffort, () => onReasoningOnly('reviewer'), wireHashes) });
  // Nisi's task record has a fixed schema, so the request text and current file
  // contents travel to the models as extra fields on the prompt's task object.
  const context = Object.freeze({ request: request.taskText, currentFiles: request.files });
  const withContext = payload => ({ ...payload, task: { ...payload.task, ...context } });
  const author = Object.freeze({
    id: innerAuthor.id,
    draft: payload => innerAuthor.draft(withContext(payload)),
    repair: payload => innerAuthor.repair(withContext(payload)),
  });
  const reviewerWithContext = Object.freeze({ id: reviewer.id, review: payload => reviewer.review(withContext(payload)) });
  return { author, innerAuthor, reviewer, reviewerWithContext };
}

const sha256 = value => createHash('sha256').update(value).digest('hex');

// Node's global fetch is undici, whose headersTimeout and bodyTimeout are 300_000 ms.
// timeout_seconds may be as long as 1800, so a model call must not inherit that cap.
// Tests set AGIW_MCP_UNDICI_HEADERS_TIMEOUT_MS to a small stand-in for 300_000. This
// transport reads it and does not apply it; the adapter abort signal is the deadline.
function undiciHeadersTimeoutMs() {
  const raw = process.env.AGIW_MCP_UNDICI_HEADERS_TIMEOUT_MS;
  if (raw == null || raw === '') return 300_000;
  if (!/^[0-9]+$/u.test(raw)) fail('REQUEST_INVALID');
  const value = Number(raw);
  if (!Number.isSafeInteger(value) || value < 1 || value > 300_000) fail('REQUEST_INVALID');
  return value;
}

function loopbackFetch(url, init = {}) {
  undiciHeadersTimeoutMs();
  let target;
  try { target = new URL(url); }
  catch { return Promise.reject(Object.assign(new Error('LOCAL_CHAT_ENDPOINT_INVALID'), { code: 'LOCAL_CHAT_ENDPOINT_INVALID' })); }
  const host = target.hostname === '[::1]' ? '::1' : target.hostname;
  if (target.protocol !== 'http:' || target.username || target.password
      || (host !== '127.0.0.1' && host !== '::1') || !admittedPort(target.port)) {
    return Promise.reject(Object.assign(new Error('LOCAL_CHAT_DESTINATION_REFUSED'), { code: 'LOCAL_CHAT_DESTINATION_REFUSED' }));
  }
  const body = init.body == null ? Buffer.alloc(0) : Buffer.from(init.body);
  const headers = { ...(init.headers ?? {}), 'content-length': String(body.length), connection: 'close' };
  return new Promise((resolve, reject) => {
    let req;
    try {
      req = httpRequest({
        hostname: host, port: target.port, family: host === '::1' ? 6 : 4,
        path: `${target.pathname}${target.search}`, method: init.method || 'POST', headers, signal: init.signal,
      }, res => {
        const chunks = [];
        let total = 0;
        res.on('data', chunk => {
          total += chunk.length;
          if (total > MAX_RESPONSE_BYTES) {
            chunks.length = 0;
            reject(Object.assign(new Error('LOCAL_CHAT_RESPONSE_TOO_LARGE'), { code: 'LOCAL_CHAT_RESPONSE_TOO_LARGE' }));
            res.destroy();
            req.destroy();
            return;
          }
          chunks.push(chunk);
        });
        res.on('end', () => {
          const headers = new Headers();
          for (const [name, value] of Object.entries(res.headers)) {
            if (Array.isArray(value)) value.forEach(item => headers.append(name, item));
            else if (value != null) headers.append(name, value);
          }
          res.destroy();
          const status = res.statusCode ?? 0;
          const validStatus = status >= 200 && status <= 599;
          const nullBody = status === 204 || status === 205 || status === 304 || !validStatus;
          try {
            resolve(new Response(nullBody ? null : Buffer.concat(chunks), {
              status: validStatus ? status : 502, statusText: res.statusMessage ?? '', headers,
            }));
          } catch {
            reject(Object.assign(new Error('LOCAL_CHAT_RESPONSE_UNAVAILABLE'), { code: 'LOCAL_CHAT_RESPONSE_UNAVAILABLE' }));
          }
        });
        res.on('error', reject);
      });
    } catch (error) {
      reject(error);
      return;
    }
    req.on('error', reject);
    req.end(body);
  });
}

const modelFetch = globalThis.agiwMcpFetch ?? loopbackFetch;

// Attempt numbers are the pinned engine's zero-based binding.attempt, including repairs.
// "finished" means the adapter settled, not that its checks passed.
function progressEvents() {
  let closed = false;
  return {
    wrap(stage, invoke) {
      return async payload => {
        const emit = status => {
          if (!closed) process.stdout.write(JSON.stringify({
            kind: 'agiw-mcp.nisi-event.v1', stage, attempt: payload.binding.attempt, status,
          }) + '\n');
        };
        emit('started');
        try { return await invoke(payload); }
        finally { emit('finished'); }
      };
    },
    close() { closed = true; },
  };
}

async function main() {
  const request = await readRequest();
  // Exclude only the local interpreter path; all model/check inputs and options remain bound.
  const { python: _python, ...inputs } = request;
  const inputFingerprint = sha256(JSON.stringify(inputs));
  const wireHashes = new Map();
  const receipts = adapter => adapter.receipts().map(receipt => ({ ...receipt,
    adapterRequestSha256: receipt.requestSha256,
    requestSha256: wireHashes.get(receipt.requestSha256) ?? null, inputFingerprint }));
  const original = new Map(request.files.map(file => [file.path, file.content]));
  const syntaxByCandidate = {};
  let reasoningOnlyRole = null;
  const { author, innerAuthor, reviewer, reviewerWithContext } = buildAdapters(request, role => {
    reasoningOnlyRole ??= role;
  }, wireHashes);
  const task = {
    taskId: 'agiw-mcp.run', mode: 'edit', language: request.language, allowedFiles: request.allowedFiles,
    protectedFiles: [], protectedSnapshots: {}, acceptanceCriteria: request.acceptanceCriteria,
    policy: { repairBudget: request.repairBudget, totalDeadlineMs: request.deadlineMs, requiredReviewers: 1,
      requireReportStore: false },
  };
  const progress = progressEvents();
  const adapters = {
    authorizeContext: { authorize: ({ binding }) => ({ status: 'PASS', evidence: { ...binding, reason: '' } }) },
    author: { id: author.id,
      draft: progress.wrap('author', payload => author.draft(payload)),
      repair: progress.wrap('author', payload => author.repair(payload)) },
    staticChecks: { check: progress.wrap('static', ({ candidate, binding }) => {
      const findings = [];
      const statuses = {};
      let unavailable = false;
      for (const file of candidate.files) {
        if (file.content.includes('\u0000')) {
          findings.push({ code: 'NUL_CHARACTER', message: `${file.path} contains a NUL character.` });
          statuses[file.path] = 'FAIL';
          continue;
        }
        const result = syntaxCheck(file.path, file.content, request);
        statuses[file.path] = result.status;
        if (result.status === 'FAIL') findings.push({ code: 'SYNTAX_ERROR', message: result.message });
        if (result.status === 'UNAVAILABLE') unavailable = true;
      }
      syntaxByCandidate[binding.candidateFingerprint] = statuses;
      if (unavailable && findings.length === 0) {
        return { status: 'UNAVAILABLE', evidence: { ...binding, findings: [], reason: 'A syntax checker could not run.' } };
      }
      return { status: findings.length ? 'FAIL' : 'PASS',
        evidence: { ...binding, findings, reason: findings.length ? 'Syntax or content checks failed.' : '' } };
    }) },
    tests: { run: progress.wrap('tests', ({ candidate, binding }) => {
      const proposed = new Map(candidate.files.map(file => [file.path, file.content]));
      const failures = [];
      let executed = 0;
      const assert = (ok, code, message) => { executed += 1; if (!ok) failures.push({ code, message }); };
      assert(candidate.files.some(file => original.get(file.path) !== file.content), 'NO_CHANGE',
        'The candidate does not change any file.');
      const empty = candidate.files.filter(file => file.content.trim() === '').map(file => file.path);
      // Nisi refuses a finding message over 2048 characters, which would block repair: name at most
      // five files and count the rest.
      const named = empty.slice(0, 5).map(path => path.length > 200 ? `${path.slice(0, 200)}...` : path);
      const more = empty.length > named.length ? ` and ${empty.length - named.length} more` : '';
      assert(empty.length === 0, 'EMPTY_FILE', `Empty proposed files: ${named.join(', ')}${more}.`);
      request.assertions.forEach((item, index) => {
        const content = proposed.has(item.path) ? proposed.get(item.path) : original.get(item.path);
        const code = `ASSERTION_${index + 1}`;
        if (content === undefined) { assert(false, code, `${item.path} does not exist in the result.`); return; }
        if (item.contains !== undefined) {
          assert(content.includes(item.contains), code, `${item.path} must contain the text given in assertion ${index + 1}.`);
        } else {
          assert(!content.includes(item.not_contains), code, `${item.path} must not contain the text given in assertion ${index + 1}.`);
        }
      });
      return { status: failures.length ? 'FAIL' : 'PASS', evidence: { ...binding, assertionsExecuted: executed,
        assertionsPassed: executed - failures.length, failures, reason: failures.length ? 'Acceptance assertions failed.' : '' } };
    }) },
    reviewers: [{ id: reviewerWithContext.id,
      review: progress.wrap('review', payload => reviewerWithContext.review(payload)) }],
  };
  let report;
  try { report = await runWorkflow(task, { adapters }); }
  finally { progress.close(); } // A deadline may settle the engine before an adapter settles.
  // The pinned engine converts adapter exceptions to ADAPTER_EXCEPTION. Preserve our specific
  // refusal outside that report, identifying only the configured role, never provider text.
  if (reasoningOnlyRole !== null) {
    process.stdout.write(JSON.stringify({ kind: 'agiw-mcp.nisi-run.v1',
      error: 'MODEL_ANSWER_IN_REASONING', modelRole: reasoningOnlyRole }) + '\n');
    process.exitCode = 2;
    return;
  }
  const output = {
    kind: 'agiw-mcp.nisi-run.v1',
    report,
    inputFingerprint,
    receipts: { author: receipts(innerAuthor), reviewer: receipts(reviewer) },
    syntax: syntaxByCandidate[report.candidateFingerprint] ?? {},
  };
  process.stdout.write(JSON.stringify(output) + '\n');
}

main().catch(error => {
  process.stdout.write(JSON.stringify({ kind: 'agiw-mcp.nisi-run.v1', error: typeof error?.code === 'string' ? error.code : 'RUNNER_FAILED' }) + '\n');
  process.exitCode = 2;
});
