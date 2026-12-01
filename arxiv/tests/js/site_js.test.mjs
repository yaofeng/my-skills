import { test } from "node:test";
import assert from "node:assert";
import { readFileSync } from "node:fs";
import vm from "node:vm";
import path from "node:path";
import { fileURLToPath } from "node:url";

const here = path.dirname(fileURLToPath(import.meta.url));
const src = readFileSync(path.join(here, "../../scripts/sitegen/templates/assets/site.js"), "utf-8");
const sandbox = { window: {}, document: undefined, localStorage: undefined, console };
vm.createContext(sandbox);
vm.runInContext(src, sandbox);
const S = sandbox.window.SiteUtil;

test("FONT_SCHEMES: 四方案且 b 为默认，字体名符合设计", () => {
  const keys = Object.keys(S.FONT_SCHEMES).sort();
  assert.deepEqual(keys, ["a", "b", "c", "d"]);
  assert.equal(S.DEFAULT_FONT, "b");
  assert.equal(S.FONT_SCHEMES.a.zh, "Songti SC");
  assert.equal(S.FONT_SCHEMES.a.en, "Georgia");
  assert.equal(S.FONT_SCHEMES.b.zh, "PingFang SC");
  assert.equal(S.FONT_SCHEMES.b.en, "Helvetica Neue");
  assert.equal(S.FONT_SCHEMES.c.en, "Palatino");
  assert.equal(S.FONT_SCHEMES.d.zh, "Kaiti SC");
  assert.equal(S.FONT_SCHEMES.d.en, "Optima");
});

test("sortPapers: arxiv 倒序、空值殿后", () => {
  const papers = [
    { arxiv: "2606.10804" },
    { arxiv: "" },
    { arxiv: "2510.27481" },
    { arxiv: "2310.02031" },
  ];
  const out = S.sortPapers(papers);
  assert.deepEqual(out.map((p) => p.arxiv), ["2606.10804", "2510.27481", "2310.02031", ""]);
});

test("filterPapers: 关键词 + 语言", () => {
  const papers = [
    { zh: "演示甲：水下场景理解", en: "Underwater Model", arxiv: "2510.27481", lang: "bi" },
    { zh: "演示乙：海洋大模型", en: "DemoGPT", arxiv: "2310.02031", lang: "zh" },
    { zh: "记忆综述", en: "Memory Survey of LLMs", arxiv: "2607.25380", lang: "bi" },
  ];
  assert.equal(S.filterPapers(papers, "水下", "all").length, 1);
  assert.equal(S.filterPapers(papers, "GPT", "all").length, 1); // en 命中
  assert.equal(S.filterPapers(papers, "memory", "all").length, 1); // en 大小写不敏感
  assert.equal(S.filterPapers(papers, "2607", "all").length, 1); // arxiv 命中
  assert.equal(S.filterPapers(papers, "", "cn").length, 1);
  assert.equal(S.filterPapers(papers, "", "bi").length, 2);
  assert.equal(S.filterPapers(papers, "", "all").length, 3);
});

test("高亮片段：命中处返回三段", () => {
  const parts = S.highlight("水下场景为理解星球", "理解");
  assert.deepEqual(parts, ["水下场景为", "理解", "星球"]);
  assert.deepEqual(S.highlight("abc", "zzz"), null);
});
