// katex_render.mjs — stdin: {"items":[{"id":"m1","tex":"x^2","display":false}]}
// stdout: {"rendered":{"m1":"<span class=\"katex\">…</span>"}}
import { createRequire } from "node:module";
import path from "node:path";
import { readFileSync, writeFileSync } from "node:fs";

const require = createRequire(
  path.join(import.meta.dirname, "sitegen", "node", "node_modules", "noop.js")
);
const katex = require("katex");

const input = JSON.parse(readFileSync(0, "utf-8"));
const rendered = {};
for (const item of input.items) {
  try {
    rendered[item.id] = katex.renderToString(item.tex, {
      throwOnError: false,
      displayMode: !!item.display,
    });
  } catch (e) {
    // katex throwOnError:false 仍可能抛异常（解析栈错误）——回退原文
    rendered[item.id] = `<code class="math-fallback">${String(item.tex)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")}</code>`;
  }
}
writeFileSync(1, JSON.stringify({ rendered }));
