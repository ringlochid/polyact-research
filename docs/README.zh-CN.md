# 研究文档导航

[中文首页](../README.zh-CN.md) · [English](README.md) · [论文](https://doi.org/10.5281/zenodo.25140842)

| 想了解的问题 | 从哪里开始 |
| --- | --- |
| 调度器如何决定下一步，线程能看到哪些内容？ | [设计提案](proposal.md)、[原型实现说明](harness_design.md) |
| 模型收到了哪些共同指令？ | [实验系统提示词](system_prompt.txt) |
| 用户中途修改要求会怎样？ | [中文交互回放](https://ringlochid.me/polyact-research/polyact_stepper.html#zh) 或 [离线版](polyact_stepper.html) |
| 为什么选这些对照组，怎样计算结果？ | [实验计划](experiment_plan.md)、[结果表](../README.md#results) |
| 想用已公开的数据核对数字？ | [离线核对](../README.zh-CN.md#不调用模型核对论文数据)、[分析脚本](../analysis/README.md) |
| 想试用交互式产品？ | [Rust CLI](https://github.com/ringlochid/polyact-cli) |

原始设计稿和实验计划以英文保存，代码注释中的章节号对应这些版本。回放展示从实验中选出的事件，未包含完整上下文或原始工具输出。

原始记录生成器 `harbor/make_stepper.py` 仅供私下研究。必须用 `--output-dir` 指定 Git 仓库以外的私有目录。生成的 `private-replay.html` 可能含有敏感内容，请勿分享或部署。
