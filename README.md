<h1 align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/polyact-wordmark-dark.svg">
    <img src="assets/polyact-wordmark-light.svg" alt="PolyAct" width="300">
  </picture>
</h1>

<p align="center">A pi-based research harness for studying how coding agents share context.</p>

<p align="center">
  <a href="https://doi.org/10.5281/zenodo.25140842"><img src="https://img.shields.io/badge/Paper-345B9A?style=flat-square&amp;logo=zenodo&amp;logoColor=white" alt="Paper"></a>
  <a href="https://ringlochid.me/polyact-research/polyact_stepper.html"><img src="https://img.shields.io/badge/Stepper-1677bd?style=flat-square&amp;logo=githubpages&amp;logoColor=white" alt="Interactive replay"></a>
</p>

<p align="center">
  <a href="https://ringlochid.me/posts/how-should-agents-share-context/"><img src="https://img.shields.io/badge/Blog-0F766E?style=flat-square&amp;logo=rss&amp;logoColor=white" alt="Blog"></a>
  <a href="https://huggingface.co/spaces/ringlochid/polyact"><img src="https://img.shields.io/badge/HF%20Space-39465D?style=flat-square&amp;logo=huggingface&amp;logoColor=FFD21E" alt="HF Space"></a>
  <a href="https://huggingface.co/datasets/ringlochid/polyact-run-metrics"><img src="https://img.shields.io/badge/HF%20Dataset-334155?style=flat-square&amp;logo=huggingface&amp;logoColor=FFD21E" alt="HF Dataset"></a>
  <a href="https://github.com/ringlochid/polyact-cli"><img src="https://img.shields.io/badge/PolyAct%20CLI-24292F?style=flat-square&amp;logo=github&amp;logoColor=white" alt="PolyAct CLI"></a>
</p>

<p align="center">
  <strong>English</strong> | <a href="README.zh-CN.md">简体中文</a>
</p>

<p align="center">
  <img src="assets/overview.png" alt="The scheduler assigns work to threads and adds reviewed answers to a shared log.">
</p>

## Interactive replay

