# Dotfiles

Opinionated Linux dotfiles for [Oh My Pi (OMP)](https://github.com/can1357/oh-my-pi) and [Tern](https://github.com/stencil-hq/tern), managed with [chezmoi](https://www.chezmoi.io/).

Start OMP at home and meet **Donna**, a personal secretary. Start in a Git checkout and work with that project's instructions instead. In Tern, Donna can open a separate conversation for each project and bring an answer back without making you switch tabs.

> “Ask the surf journal team what it would take to show the tides beside each photo. Don't change anything yet.”

This repository supplies configuration, prompts, a starter board and a project launcher. It doesn't install the applications, create cloud resources, supply model access or configure a voice assistant.

## Try it in a fresh Linux account

Use an unprivileged account with Git, Python 3, chezmoi and OMP installed. For project handoffs, run inside a Tern window with the `tern` and `omp` commands available. The setup was tested with chezmoi 2.75 and OMP 19.8.6. The launcher targets Tern 1.0.4.

1. Review the [home instructions](home/private_AGENTS.md), [shared rules](home/dot_omp/private_agent/private_RULES.md) and [model routes](home/dot_omp/private_agent/private_config.yml). Home defaults to `@opus`, project leads to `@neon`. These are preferences, not subscriptions. Set up your own provider access in OMP. If you don't have those models, choose available ones before use. Research also [names two models explicitly](home/dot_omp/private_agent/private_agents/private_research.md).
2. Clone this repository into `~/.local/share/chezmoi`. Its `.chezmoiroot` selects only `home/`. If you already use chezmoi or have OMP configuration, **don't replace it**. Back it up and merge the files you want into your own source instead.
3. Review what will change before applying:

   ```sh
   chezmoi init
   chezmoi diff
   ```

   Check the proposed contents and permission changes, including those to existing directories. Then install:

   ```sh
   chezmoi apply --error-on-conflict && chezmoi verify
   ```

4. Start a conversation at home. `--allow-home` keeps OMP from switching to a temporary directory. For a first conversation without tools or a saved transcript:

   ```sh
   cd ~ && omp --allow-home --no-tools --no-session
   ```

   That preview still needs a model provider for replies, but without tools Donna can't read or update `~/TODO.md`; she can explain setup and help you plan a first request from the conversation. Before you have provider access, you can review and apply these files and edit the board as plain Markdown. For ordinary work, use `cd ~ && omp --allow-home`. For a different model, add `--model` with an authenticated provider/model ID.

## What changes

- `~/AGENTS.md` gives Donna her role. Outside Git, OMP can also discover this file below home; the instructions scope the role to home itself.
- `~/.omp/agent/` supplies user-wide settings, worker definitions and rules. These affect other OMP sessions too. `~/.omp/config.yml` selects the home defaults.
- `~/.local/bin/lead` opens or focuses a project in Tern using `~/.omp/lead.md` and `~/.omp/lead.yml`. Use a trusted Git checkout directly under `~/Projects/`, for example `~/Projects/surf-journal`. Ask Donna to put you through for a direct conversation, or ask her to relay a question. The launcher expects lowercase names with digits, underscores or hyphens, not symlinks.
- `~/TODO.md` starts from the public seed [`home/create_private_TODO.md`](home/create_private_TODO.md) when the path is missing. Chezmoi leaves any existing `~/TODO.md` alone, even an empty file, and won't track your edits for updates; clear its contents to keep an empty board. Deleting it can cause a conflict with `chezmoi apply --error-on-conflict`. To deliberately restore a missing starter, choose the overwrite for that path in interactive `chezmoi apply`, not a global `--force`. The seed has no account data. `~/Research/` is created as needed. Keep personal working files outside the checkout. The `private_` prefix in chezmoi controls installed permissions; **it does not hide repository contents**.

## Trust and cost

Prompts guide behavior. They aren't a sandbox. OMP's `write` mode normally allows reads and file writes and prompts for execution. Workers can act under your account without an interactive prompt. Only use trusted checkouts, review permissions, and keep credentials out of Git.

`--approval-mode always-ask` asks before writes and execution in **that interactive session only**. Project leads launch separately. To make that the default for both Donna and leads, set `tools.approvalMode` to `always-ask` in [the shared source](home/dot_omp/private_agent/private_config.yml), review `chezmoi diff`, apply, then restart both sessions. Check project overrides too. This setting doesn't sandbox workers.

Requests can send context to model providers and incur charges. Multi-source research can use two researchers plus a reviewer. Fallbacks can switch providers. Review model choices and spending controls before delegating. Memory consolidation and auto-learning are off by default; ordinary OMP sessions can still be saved.

## Updates and tests

Keep a known-good revision and back up local changes. Review upstream changes in the source checkout before you pull them. Run `chezmoi status` and `chezmoi diff` before applying, then `chezmoi apply --error-on-conflict && chezmoi verify`. Resolve conflicts rather than forcing an overwrite.

From the repository root, run `python3 -B -m unittest discover -s tests -v` on Linux with Python 3.11+, `libseccomp.so.2`, Git with `worktree add --orphan` support (tested on 2.43), chezmoi and OMP. Tests use disposable homes and simulated Tern controls. They don't require provider credentials or make model calls.

[MIT license](LICENSE)
