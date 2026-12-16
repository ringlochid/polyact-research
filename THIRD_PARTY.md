# Software licenses and attribution

PolyAct's original software contributions in this research repository are licensed under the
[Apache License, Version 2.0](LICENSE). These include the PolyAct agent loop, scheduler and
tests, contributions to the pi harness, evaluation and analysis code, plotting scripts and
replay software. Keep [NOTICE](NOTICE) and the component licenses when distributing this tree.

The software grant excludes paper and blog text, figures, benchmark prompts, data, session
excerpts, third-party assets and other material controlled by others. Consult each source for
its terms. This release makes no additional license grant for those materials. The
[dataset](https://huggingface.co/datasets/ringlochid/polyact-run-metrics) has its own data card.

## Research harness

The baseline is [pi at the revision in PI_PIN](https://github.com/earendil-works/pi/tree/f6d0c2f9b6ffbcb00c5da52e7e88570539c78bde).
Original pi code and accompanying documentation retain the [MIT license and copyright of Mario Zechner](LICENSES/pi-MIT.txt).
PolyAct adds `packages/coding-agent/src/core/polyact/` and its tests and changes the pi CLI,
shell execution, provider requests, tests and development tooling. Those changes are distinct
from the original implementation. The AI and coding-agent workspace manifests list the applicable
licenses together. The registry install lock refers to upstream pi 1.5.2 packages. It is separate
from this source checkout. The unrelated game overlay example and its compiled assets are omitted.

[PolyAct's Harbor adapter](harbor/polyact_agent.py) modifies the
[Harbor 0.26.0 pi adapter](https://github.com/harbor-framework/harbor/blob/v0.26.0/src/harbor/agents/installed/pi.py).
It changes installation, configuration, execution and usage accounting. Harbor's
[Apache-2.0 license](https://github.com/harbor-framework/harbor/blob/v0.26.0/LICENSE)
is reproduced in [LICENSE](LICENSE).

## Components included in the source distribution

| Component | Use | Notice |
| --- | --- | --- |
| MCP TypeScript SDK 1.29.0 | OAuth code in `packages/mcp` | [MIT](packages/mcp/THIRD_PARTY_NOTICES/modelcontextprotocol-typescript-sdk.txt) |
| TypeBox 1.3.27 | Schema formats and coercion | [MIT](packages/schema/THIRD_PARTY_NOTICES/typebox-LICENSE) |
| JSON Schema Test Suite | Schema fixtures | [MIT](packages/schema/test/fixtures/json-schema-test-suite/LICENSE) |
| [OpenTUI](https://github.com/anomalyco/opentui/tree/7da92b4088aebfe27b9f691c04163a48821e49fd) | Terminal input handling and tests | [MIT](LICENSES/OpenTUI-MIT.txt) |
| [string-width](https://github.com/sindresorhus/string-width) | Grapheme width logic in `packages/tui/src/utils.ts` | [MIT](LICENSES/string-width-MIT.txt) |
| ansi-regex and strip-ansi | Terminal escape handling | [MIT notice in source](packages/coding-agent/src/utils/ansi.ts) |
| Björn Ottosson's Oklab code | Terminal colors | [MIT notice in source](packages/tui/src/oklab.ts) |
| [Marked 18.0.11](https://www.npmjs.com/package/marked/v/18.0.11) | Session viewer Markdown | [Marked and Markdown notices](LICENSES/marked.txt) |
| [marked-cjk-friendly 0.1.2](https://www.npmjs.com/package/marked-cjk-friendly/v/0.1.2) | CJK Markdown support | [MIT](LICENSES/marked-cjk-friendly-MIT.txt) |
| [highlight.js 11.9.0](https://www.npmjs.com/package/highlight.js/v/11.9.0) | Session viewer code highlighting | [BSD-3-Clause](LICENSES/highlight.js-BSD-3-Clause.txt) |

The [HTML export template](packages/coding-agent/src/core/export-html/template.html) also embeds
the viewer and library notices for standalone files. The source archive contains dependency
manifests and lockfiles. Packages fetched during installation retain their own terms. If you
redistribute bundled programs, check the files actually included in those builds.
