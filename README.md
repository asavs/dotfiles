# Dotfiles

These are my Linux dotfiles. When I open [Oh My Pi (OMP)](https://github.com/can1357/oh-my-pi) in my home directory, I get Donna, my personal secretary. I’d rather not remember which tab has the context.

> Put “show the tide beside each photo” on my board for later. Ask the surf journal lead if we already save enough location data to do that. Don’t build it yet.

I keep one board in `~/TODO.md`. Each project gets its own conversation in [Tern](https://github.com/stencil-hq/tern). The lead has the checkout and the history, so Donna can pass along just the question and bring back the answer. If I want to work through the design, I say “Put me through to the surf journal lead” and talk there instead.

Donna doesn’t write code. She knows people who do. Donna, the project leads and their workers are all OMP agents: conversations with instructions and tools. When a project question becomes implementation, its lead hands a worker the change and an acceptance check, then verifies the result before replying to Donna.

## What I’d borrow

The root of this repo represents **one user’s `~`**, not `/home`. [chezmoi](https://www.chezmoi.io/) translates the names. `dot_` adds a leading dot, `private_` restricts installed permissions, and `executable_` makes a script runnable. Nothing here is secret. [The ignore file](.chezmoiignore) keeps `tests/` and repo housekeeping out of `~`.

- [Donna’s instructions](private_AGENTS.md) → `~/AGENTS.md`. Her role applies only at home. The [starter board](create_private_TODO.md) seeds `~/TODO.md` only if it’s missing.
- [The launcher](private_dot_local/private_bin/private_executable_lead) → `~/.local/bin/lead`. It opens or focuses a [project lead](dot_omp/private_lead.md) in Tern. Use a trusted Git checkout like `~/Projects/surf-journal`, directly under `~/Projects/`, not a symlink. Stick to lowercase letters, digits, `_` and `-`, starting with a letter or digit.
- [Shared rules](dot_omp/private_agent/private_RULES.md) and [settings](dot_omp/private_agent/private_config.yml) → `~/.omp/agent/`. These affect other OMP sessions too. For one quick fact we use web search. For a comparison, [the research worker](dot_omp/private_agent/private_agents/private_research.md) gives both researchers the same question, checks where they disagree and saves a dated verdict under `~/Research/`.

## Try it in a fresh Linux account

Use a regular user with Git, Python 3, chezmoi and OMP installed. For project handoffs, run inside Tern with `tern` and `omp` available. Already use chezmoi or OMP? Back up your setup and merge the pieces you like instead.

```sh
chezmoi init https://github.com/asavs/dotfiles.git
chezmoi diff
```

Review the proposed contents and permission changes, including those to existing directories, before applying. You’ll need your own model access in OMP. I use [`@opus` at home](dot_omp/private_config.yml) and [`@neon` for leads](dot_omp/private_lead.yml). Adjust the settings and the two explicit research model IDs in `~/.local/share/chezmoi` to suit your providers, then review the diff again.

```sh
chezmoi apply --error-on-conflict && chezmoi verify
```

```sh
cd ~ && omp --allow-home
```

Say hello and ask what’s on the board. `--allow-home` keeps OMP in `~`.

**Before delegating:** workers can act as your user without an interactive prompt. Context can go to model providers, fallbacks can switch providers, and one request can incur charges for several model calls. Check your routes and spending limits first.

<details>
<summary>Approvals and personal data</summary>

Prompts aren’t a sandbox. The default `write` mode normally permits reads and writes and asks before execution. For a first chat without tools, board access or a saved session, use `cd ~ && omp --allow-home --no-tools --no-session`. Replies still need a provider. To pick another model, add `--model` with an authenticated provider/model ID.

`--approval-mode always-ask` requests confirmation for writes and execution in that interactive session only. Leads start separately. To change both defaults, set `tools.approvalMode` to `always-ask` in [the shared settings](dot_omp/private_agent/private_config.yml), check project overrides, review the diff, apply and restart both sessions. This doesn’t isolate workers.

Memory consolidation and auto-learning are off, but normal sessions can still be saved. Keep credentials, transcripts, your board and `~/Research/` notes out of Git.

</details>

<details>
<summary>Updates and recovery</summary>

Back up local edits and your board. Keep a known-good revision. Review upstream changes before pulling into the source checkout, then run `chezmoi status` and `chezmoi diff`. Apply and verify as above. Resolve conflicts rather than forcing an overwrite.

Chezmoi leaves an existing `~/TODO.md` alone, even an empty file. Clear it to keep a blank board. Deleting it can trigger a conflict on the next guarded apply. Restore personal notes from backup. To get just the starter back, run `chezmoi apply ~/TODO.md` interactively and approve that path only.

</details>

<details>
<summary>Tests and versions</summary>

Tested with chezmoi 2.75 and OMP 19.8.6. The launcher targets Tern 1.0.4. The Linux tests need Python 3.11+, `libseccomp.so.2`, Git with `worktree add --orphan` support (tested on 2.43), chezmoi and OMP. From the repo root:

```sh
python3 -B -m unittest discover -s tests -v
```

The tests use disposable homes and simulated Tern controls. No provider credentials or model calls needed.

</details>

[MIT license](LICENSE)
