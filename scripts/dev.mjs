import { spawn } from "node:child_process";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";

const root = dirname(dirname(fileURLToPath(import.meta.url)));
const python = spawn(process.env.PYTHON || "python", ["scripts/local_api.py"], {
  cwd: root,
  env: { ...process.env, PYTHONIOENCODING: "utf-8" },
  stdio: "inherit",
});
const vite = spawn(process.execPath, [join(root, "node_modules/vite/bin/vite.js"), ...process.argv.slice(2)], {
  cwd: root,
  stdio: "inherit",
});

let closing = false;
function stop(exitCode = 0) {
  if (closing) return;
  closing = true;
  python.kill();
  vite.kill();
  process.exitCode = exitCode;
}

python.on("error", (error) => {
  console.error(`Python API 실행 실패: ${error.message}`);
  stop(1);
});
vite.on("error", (error) => {
  console.error(`Vite 실행 실패: ${error.message}`);
  stop(1);
});
python.on("exit", (code) => {
  if (!closing) {
    console.error(`Python API가 종료됐습니다 (코드 ${code ?? "unknown"}).`);
    stop(1);
  }
});
vite.on("exit", (code) => stop(code ?? 1));
process.on("SIGINT", () => stop());
process.on("SIGTERM", () => stop());
