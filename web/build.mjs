import { build } from "esbuild";
import fs from "node:fs";
const result = await build({
  entryPoints: ["web/App.tsx"],
  bundle: true,
  write: false,
  loader: { ".csv": "text" },
  minify: true,
  legalComments: "inline",
  target: "es2022",
  format: "iife",
  define: { "process.env.NODE_ENV": '"production"' },
});
const js = result.outputFiles[0].text.replaceAll(/<\/script/gi, "<\\/script");
const css = fs.readFileSync("web/style.css", "utf8");
fs.writeFileSync(
  "index.html",
  `<!doctype html>
<html lang="en"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="description" content="Test a supply shock, see channel economics and identify stock risks using your own local CSVs.">
<title>Stockroom Atlas · Rescue Room</title><style>${css}</style></head>
<body><div id="root"></div><script>${js}</script></body></html>`,
);
console.log("Built self-contained index.html");
