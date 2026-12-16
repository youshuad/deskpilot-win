"use strict";

const pagesMatch = location.hostname.match(/^([\w-]+)\.github\.io$/);
const project = location.pathname.split("/")[1];
if (pagesMatch && project && /^[\w.-]+$/.test(project)) {
  const repo = "https://github.com/" + pagesMatch[1] + "/" + project;
  document.querySelectorAll("[data-repo]").forEach((link) => { link.href = repo; });
  document.querySelector("[data-release]").href = repo + "/releases/latest";
  document.querySelector("[data-fork]").href = repo + "/fork";
}

const button = document.querySelector("#demo-step");
const statusText = document.querySelector("#demo-status");
const target = document.querySelector(".target-ring");
const paper = document.querySelector(".demo-text");
let step = 0;

button.addEventListener("click", () => {
  step = (step + 1) % 3;
  target.hidden = step !== 1;
  if (step === 1) {
    statusText.textContent = "建议在记事本已聚焦的编辑区输入「你好，DeskPilot」。";
    button.textContent = "确认并执行";
  } else if (step === 2) {
    paper.append(document.createElement("br"), "你好，DeskPilot");
    statusText.textContent = "演示完成。实际软件会在确认后向目标窗口发送输入。";
    button.textContent = "重新演示";
  } else {
    paper.replaceChildren("周末计划", document.createElement("br"), "写下一个想法。");
    statusText.textContent = "试试从请求建议开始。";
    button.textContent = "请求建议";
  }
});
