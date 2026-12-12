// Adapted from web-agent-testers by Pierre Raffalli (MIT)
// https://github.com/pierridotite/web-agent-testers/blob/c74bfbc/plugins/web-agent-testers/scripts/cost.ts
/**
 * `wat cost [session.jsonl | project folder]`: the tokens and the cost of a plugin run, per
 * persona, from Claude Code's session transcript.
 *
 * Claude Code writes the session to ~/.claude/projects/<project>/<session>.jsonl: the
 * test-site skill runs there, so its replies are the coordinator's. Each tester is a subagent
 * with its own file, <session>/subagents/agent-<id>.jsonl. Every reply of the model in those
 * files carries the model and its usage: input, output, cache read and cache write tokens.
 * A reply is written once per content block, so a reply counts once, by its message id.
 *
 * With no argument, it reads the newest session of the current folder. The cost is an
 * estimate from the list prices below: a Claude plan bills in its own way.
 */
import { existsSync, readFileSync, readdirSync, statSync } from "node:fs";
import { homedir } from "node:os";
import { basename, join } from "node:path";

/** USD per million tokens, from Anthropic's list prices on this date. */
export const PRICES_DATE = "2026-12-10";

interface Price {
  input: number;
  output: number;
  cacheRead?: number;
  write5m?: number;
  write1h?: number;
}

/**
 * The list prices. A blank price (cache reads on Haiku) is not guessed: those tokens are
 * shown and left out of the cost, and the output says so. Cache writes cost 1.25 times the
 * input price when kept 5 minutes, 2 times when kept 1 hour.
 */
export const PRICES: Record<string, Price & { long?: Price & { over: number } }> = {
  "claude-opus-5-5": { input: 4, output: 20, cacheRead: 0.2, write5m: 5, write1h: 8 },
  "claude-sonnet-5-5": { input: 2, output: 10, cacheRead: 0.1, write5m: 2.5, write1h: 4 },
  // A request with a prompt over 100K tokens (input, cache read and cache write) costs more.
  "claude-haiku-5-5": {
    input: 0.1, output: 0.5, write5m: 0.125, write1h: 0.2,
    long: { over: 100_000, input: 0.5, output: 2.5, write5m: 0.625, write1h: 1 },
  },
};

export interface Tokens {
  input: number;
  output: number;
  cacheRead: number;
  write5m: number;
  write1h: number;
  /** Cache writes whose usage does not say 5 minutes or 1 hour: counted in write5m too. */
  unsplit: number;
}

interface Reply {
  model: string;
  tokens: Tokens;
}

/** What one transcript file holds for the count. */
interface Transcript {
  replies: Reply[];
  first?: string;
  last?: string;
  /** The first message the agent was given: a tester's starts with "Site:" and "Persona:". */
  prompt: string;
  /** The --as values of its commands, to name a tester whose prompt has no "Persona:" line. */
  as: string[];
}

export interface Row {
  who: string;
  model: string;
  turns: number;
  tokens: Tokens;
  seconds: number;
  /** Undefined when the model has no price in PRICES. */
  cost?: number;
}

export interface CostReport {
  session: string;
  start?: string;
  seconds: number;
  rows: Row[];
  total: Row;
  notes: string[];
}

const KINDS = ["input", "output", "cacheRead", "write5m", "write1h"] as const;
const KIND_NAMES = { input: "input", output: "output", cacheRead: "cache read", write5m: "5-minute cache write", write1h: "1-hour cache write" };

function noTokens(): Tokens {
  return { input: 0, output: 0, cacheRead: 0, write5m: 0, write1h: 0, unsplit: 0 };
}

function add(to: Tokens, t: Tokens): void {
  for (const k of [...KINDS, "unsplit"] as const) to[k] += t[k];
}

const count = (v: unknown): number => (typeof v === "number" && Number.isFinite(v) ? v : 0);

/** The tokens of one reply, from its message.usage. */
export function tokensOf(usage: Record<string, unknown>): Tokens {
  const split = usage.cache_creation as Record<string, unknown> | undefined;
  const writes = count(usage.cache_creation_input_tokens) || count(split?.ephemeral_5m_input_tokens) + count(split?.ephemeral_1h_input_tokens);
  const write1h = Math.min(writes, count(split?.ephemeral_1h_input_tokens));
  return {
    input: count(usage.input_tokens),
    output: count(usage.output_tokens),
    cacheRead: count(usage.cache_read_input_tokens),
    write5m: writes - write1h,
    write1h,
    unsplit: split ? 0 : writes,
  };
}

