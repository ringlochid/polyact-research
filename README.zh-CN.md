<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/polyact-wordmark-dark.svg">
    <img src="assets/polyact-wordmark-light.svg" alt="PolyAct" width="300">
  </picture>
</h1>

<p align="center">基于 pi 的研究实现，探索编程智能体如何通过共享日志协作。</p>

<p align="center">
  <a href="https://doi.org/10.5281/zenodo.25140842"><img src="https://img.shields.io/badge/Paper-345B9A?style=flat-square&amp;logo=zenodo&amp;logoColor=white" alt="论文"></a>
  <a href="https://ringlochid.me/polyact-research/polyact_stepper.html#zh"><img src="https://img.shields.io/badge/Stepper-1677bd?style=flat-square&amp;logo=githubpages&amp;logoColor=white" alt="交互回放"></a>
</p>

<p align="center">
  <a href="https://ringlochid.me/posts/how-should-agents-share-context/"><img src="https://img.shields.io/badge/Blog-0F766E?style=flat-square&amp;logo=rss&amp;logoColor=white" alt="博客"></a>
  <a href="https://huggingface.co/spaces/ringlochid/polyact"><img src="https://img.shields.io/badge/HF%20Space-39465D?style=flat-square&amp;logo=huggingface&amp;logoColor=FFD21E" alt="HF Space"></a>
  <a href="https://huggingface.co/datasets/ringlochid/polyact-run-metrics"><img src="https://img.shields.io/badge/HF%20Dataset-334155?style=flat-square&amp;logo=huggingface&amp;logoColor=FFD21E" alt="HF Dataset"></a>
  <a href="https://github.com/ringlochid/polyact-cli"><img src="https://img.shields.io/badge/PolyAct%20CLI-24292F?style=flat-square&amp;logo=github&amp;logoColor=white" alt="PolyAct CLI"></a>
</p>

<p align="center">
  <a href="README.md">English</a> | <strong>简体中文</strong>
</p>

<p align="center">
  <img src="assets/overview.png" alt="调度器给线程分派任务，审核回答并写入共享日志。">
</p>

## 交互回放

