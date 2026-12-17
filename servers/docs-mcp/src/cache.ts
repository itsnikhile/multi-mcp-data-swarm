// Shared artifact cache (identical copy in each server).
//
// Servers hand each other *references* (e.g. "data-1a2b3c4d5e6f") instead of
// asking the model to copy whole JSON payloads between tool calls. That keeps
// the numbers in the report byte-for-byte identical to what was fetched, and
// keeps large datasets out of the model's context.

import crypto from "crypto";
import fs from "fs";
import path from "path";
import { fileURLToPath } from "url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));

// dist/ -> server dir -> servers/ -> project root
export const PROJECT_ROOT = path.resolve(__dirname, "../../..");

export function cacheDir(): string {
  const dir = process.env.SWARM_CACHE_DIR ?? path.join(PROJECT_ROOT, ".swarm-cache");
  fs.mkdirSync(dir, { recursive: true });
  return dir;
}

export type RefKind = "data" | "analysis";
const REF_RE = /^(data|analysis)-[a-f0-9]{12}$/;

export function saveArtifact(kind: RefKind, value: unknown): string {
  const body = JSON.stringify(value);
  const ref = `${kind}-${crypto.createHash("sha256").update(body).digest("hex").slice(0, 12)}`;
  fs.writeFileSync(path.join(cacheDir(), `${ref}.json`), body, "utf-8");
  return ref;
}

export function loadArtifact<T>(ref: string, kind: RefKind): T {
  if (!REF_RE.test(ref) || !ref.startsWith(`${kind}-`)) {
    throw new Error(`Invalid ${kind} reference: ${JSON.stringify(ref)}`);
  }
  const file = path.join(cacheDir(), `${ref}.json`);
  if (!fs.existsSync(file)) {
    throw new Error(`Unknown ${kind} reference ${ref} (not found in cache)`);
  }
  return JSON.parse(fs.readFileSync(file, "utf-8")) as T;
}

/** Accept a ref string, an inline object, or a JSON-encoded string of the object. */
export function resolveArtifact<T>(
  ref: unknown,
  inline: unknown,
  kind: RefKind
): T {
  if (typeof ref === "string" && ref.length > 0) return loadArtifact<T>(ref, kind);
  if (typeof inline === "string") return JSON.parse(inline) as T;
  if (inline && typeof inline === "object") return inline as T;
  throw new Error(`Provide ${kind}_ref (preferred) or an inline ${kind} object`);
}