[Compare a handoff](https://ringlochid.me/polyact-research/polyact_stepper.html#pro-3) · [Follow a correction](https://ringlochid.me/polyact-research/polyact_stepper.html#dep-4)

## Results

Tasks solved by each system. Cost and time are relative to Single.
The context window is 60k tokens unless marked.

<details open>
<summary>Tasks together</summary>

| Benchmark                      | Model | Tasks | PolyAct | Single | +Subagent | Difference           |  Cost |  Time |
| ------------------------------ | ----- | ----: | ------: | -----: | --------: | -------------------- | ----: | ----: |
| SWE-Atlas QnA, 7 sessions      | Sol   |    66 |  **34** |     13 |        29 | +31.8 [+19.4, +47.5] | 2.65× | 0.54× |
| SWE-bench Pro, 5 per session   | Luna  |   240 | **207** |    119 |       121 | +36.7 [+30.0, +43.8] | 3.73× | 1.77× |
| SWE-bench Pro, 10 per session  | Luna  |   240 | **206** |     78 |        89 | +53.3 [+45.4, +61.7] | 6.57× | 2.38× |
| SWE-Atlas QnA at a 272k window | Sol   |    66 |      35 |     33 |           | +3.0 [−5.9, +15.2]   | 3.13× | 0.55× |

</details>

<details>
<summary>Tasks one by one</summary>

| Benchmark                     | Model | Tasks | PolyAct | Single | +Subagent | Difference        |  Cost |      Time |
| ----------------------------- | ----- | ----: | ------: | -----: | --------: | ----------------- | ----: | --------: |
| SWE-Atlas QnA, 7 sessions     | Sol   |    66 |      39 |     39 |        35 | 0.0 [−9.8, +12.7] | 0.53× | **0.15×** |
| SWE-bench Pro, 20 per session | Luna  |   240 | **206** |    192 |       181 | +5.8 [0.0, +11.7] | 1.87× | **0.36×** |
| SWE-bench Pro, 40 per session | Luna  |   240 | **206** |    196 |       200 | +4.2 [+0.8, +7.5] | 2.07× | **0.21×** |

</details>

<details>
<summary>Sessions with dependencies</summary>

| Repository                  | PolyAct | Single | +Subagent |
| --------------------------- | ------: | -----: | --------: |
| kitty                       |       6 |      5 |         6 |
| scapy                       |       9 |      7 |         9 |
| wp-calypso                  |       5 |      2 |         4 |
| grafana                     |       6 |      0 |         2 |
| sftpgo                      |       9 |      2 |         6 |
| k6                          |       7 |      3 |         6 |
| minio                       |       7 |      3 |         5 |
| **All seven, of 70 tasks**  |  **49** |     22 |        38 |
| Rubric items passed, of 574 |     549 |    492 |       528 |

</details>

<details>
<summary>Single tasks</summary>

| Benchmark              | Model | Tasks | PolyAct | Single | +Subagent | Difference          |  Cost |  Time |
| ---------------------- | ----- | ----: | ------: | -----: | --------: | ------------------- | ----: | ----: |
| SWE-Atlas QnA          | Sol   |    66 |      41 |     35 |           | +9.1 [0.0, +18.2]   | 1.63× | 1.31× |
| SWE-Atlas QnA          | Luna  |    75 |      21 |     15 |           | +8.0 [0.0, +16.0]   | 2.52× | 2.56× |
| SWE-bench Pro          | Luna  |   240 | **215** |    188 |           | +11.3 [+5.8, +16.7] | 2.89× | 2.10× |
| Terminal-Bench-Science | Sol   |    59 |      18 |     21 |        23 | −5.1 [−15.3, +5.1]  | 1.05× | 1.15× |

</details>

<details>
<summary>How to read the results</summary>

**Single** uses one agent with compaction. **+Subagent** adds a subagent tool adapted from pi’s example extension. All three systems use the same pi harness and medium reasoning effort. Sol and Luna refer to GPT-6.1 Sol and GPT-6 Luna.

- **Together** groups all tasks in one message. **One by one** schedules a message for each task every 30 seconds from the start, without waiting for replies. Work may start later.
- **Difference** is PolyAct minus Single in percentage points, with a 95% paired bootstrap interval. Each task ran once per condition. The intervals capture variation across tasks or sessions. They do not measure variation between reruns.
- **Cost** uses recorded API list prices and excludes grading. **Time** runs from the start of the first model call to the end of the last.
- **Sessions with dependencies** start with ten tasks together and a correction at 200 seconds. Across seven sessions, PolyAct used 1.30× the model cost and 0.67× the elapsed time of Single. These results are descriptive.

Pooling the 20- and 40-task one-by-one SWE-bench Pro sessions, PolyAct cost 2.01× as much and took 0.28× as long as **+Subagent**. This comparison uses a different baseline from the tables.

On Terminal-Bench-Science, the scheduler followed up after the first answer on 39 of 59 tasks. The score comparison was inconclusive. These experiments compare whole systems and do not isolate the contributions of concurrency, shared context or scheduling.

</details>

[Figures](figures/) · [Experiment plan](docs/experiment_plan.md) · [Design](docs/README.md)

## Verify the results

From the repository root, use Python 3.10+ to check the saved reports against these tables
and regenerate the data for Figures 3 and 4. No model access or external download is required.

```bash
python3 analysis/check_results.py
```

To recalculate scores and model costs from the [dataset](https://huggingface.co/datasets/ringlochid/polyact-run-metrics),
follow the [download and verification steps](analysis/README.md#verify-against-a-dataset-download).
Science data is aggregated by condition. Full transcripts and tool outputs are restricted.
Keep the [benchmark canary](analysis/CANARY.txt) with results and exclude them from training corpora.

## Run PolyAct

[Installation and login](docs/research-guide.md#installation) · [CLI reference](docs/research-guide.md#cli-reference)

The research harness can execute commands and edit files without approval. Use an isolated,
disposable checkout with no unrelated credentials.

## Reproduce the experiments

To preview the seven dependent sessions under all three systems without calling a model or starting Docker, run

```bash
POLYACT_DRY=1 POLYACT_CONTROLS=ssub bash harbor/experiment.sh dep:1
```

Live experiments use [Harbor](https://github.com/harbor-framework/harbor) and Docker on dedicated
Linux machines. Read the [machine setup notes](analysis/README.md#running-new-experiments)
before running any setup or benchmark commands.

## Citation

The [record DOI](https://doi.org/10.5281/zenodo.25140842) resolves to the latest version.
For a replication, also record the exact paper version, dataset revision and checkout used.

```bibtex
@misc{zhang2026polyact,
  author = {Zhang, Yunan},
  title = {{PolyAct}: Organising Many Agent Loops Around a Shared Log},
  year = {2026},
  publisher = {Zenodo},
  doi = {10.5281/zenodo.25140842}
}
```

## License

PolyAct's original software contributions use the [Apache License 2.0](LICENSE).
The [pi code](LICENSES/pi-MIT.txt) retains its original MIT license. See
[component notices and scope](THIRD_PARTY.md) for other software, data and publication materials.