[对比任务交接](https://ringlochid.me/polyact-research/polyact_stepper.html#zh-pro-3) · [查看用户更正](https://ringlochid.me/polyact-research/polyact_stepper.html#zh-dep-4)

## 结果与代价

表中列出各自解决的任务数。模型成本和耗时均以 Single 为基准。除特别标注外，上下文窗口为 60k token。

| 条件 | 任务数 | PolyAct | Single | +Subagent | 模型成本 | 耗时 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| SWE-Atlas QnA，整组发，60k | 66 | 34 | 13 | 29 | 2.65× | 0.54× |
| 同批 QnA，整组发，272k | 66 | 35 | 33 | — | 3.13× | 0.55× |
| 同批 QnA，逐题发，60k | 66 | 39 | 39 | 35 | 0.53× | 0.15× |
| SWE-bench Pro，10 题，整组发 | 240 | 206 | 78 | 89 | 6.57× | 2.38× |
| 有依赖关系的会话，10 题，整组发 | 70 | 49 | 22 | 38 | 1.30× | 0.67× |
| Terminal-Bench-Science，单题 | 59 | 18 | 21 | 23 | 1.05× | 1.15× |

<details>
<summary>如何读表</summary>

三种方案使用相同的 pi 框架。Single 是单智能体，+Subagent 是带子智能体工具的单智能体。成本按记录的 API 标价估算，不计评分。耗时从第一次模型调用开始算到最后一次调用结束。

整组发时，一条消息包含整场会话的所有题。逐题发时，脚本计划从会话开始时起每隔 30 秒发送一条消息，不等上一题回答。实际开始处理的时间取决于队列和调度。

合并 SWE-bench Pro 每场 20 题与 40 题的逐题发结果后，PolyAct 相对 **+Subagent** 的模型成本为 2.01 倍，耗时为 0.28 倍。这组比较的分母与上表不同。

窗口大小和任务到达方式都会改变结论。QnA 整组发时，窗口从 60k 增至 272k，PolyAct 相对 Single 的解题率优势从 31.8 降至 3.0 个百分点。Science 单题结果没有显示明确优势。每个条件每题只运行一次，区间反映题目或会话的抽样变化，无法衡量重复运行的波动。七场有依赖关系的会话仅作描述性比较。

</details>

[完整结果与区间](README.md#results) · [实验方案](docs/experiment_plan.md) · [图表数据](figures/data/)

## 不调用模型，核对论文数据

在仓库根目录运行以下命令。需要 Python 3.10 或更高版本。

```bash
python3 analysis/check_results.py
```

<details>
<summary>复算范围与数据下载</summary>

脚本对照保存的配对报告检查 11 个条件，汇总 210 条依赖任务评分和四组各 67 份格式检查记录，重新生成图 3、图 4 的四个 CSV 并逐一比对。格式检查保留了一道后来从解题率比较中剔除的题目，所以有 67 份回答。

若要从数据集复算，请将同一版本的六个原始文件（`index.csv`、`science.csv`、`calls.csv.gz`、`README.md`、`CANARY.txt` 和 `SHA256SUMS`）下载到同级的 `polyact-run-metrics` 目录。从仓库根目录执行 `(cd ../polyact-run-metrics && sha256sum -c SHA256SUMS)`，确认五个文件均通过后，再运行 `python3 analysis/check_dataset.py ../polyact-run-metrics` 从三个公开数据文件复算 11 组得分、10 组有调用记录的模型成本和耗时比，以及两项补充比较。请保留[基准防污染标记](analysis/CANARY.txt)，勿将基准数据纳入训练语料。

公开数据提供选定实验的指标和调用顺序，Science 仅提供按条件汇总的统计。完整模型输出、工具输出和评分原文受限，单凭公开数据无法重做需要原文的分析。[复现范围与机器要求](analysis/README.md)

</details>

## 运行研究命令

[安装与登录](docs/research-guide.md#installation) · [命令参数](docs/research-guide.md#cli-reference) · [中文文档导航](docs/README.zh-CN.md)

**研究程序会直接执行命令、修改文件，不会逐次请求批准。** 请在隔离环境和可丢弃的项目副本中使用，移除无关凭据。发起模型请求可能产生费用。

<details>
<summary>安装与使用示例</summary>

用 Bash、Git、npm 和支持 TypeScript 类型擦除的 Node.js 22.19+。安装依赖需要联网。若 `node -p 'process.features.typescript'` 显示 `false` 或 `undefined`，请使用支持该功能的官方 Node 发行版。

```bash
git clone https://github.com/ringlochid/polyact-research.git
cd polyact-research
npm ci --ignore-scripts
npm run build:offline
POLYACT_CLI="$PWD/packages/coding-agent/dist/bundle/cli.js"
node "$POLYACT_CLI" polyact --help
(cd packages/coding-agent && node ../../node_modules/vitest/dist/cli.js --run test/polyact)
```

本地已配置 `OPENAI_API_KEY` 时，可使用下面的示例，按账户可用性替换模型。订阅用户可先从仓库根目录运行 `bash pi-test.sh`，在 pi 内执行 `/login openai-codex`，登录后退出，并把下方提供商改为 `openai-codex`。

```bash
cd /path/to/disposable-checkout
node "$POLYACT_CLI" polyact --process-dir ~/polyact-runs/first \
  --provider openai --model gpt-6-luna --window 60000 \
  "定位配置解析的入口，检查示例和测试是否与代码一致，给出文件依据。"
```

用同一个目录和相同参数发送新消息即可继续。切换实验条件时请使用新的进程目录。单智能体用 `--form S`，启用子智能体工具再加 `--subagent on`。默认窗口为 250k，论文主实验显式使用 60k。

</details>

## 复现实验

在仓库根目录预览七场有依赖关系的会话，无需调用模型或启动 Docker。

```bash
POLYACT_DRY=1 POLYACT_CONTROLS=ssub bash harbor/experiment.sh dep:1
```

真实 Harbor 实验需使用仅含所需登录信息的独立认证文件。单题适配器会把整个文件复制进任务容器。请先阅读[隔离要求](analysis/README.md#running-new-experiments)。

[上游 pi 版本](PI_PIN) · [论文引用](README.md#citation)

## 许可范围

PolyAct 自有软件贡献采用 [Apache-2.0](LICENSE)。上游 pi 代码保留 [MIT 版权与许可原文](LICENSES/pi-MIT.txt)。
论文、博客、图表、实验数据及第三方材料不在此次软件授权范围内。[第三方归属与适用范围](THIRD_PARTY.md)
