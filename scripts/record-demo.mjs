// Run after uv sync, npm install --no-save --package-lock=false playwright,
// and npx playwright install chromium. Requires ffmpeg on PATH.
import { spawn, execFileSync } from "node:child_process";
import { once } from "node:events";
import { mkdir, mkdtemp, rename, rm } from "node:fs/promises";
import { createRequire } from "node:module";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const { chromium } = createRequire(import.meta.url)("playwright");
const root = fileURLToPath(new URL("../", import.meta.url));
const python = join(root, ".venv", process.platform === "win32" ? "Scripts/python.exe" : "bin/python");
const media = join(root, "docs", "media");
await mkdir(media, { recursive: true });
const temp = await mkdtemp(join(tmpdir(), "vitsc-demo-"));

// Let the OS choose a free port and keep the demo out of career history.
const server = spawn(python, ["-c", `
import socket, sys, uvicorn
from pathlib import Path
from vitsc.web.app import create_app
from vitsc.web.deps import AppSession
from vitsc.persona.templates import TemplatePersona
from vitsc.faults.registry import get_fault

s = AppSession.build(Path(sys.argv[1]) / "demo.db", persona=TemplatePersona())
for name, key in [("ad.account_locked", "m.alvarez"), ("mail.mailbox_full", "d.okafor")]:
    fault = get_fault(name)
    s.queue.open_for(fault, next(p for p in fault.placements(s.env.world) if p.key == key))
sock = socket.socket()
sock.bind(("127.0.0.1", 0))
sock.listen()
print(sock.getsockname()[1], flush=True)
uvicorn.Server(uvicorn.Config(create_app(s), log_level="warning")).run(sockets=[sock])
`, temp], { cwd: root, windowsHide: true, stdio: ["ignore", "pipe", "inherit"] });

async function walkthrough(page) {
  const pause = (ms = 950) => page.waitForTimeout(ms);
  const field = name => page.getByLabel(name, { exact: true });
  async function click(name) {
    const button = page.getByRole("button", { name });
    await button.hover();
    await pause(450);
    await button.click();
  }
  async function run(command, number, expected) {
    await field("Command").selectOption(command);
    await pause();
    await click("Run command");
    const result = page.locator("#toolout article").nth(number - 1);
    await result.getByText("Succeeded").waitFor();
    const output = result.locator("pre");
    await output.scrollIntoViewIfNeeded();
    const text = await output.innerText();
    if (expected && !expected.test(text)) throw Error(text);
    await pause(2800);
  }

  await pause(1700);
  await click(/Maria Alvarez/);
  await pause(1800);
  await field("Your triage priority").selectOption("1");
  await pause();
  await click("Set priority");
  await pause();
  await field("Message").pressSequentially("Is anyone else affected?", { delay: 55 });
  await pause();
  await click("Send message");
  await page.locator("#chat p").nth(1).scrollIntoViewIfNeeded();
  await pause(2200);
  await field("Tool").selectOption("ad");
  await field("Command").selectOption("get-user");
  await pause();
  await field("Arguments").pressSequentially("sam=m.alvarez", { delay: 75 });
  await run("get-user", 1, /LockedOut\s*:\s*True/);
  await run("unlock", 2);
  await run("get-user", 3, /LockedOut\s*:\s*False/);
  await click("Close ticket");
  await page.locator("#after-action-heading.verdict-good").waitFor();
  await page.getByText("Case review", { exact: true }).evaluate(element =>
    element.scrollIntoView({ block: "center" }));
  await pause(4600);
}

let browser;
try {
  const port = await Promise.race([
    once(server.stdout, "data").then(([data]) => Number(data)),
    once(server, "exit").then(() => { throw Error("Simulator exited before startup"); }),
  ]);
  browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH });
  const viewport = { width: 1280, height: 720 };
  const context = await browser.newContext({
    viewport, colorScheme: "dark", recordVideo: { dir: temp, size: viewport },
  });
  const page = await context.newPage();
  page.setDefaultTimeout(8000);
  await page.goto("http://127.0.0.1:" + port);
  await walkthrough(page);
  await context.close();
  const source = join(temp, "demo.webm");
  await rename(await page.video().path(), source);
  const palette = join(temp, "palette.png");
  const filters = "fps=12,scale=960:-1:flags=lanczos";
  const convert = (...args) => execFileSync("ffmpeg", ["-loglevel", "error", "-y", "-i", source, ...args]);
  convert("-vf", filters + ",palettegen", palette);
  convert("-i", palette, "-lavfi", filters + "[x];[x][1:v]paletteuse=dither=bayer",
    join(media, "demo.gif"));
} finally {
  server.kill();
  await browser?.close();
  await rm(temp, { recursive: true, force: true, maxRetries: 3 });
}
