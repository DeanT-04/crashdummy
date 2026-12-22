// Runs one model-written program inside Deno with no permissions. The only way out is this file's
// stdin and stdout: one JSON message per line, answered by the Python host in arms.py.
const encoder = new TextEncoder();
const send = (message: unknown) => {
  let bytes = encoder.encode(JSON.stringify(message) + "\n");
  while (bytes.length) bytes = bytes.subarray(Deno.stdout.writeSync(bytes));
};

const messages = (async function* () {
  let text = "";
  for await (const chunk of Deno.stdin.readable.pipeThrough(new TextDecoderStream())) {
    text += chunk;
    for (let end; (end = text.indexOf("\n")) >= 0; text = text.slice(end + 1)) yield JSON.parse(text.slice(0, end));
  }
})();
const { code } = (await messages.next()).value;

let last = 0;
const waiting = new Map<number, { resolve: (value: unknown) => void; reject: (error: Error) => void }>();
(async () => {
  for await (const { id, result, error } of messages) {
    if (error === undefined) waiting.get(id)?.resolve(result);
    else waiting.get(id)?.reject(new Error(error));
    waiting.delete(id);
  }
})();
const call = (job: string, args: Record<string, unknown>) =>
  new Promise((resolve, reject) => {
    waiting.set(++last, { resolve, reject });
    send({ id: last, job, args });
  });

const show = (value: unknown) => typeof value === "string" ? value : JSON.stringify(value) ?? String(value);
const log = (...values: unknown[]) => send({ log: values.map(show).join(" ") });
Object.assign(console, { log, info: log, warn: log, error: log, debug: log });
Object.assign(globalThis, {
  crashdummy: {
    build: (design: string, options = {}) => call("build", { design, ...options }),
    stressTest: (design: string, test: string, spec?: unknown) => call("stressTest", { design, test, spec }),
    render: (design: string, options = {}) => call("render", { design, ...options }),
    exportStep: (design: string) => call("exportStep", { design }),
  },
});

try {
  // As a data: module it needs read permission to import a local file. A file on disk would not.
  const bytes = encoder.encode(code + "\nexport {};");
  await import("data:application/typescript;base64," + btoa(Array.from(bytes, (b) => String.fromCharCode(b)).join("")));
  send({ done: true });
} catch (error) {
  const text = error instanceof Error ? `${error.name}: ${error.message}` : String(error);
  // deno-lint-ignore no-control-regex
  send({ failed: text.replace(/\x1b\[[\d;]*m/g, "").replace(/data:application[^\s:]*;base64,[\w+/=]+/g, "program.ts") });
}
Deno.exit();
