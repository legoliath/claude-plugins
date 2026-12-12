# legoliath Claude Code plugins

Small, dependency-light plugins for [Claude Code](https://code.claude.com), born from daily use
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

## Requirements

- Python 3.9 or later (the scripts use the standard library only).
- `tmux` for tmux-runner; SSH access with a key for its `--host` option.
- Chrome, Chromium, Edge or Brave for printable-pdf. Optional: `pypdf` for the checks,
  `pypdfium2` or `pdftoppm` for page previews.

## License

[MIT](LICENSE). The interview-me skill is adapted from MIT-licensed work by Addy Osmani; see
[its notice](plugins/interview-me/THIRD_PARTY_NOTICES.md).
