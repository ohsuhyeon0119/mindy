#!/usr/bin/env node
/**
 * Local receiver — stores what the extension syncs under ../home/.
 *
 *   home/dm/<threadId>.json         title and messages, oldest first
 *   home/stories/<user>/<takenAt>_<id>.json  (+ .jpg / .mp4 next to it)
 *
 * Listens on 127.0.0.1 only and accepts requests only from a browser
 * extension origin, so a web page cannot write here. Its only outbound
 * requests are GETs for story media on Instagram's CDN hosts.
 * No dependencies.
 */

import { createServer } from 'node:http';
import { existsSync, mkdirSync, readFileSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const HOST = '127.0.0.1';
const PORT = 47815;
const MAX_BODY_BYTES = 20 * 1024 * 1024;
const MAX_MEDIA_BYTES = 200 * 1024 * 1024;

const HOME = process.env.IG_CONNECTOR_HOME || join(dirname(fileURLToPath(import.meta.url)), '..', 'home');

const EXTENSION_ORIGIN = /^(chrome-extension|moz-extension):\/\/[a-z0-9-]+$/i;
const MEDIA_HOST = /(^|\.)(cdninstagram\.com|fbcdn\.net)$/i;

function ensureDir(path) {
  mkdirSync(path, { recursive: true, mode: 0o700 });
}

export function isAllowedOrigin(origin) {
  return typeof origin === 'string' && EXTENSION_ORIGIN.test(origin);
}

export function isMediaUrl(urlString) {
  try {
    const url = new URL(urlString);
    return url.protocol === 'https:' && MEDIA_HOST.test(url.hostname);
  } catch (_) {
    return false;
  }
}

function safeName(value, fallback) {
  const s = String(value || '');
  return /^[A-Za-z0-9._]{1,60}$/.test(s) && !s.startsWith('.') ? s : fallback;
}

const sameMessage = (a, b) => a.sender === b.sender && a.kind === b.kind && a.text === b.text;

/**
 * Merge a fresh screen reading into what is already stored. Screen readings
 * carry no message ids, so the new list is aligned on the longest run where
 * the end of the stored list equals the start of the new one.
 */
export function mergeMessages(stored, incoming, capturedAt) {
  const fresh = incoming.map(m => ({ ...m, capturedAt }));
  if (!stored.length) return { messages: fresh, added: fresh.length };

  for (let start = Math.max(0, stored.length - incoming.length); start < stored.length; start++) {
    const overlap = stored.length - start;
    let match = true;
    for (let i = 0; i < overlap; i++) {
      if (!sameMessage(stored[start + i], incoming[i])) { match = false; break; }
    }
    if (match) {
      const tail = fresh.slice(overlap);
      return { messages: stored.concat(tail), added: tail.length };
    }
  }
  // No overlap: messages in between were not on screen. Mark the gap.
  return { messages: stored.concat([{ kind: 'gap', capturedAt }], fresh), added: fresh.length };
}

export function storeDm(batch, home = HOME) {
  const threadId = String(batch.thread && batch.thread.id);
  if (!/^[0-9]+$/.test(threadId)) throw new Error('bad thread id');
  const dir = join(home, 'dm');
  ensureDir(dir);

  const file = join(dir, `${threadId}.json`);
  let stored = [];
  if (existsSync(file)) {
    try { stored = JSON.parse(readFileSync(file, 'utf8')).messages || []; } catch (_) { stored = []; }
  }

  const incoming = (batch.messages || [])
    .filter(m => m && typeof m.text === 'string')
    .map(m => ({
      sender: String(m.sender || 'other'),
      kind: String(m.kind || 'text'),
      text: m.text,
      links: Array.isArray(m.links) ? m.links.filter(l => typeof l === 'string') : [],
      timeLabel: String(m.timeLabel || ''),
    }));

  const now = new Date().toISOString();
  const merged = mergeMessages(stored, incoming, now);
  writeFileSync(
    file,
    JSON.stringify({ thread: { id: threadId, title: String(batch.thread.title || '') }, updatedAt: now, messages: merged.messages }, null, 2),
    { mode: 0o600 }
  );
  return { added: merged.added };
}

async function downloadMedia(urlString, target) {
  if (!isMediaUrl(urlString)) return false;
  const resp = await fetch(urlString, { method: 'GET', redirect: 'error' });
  if (!resp.ok) return false;
  const buf = Buffer.from(await resp.arrayBuffer());
  if (buf.length > MAX_MEDIA_BYTES) return false;
  writeFileSync(target, buf, { mode: 0o600 });
  return true;
}

export async function storeStories(batch, home = HOME, download = downloadMedia) {
  const userId = String(batch.user && batch.user.id);
  if (!/^[0-9]+$/.test(userId)) throw new Error('bad user id');
  const dir = join(home, 'stories', safeName(batch.user.username, userId));
  ensureDir(dir);

  let added = 0;
  for (const s of batch.stories || []) {
    const id = String(s && s.id);
    const takenAt = Number(s && s.takenAt);
    if (!/^[0-9_]+$/.test(id) || !Number.isFinite(takenAt)) continue;

    const base = join(dir, `${takenAt}_${id}`);
    if (existsSync(`${base}.json`)) continue; // already stored

    const isVideo = s.mediaType === 'video' && s.videoUrl;
    const mediaFile = `${base}.${isVideo ? 'mp4' : 'jpg'}`;
    let mediaSaved = false;
    try {
      mediaSaved = await download(isVideo ? s.videoUrl : s.imageUrl, mediaFile);
    } catch (_) {
      mediaSaved = false;
    }

    // Signed CDN URLs expire within hours, so they are not worth keeping.
    const { imageUrl, videoUrl, ...rest } = s;
    writeFileSync(
      `${base}.json`,
      JSON.stringify({
        ...rest,
        user: batch.user,
        mediaFile: mediaSaved ? mediaFile.slice(dir.length + 1) : null,
        storedAt: new Date().toISOString(),
      }, null, 2),
      { mode: 0o600 }
    );
    added++;
  }
  return { added };
}

function readBody(req) {
  return new Promise((resolve, reject) => {
    const chunks = [];
    let size = 0;
    req.on('data', c => {
      size += c.length;
      if (size > MAX_BODY_BYTES) {
        reject(new Error('body too large'));
        req.destroy();
        return;
      }
      chunks.push(c);
    });
    req.on('end', () => resolve(Buffer.concat(chunks).toString('utf8')));
    req.on('error', reject);
  });
}

function reply(res, status, body) {
  res.writeHead(status, { 'Content-Type': 'application/json' });
  res.end(JSON.stringify(body));
}

export function createReceiver(home = HOME) {
  return createServer(async (req, res) => {
    if (req.method === 'GET' && req.url === '/health') return reply(res, 200, { ok: true });

    if (req.method !== 'POST' || req.url !== '/ingest') return reply(res, 404, { ok: false });
    if (!isAllowedOrigin(req.headers.origin)) return reply(res, 403, { ok: false, message: 'origin not allowed' });
    if (!String(req.headers['content-type'] || '').startsWith('application/json')) {
      return reply(res, 415, { ok: false });
    }

    try {
      const batch = JSON.parse(await readBody(req));
      let result;
      if (batch.kind === 'dm') result = storeDm(batch, home);
      else if (batch.kind === 'story') result = await storeStories(batch, home);
      else if (batch.kind === 'summary') {
        ensureDir(home);
        writeFileSync(join(home, 'last-run.json'), JSON.stringify(batch.summary, null, 2), { mode: 0o600 });
        result = { added: 0 };
      } else return reply(res, 400, { ok: false, message: 'unknown kind' });

      console.log(`[${new Date().toISOString()}] ${batch.kind}: +${result.added}`);
      return reply(res, 200, { ok: true, ...result });
    } catch (e) {
      return reply(res, 400, { ok: false, message: e.message });
    }
  });
}

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  ensureDir(HOME);
  createReceiver().listen(PORT, HOST, () => {
    console.log(`Instagram connector receiver on http://${HOST}:${PORT}`);
    console.log(`Storing under ${HOME}`);
  });
}
