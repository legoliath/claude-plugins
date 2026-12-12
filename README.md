# legoliath Claude Code plugins

Small, dependency-light plugins and hooks for [Claude Code](https://code.claude.com), born from daily use
and kept because they kept being useful. French version: [README.fr.md](README.fr.md).

## Install

In Claude Code:

```
/plugin marketplace add legoliath/claude-plugins
/plugin install <name>@legoliath
```

For example `/plugin install tmux-runner@legoliath`. Install only the ones you want.

## Plugins

| Plugin | What it does |
|---|---|
| [tmux-runner](plugins/tmux-runner) | Long commands in persistent tmux sessions, locally or over SSH: run, wait for the real exit code, read new output, send keys, interrupt. Refuses to type into a busy session. Adds the `tm` command. |
| [printable-pdf](plugins/printable-pdf) | Print-ready PDFs from HTML through headless Chrome, with layout conventions for paper, automatic checks and page previews. Adds the `html2pdf` command. |
| [interview-me](plugins/interview-me) | On request, interviews you one question at a time, each with a guess, until your real intent is clear and confirmed. Adapted from addyosmani/agent-skills (MIT). |
| [web-research](plugins/web-research) | Multi-source web research with a source log, a reading ladder for pages that refuse, and a citation checker run before answering. |
| [helper-agents](plugins/helper-agents) | A read-only `researcher` subagent and an `executor` subagent for precise mechanical work, both on a cheaper model. |
| [secret-redactor](plugins/secret-redactor) | Hook: replaces passwords, API keys, tokens and private keys in Bash and Read output before Claude reads them. |
| [secret-guard](plugins/secret-guard) | Hook: refuses commands that would print a secret (password-manager dumps, `echo $TOKEN`, bare `env`, `cat .env`...) and gives the safe form. |
| [background-waits](plugins/background-waits) | Hook: moves long `sleep`s and `until`/`while` polling loops to the background instead of freezing the session. |
| [proof-before-done](plugins/proof-before-done) | Hook: sends the final answer back once when it says done without proof, leaves a point unverified, asks permission for reversible work, or gives bare addresses. English and French. |

## Requirements

- Python 3.9 or later, as `python3` for the hooks (the scripts use the standard library only).
- `tmux` for tmux-runner; SSH access with a key for its `--host` option.
- Chrome, Chromium, Edge or Brave for printable-pdf. Optional: `pypdf` for the checks,
  `pypdfium2` or `pdftoppm` for page previews.

## License

[MIT](LICENSE). The interview-me skill is adapted from MIT-licensed work by Addy Osmani; see
[its notice](plugins/interview-me/THIRD_PARTY_NOTICES.md).
