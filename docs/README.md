# Documents

[简体中文](README.zh-CN.md) · [Research overview](../README.md) · [Reproduction guide](../analysis/README.md)

| Document | What it holds |
|---|---|
| [proposal.md](proposal.md) | The design: the problem, the concepts, what each context sees, the scheduler, the claims |
| [harness_design.md](harness_design.md) | How the harness is built on pi: what is stored, how a context is rendered, the runner, a wake of the scheduler, what happens at the window, workspaces, parameters |
| [experiment_plan.md](experiment_plan.md) | The experiment: structures, benchmarks and task sets, models, the window, sessions, which runs count, how a difference is read |
| [system_prompt.txt](system_prompt.txt) | The system prompt as the model received it, shared by the scheduler and the threads |
| [polyact_stepper.html](polyact_stepper.html) | Selected events from two recorded sessions under three systems. Online at <https://ringlochid.me/polyact-research/polyact_stepper.html>, or download it and open it in a browser; it has an English and a Chinese view |

Comments in the source and the scripts refer to these documents by section number, for example
"harness_design 3.5".


The public replay uses selected events. The original offline generator in `harbor/make_stepper.py` reads raw records and can include sensitive text. It requires an explicit `--output-dir` outside Git repositories and writes a new `private-replay.html`. Keep the output in a private, unshared directory.

Results are in the technical report and in [../analysis/](../analysis/README.md), not in these documents.
