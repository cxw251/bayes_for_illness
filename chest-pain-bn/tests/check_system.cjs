// 校验生成的交互页面：抽取内嵌脚本，在 Node 里跑一遍推理，
// 与 Python 端结果对照。用于确认「浏览器算的和报告算的是同一件事」。
const fs = require("fs");
const path = require("path");

const file = path.join(__dirname, "..", "reports", "system.html");
const html = fs.readFileSync(file, "utf8");
const script = html.match(/<script>([\s\S]*)<\/script>/)[1];

const nodes = {};
global.document = {
  getElementById(id) {
    if (!nodes[id]) nodes[id] = { innerHTML: "", textContent: "" };
    return nodes[id];
  },
  addEventListener() {},
};

// 把脚本放进函数作用域执行，避免污染全局。
new Function(script)();

function snapshot(label) {
  const entropy = Number(nodes.entropy.textContent);
  const percent = [...nodes.posterior.innerHTML.matchAll(/class="pct">([\d.]+)%/g)]
    .map((m) => Number(m[1]));
  console.log(`${label}: entropy=${entropy} top=${percent.join(", ")}`);
  return { entropy, percent };
}

function assert(condition, message) {
  if (!condition) {
    console.error("FAIL:", message);
    process.exitCode = 1;
  }
}

const triage = snapshot("分诊状态");
assert(Math.abs(triage.entropy - 0.99) < 0.01, "分诊状态熵应约为 0.99");
assert(Math.abs(triage.percent[0] - 57.1) < 0.2, "分诊状态的第一名应约为 57.1%");

globalThis.__BN.setClear();
const clear = snapshot("清空证据");
assert(clear.entropy > 3.2 && clear.entropy < 3.32, "清空后应接近先验熵（约 3.26 bit）");
assert(clear.percent.length === 10, "清空后应显示 10 类");

globalThis.__BN.setFull();
const full = snapshot("完整病历");
assert(full.percent[0] > 99.9, "完整病历下肺栓塞应接近 100%");

globalThis.__BN.setTriage();
const back = snapshot("回到分诊");
assert(Math.abs(back.percent[0] - triage.percent[0]) < 0.01, "切换后应回到分诊状态");

if (!process.exitCode) console.log("OK");