/** Reads one transcript. A line that does not parse is skipped: a session still open may end mid-line. */
export function readTranscript(file: string): Transcript {
  const replies = new Map<string, Reply>();
  const t: Transcript = { replies: [], prompt: "", as: [] };
  for (const line of readFileSync(file, "utf8").split("\n")) {
    let j: Record<string, any>;
    try {
      j = JSON.parse(line);
    } catch {
      continue;
    }
    if (typeof j?.timestamp === "string") {
      t.first ??= j.timestamp;
      t.last = j.timestamp;
    }
    const message = j?.message;
    if (j?.type === "user" && !t.prompt && !j.isMeta) t.prompt = textOf(message?.content);
    if (j?.type !== "assistant" || !message) continue;
    for (const block of Array.isArray(message.content) ? message.content : []) {
      const as = typeof block?.input?.command === "string" && /--as[ =]["']?([a-z0-9-]+)/.exec(block.input.command);
      if (as) t.as.push(as[1] as string);
    }
    // Claude Code's own messages (an error, an interrupted turn) are no model reply.
    if (!message.usage || !message.model || message.model === "<synthetic>") continue;
    replies.set(message.id ?? j.uuid ?? String(replies.size), { model: message.model, tokens: tokensOf(message.usage) });
  }
  t.replies = [...replies.values()];
  return t;
}

function textOf(content: unknown): string {
  if (typeof content === "string") return content;
  if (!Array.isArray(content)) return "";
  return content.map((b) => (b?.type === "text" && typeof b.text === "string" ? b.text : "")).join("\n");
}

/** Which persona a tester's file is about: its prompt's "Persona:" line, else its --as flags, else the agent id. */
export function personaOf(t: Transcript, file: string): string {
  const named = /^Persona:\s*([a-z0-9-]+)/im.exec(t.prompt);
  if (named) return named[1] as string;
  const seen = new Map<string, number>();
  for (const as of t.as) seen.set(as, (seen.get(as) ?? 0) + 1);
  const most = [...seen].sort((a, b) => b[1] - a[1])[0];
  return most ? most[0] : basename(file, ".jsonl");
}

/** The cost in USD of one reply, and the kinds of tokens it has that no price covers. */
export function priceOf(model: string, t: Tokens): { cost?: number; unpriced: string[] } {
  const base = PRICES[model];
  if (!base) return { unpriced: [] };
  const prompt = t.input + t.cacheRead + t.write5m + t.write1h;
  const price: Price = base.long && prompt > base.long.over ? base.long : base;
  let cost = 0;
  const unpriced: string[] = [];
  for (const k of KINDS) {
    if (!t[k]) continue;
    const per = price[k];
    if (per === undefined) unpriced.push(k);
    else cost += (t[k] * per) / 1e6;
  }
  return { cost, unpriced };
}

function seconds(from?: string, to?: string): number {
  return from && to ? Math.max(0, (Date.parse(to) - Date.parse(from)) / 1000) : 0;
}

/** Rows for one file: one per model it used. */
function rowsOf(who: string, t: Transcript, notes: Map<string, number>): Row[] {
  const rows = new Map<string, Row>();
  for (const reply of t.replies) {
    let row = rows.get(reply.model);
    if (!row) {
      row = { who, model: reply.model, turns: 0, tokens: noTokens(), seconds: seconds(t.first, t.last), cost: PRICES[reply.model] ? 0 : undefined };
      rows.set(reply.model, row);
    }
    row.turns++;
    add(row.tokens, reply.tokens);
    const { cost, unpriced } = priceOf(reply.model, reply.tokens);
    if (row.cost !== undefined && cost !== undefined) row.cost += cost;
    for (const k of unpriced) notes.set(`${reply.model} ${k}`, (notes.get(`${reply.model} ${k}`) ?? 0) + reply.tokens[k as (typeof KINDS)[number]]);
  }
  return [...rows.values()];
}

/** The count for a session file and the subagent files next to it. */
export function costReport(session: string): CostReport {
  const main = readTranscript(session);
  const unpriced = new Map<string, number>();
  const rows = rowsOf("coordinator", main, unpriced);
  const dir = join(session.replace(/\.jsonl$/, ""), "subagents");
  const testers = existsSync(dir)
    ? readdirSync(dir).filter((f) => f.endsWith(".jsonl")).map((f) => ({ file: join(dir, f), t: readTranscript(join(dir, f)) }))
    : [];
  testers.sort((a, b) => (a.t.first ?? "").localeCompare(b.t.first ?? ""));
  for (const { file, t } of testers) rows.push(...rowsOf(personaOf(t, file), t, unpriced));

  const all = [main, ...testers.map((x) => x.t)];
  const starts = all.map((t) => t.first).filter((s): s is string => !!s).sort();
  const ends = all.map((t) => t.last).filter((s): s is string => !!s).sort();
  const total: Row = { who: "Total", model: "", turns: 0, tokens: noTokens(), seconds: seconds(starts[0], ends[ends.length - 1]), cost: 0 };
  for (const row of rows) {
    total.turns += row.turns;
    add(total.tokens, row.tokens);
    total.cost = (total.cost ?? 0) + (row.cost ?? 0);
  }

  const notes: string[] = [];
  for (const row of rows) {
    if (row.cost === undefined) notes.push(`${row.model} (${row.who}) has no price in the table: its tokens are not in the cost. Add its list prices to PRICES in scripts/cost.ts.`);
  }
  for (const [key, n] of unpriced) {
    const [model, kind] = key.split(" ") as [string, (typeof KINDS)[number]];
    notes.push(`${model} has no list price for ${KIND_NAMES[kind]}s in the table: ${n.toLocaleString("en-US")} tokens are not in the cost.`);
  }
  if (total.tokens.unsplit) {
    notes.push(`${total.tokens.unsplit.toLocaleString("en-US")} cache write tokens do not say whether they are kept 5 minutes or 1 hour: priced as 5-minute writes, the default.`);
  }
  return { session: basename(session, ".jsonl"), start: starts[0], seconds: total.seconds, rows, total, notes };
}

/** The report as plain text: a table, then what the numbers mean. */
export function formatCost(r: CostReport): string {
  const n = (v: number) => v.toLocaleString("en-US");
  const head = ["Who", "Model", "Turns", "Input", "Output", "Cache read", "Cache write", "Time", "Cost (USD)"];
  const line = (row: Row) => [
    row.who, row.model, n(row.turns), n(row.tokens.input), n(row.tokens.output), n(row.tokens.cacheRead),
    n(row.tokens.write5m + row.tokens.write1h), `${Math.round(row.seconds)} s`, row.cost === undefined ? "?" : row.cost.toFixed(4),
  ];
  const table = [head, ...r.rows.map(line), line(r.total)];
  const widths = head.map((_, i) => Math.max(...table.map((cells) => (cells[i] as string).length)));
  const text = table.map((cells) => cells.map((c, i) => (i < 2 ? c.padEnd(widths[i] as number) : c.padStart(widths[i] as number))).join("  ").trimEnd());
  const when = r.start ? `, started ${r.start.slice(0, 16).replace("T", " ")} UTC` : "";
  const t = r.total.tokens;
  return [
    `Session ${r.session}${when}, ${Math.round(r.seconds)} s from its first line to its last`,
    "",
    ...text,
    "",
    "A turn is one reply of the model. Time runs from the first line of each transcript to its last; the testers run at the same time.",
    `Cache writes: ${n(t.write5m)} tokens kept 5 minutes, ${n(t.write1h)} kept 1 hour.`,
    ...r.notes,
    `The cost is an estimate from Anthropic's list prices of ${PRICES_DATE} (USD per million tokens, in scripts/cost.ts); a Claude plan bills in its own way.`,
  ].join("\n");
}

/**
 * The session file to read: the file given, the newest session of the folder given, or else
 * the newest session of the current folder in Claude Code's projects folder.
 */
export function findSession(given: string | undefined, cwd = process.cwd(), home = process.env.CLAUDE_CONFIG_DIR ?? join(homedir(), ".claude")): string {
  // Claude Code names a project's folder after its path, each character other than a letter or a digit made "-".
  const dir = given ?? join(home, "projects", cwd.replace(/[^a-zA-Z0-9]/g, "-"));
  if (!existsSync(dir)) {
    throw new Error(given
      ? `${given} does not exist. Give a session file, such as ~/.claude/projects/<project>/<session>.jsonl, or its project folder.`
      : `No Claude Code session for this folder in ${dir}. Run wat cost from the folder where you ran Claude Code, or give the session file.`);
  }
  if (!statSync(dir).isDirectory()) return dir;
  const sessions = readdirSync(dir).filter((f) => f.endsWith(".jsonl")).map((f) => join(dir, f));
  if (!sessions.length) throw new Error(`No session file (*.jsonl) in ${dir}. Give the session file, such as ~/.claude/projects/<project>/<session>.jsonl.`);
  return sessions.sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs)[0] as string;
}
