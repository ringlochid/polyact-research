# Pi coding agent, with PolyAct

This is pi's coding agent at the commit named in [PI_PIN](../../PI_PIN), with one addition: the `polyact` command, which runs a PolyAct process (one scheduler, several threads; see [docs/proposal.md](../../docs/proposal.md) at the repository root). The rest is pi as it was, and pi's own documentation in [docs/](docs/index.md) still describes it: [interactive use](docs/usage.md), [print and JSON mode](docs/cli.md), [RPC](docs/rpc.md), and the [TypeScript SDK](docs/sdk.md).

## The `polyact` command

```bash
pi polyact --process-dir <dir> [options] <message>
```

- `--form` picks the form: `P` (scheduler and threads), `S` (a single agent), or a scheduler fixed to one behaviour: `F` (forwards to one thread), `T` (every question to a new thread that starts from its question alone).
- `--provider`, `--model`, `--thinking`, `--window`, `--max-turns` and `--max-minutes` set the model and the limits; `--question-file`, `--messages-file` and `--tasks-file` give one message, several timed messages, or several task containers instead of one directory.
- `--help` lists every option with its default.

What is said to the user goes to stdout, the progress to stderr. The exit code is 0 when done, 2 for bad arguments, 3 when the process failed, and 4 when it was stopped at a limit or interrupted. Running the command again on the same process directory continues the process. The files in a process directory are described in [harness_design.md](../../docs/harness_design.md), section 3.1.

## Development

Run the command from source, from the repository root:

```bash
node --import ./packages/coding-agent/src/experimental/source-resolver.ts packages/coding-agent/src/cli.ts polyact --help
```

PolyAct's code is in `src/core/polyact/` and its tests in `test/polyact/`:

```bash
node ../../node_modules/vitest/dist/cli.js --run test/polyact
```

## License

PolyAct contributions use [Apache-2.0](../../LICENSE). Upstream pi code retains its
[MIT license](../../LICENSES/pi-MIT.txt). See the [component notices](../../THIRD_PARTY.md).
