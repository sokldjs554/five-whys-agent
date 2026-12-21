import fs from "node:fs";
const read = (p) => fs.readFileSync(p, "utf8");
const files = {};
for (const file of fs.readdirSync("out", { recursive: true })) {
  if (!fs.statSync("out/" + file).isFile()) continue;
  if (file.includes("..") || file.endsWith(".map"))
    throw Error("Unexpected asset");
  files["/" + file] = fs.readFileSync("out/" + file).toString("base64");
}
fs.mkdirSync("dist/server", { recursive: true });
for (const dir of [".openai", "drizzle"])
  fs.cpSync(dir, "dist/" + dir, { recursive: true });
fs.writeFileSync(
  "dist/server/index.js",
  ["policy", "pressure"].map(name => read("worker/" + name + ".mjs").replaceAll("export function ", "function ").replaceAll("export async function ", "async function ")).join("\n") + "\n" +
  read("worker/quality.mjs").replaceAll("export function ", "function ") +
    "\n" +
    read("worker/recheck.mjs").replaceAll("export function ", "function ") +
    "\n" +
    read("worker/main.js").replace(/^import [^;]+;/gm, "") +
    "\nconst QUALITY_PACK=" +
    JSON.stringify(
      fs.existsSync("records/v16.enc")
        ? fs.readFileSync("records/v16.enc").toString("base64")
        : "",
    ) +
    ";" +
    "\nconst EXPERIMENTS=" +
    JSON.stringify(
      fs.readFileSync("records/operations.json.gz").toString("base64"),
    ) +
    ";" +
    "\nconst BENCHMARK=" +
    JSON.stringify(read("records/benchmark.csv")) +
    ";" +
    "\nconst FILES=" +
    JSON.stringify(files) +
    ";\nconst ARCHIVE=" +
    read("records/archive.json") +
    ";\n",
);
