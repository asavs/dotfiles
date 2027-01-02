# dotfiles

This is my approach to a human-friendly computer experience. Donna and project managers use directories and `AGENTS.md` to separate their work. They delegate to background workers so you can keep talking.

```text
~/
├── AGENTS.md                Donna, your secretary
├── TODO.md                  what she's keeping track of
├── Downloads/               incoming queue (meant to drain)
├── Documents/               primary sources (PDFs, leases, tax forms, receipts)
├── biograph/                your personal Wikipedia, rooted at you (node 0)
│   ├── .git/                revision history
│   ├── README.md            node 0: you and links outward
│   └── AGENTS.md            Biographer (owns page structure and links)
├── Projects/                active workstreams
│   └── photo-journal/
│       ├── .git/            the project's history
│       ├── AGENTS.md        project manager's instructions
│       └── TODO.md          what's left to do
├── .omp/                    her settings, models and helpers
└── .local/share/chezmoi/    these dotfiles, a git repo
```

It runs on [Oh My Pi (OMP)](https://github.com/can1357/oh-my-pi) and [Tern](https://github.com/stencil-hq/tern), and installs with [chezmoi](https://www.chezmoi.io/).

## Quickstart

1. Get [Tern](https://stencil.so/tern) and open it.
2. Paste this in. It installs OMP, gets these files and starts Donna. It's for a fresh account, so it stops if you already use chezmoi:

   ```sh
   if [ -e ~/.config/chezmoi ] || [ -e ~/.local/share/chezmoi/.git ]; then
     echo "Nothing installed: chezmoi is already set up here. If that was for Donna, type omp."
   else
     curl -fsSL https://omp.sh/install | sh &&
     sh -c "$(curl -fsSL https://get.chezmoi.io)" -- -b ~/.local/bin init --apply --use-builtin-git=true asavs &&
     . ~/.omp/shell.sh && cd ~ && omp
   fi
   ```

Next time, just open Tern and type `omp`.

The Biographer needs Git for local revisions. If you install Git later, run `chezmoi apply` to initialize `~/biograph`. If Git has no author details, the Biographer uses a local identity in this repository only.

> On a Linux VM, keep `admin` for plain Linux maintenance (no Donna) and run the Quickstart inside a non-sudo everyday account `/home/<username>`. A draft `admin` bootstrap script lives at [`scripts/setup-vm-user.sh`](scripts/setup-vm-user.sh) (pending end-to-end test on a throwaway VM).

> [!WARNING]
> Donna and her agents run with tool prompts off by default (`approvalMode: yolo`), so they can act as you on this computer, use up your model quota, and send parts of your chats to your model provider to build memory. Run `omp config set tools.approvalMode write` if you want prompts before changes.

## How it works

### Directories

It's plain files and ordinary OMP sessions. OMP reads the instructions in the directory you start it in, so the directory decides who you're talking to.

- **Donna** is OMP running in `~`, where [`AGENTS.md`](private_AGENTS.md) tells it to be your secretary.
- **The Biographer** is OMP running in `~/biograph/`, where [`biograph/AGENTS.md`](private_biograph/create_private_AGENTS.md) maintains your personal Wikipedia rooted at [`biograph/README.md`](private_biograph/create_private_README.md) (node `0`).
- **Managers** are OMP running in a project's directory. Each one reads that project's own `AGENTS.md` plus the [shared manager instructions](dot_omp/private_lead.md), and keeps one long-running conversation. Donna opens them in their own Tern tabs and sends them messages.
- **Subagents** are temporary OMP workers that Donna and the managers start to do the work.

You'll mostly talk to Donna. Talk to a manager when you're going hard on one project.

### Boards

Donna keeps [your home board](create_private_TODO.md) in `~/TODO.md`. It shows personal commitments (`#personal`) and project goals (`#photo-journal`). Each manager keeps the steps in the project's `TODO.md`, with tags like `#design` or `#testing`. You can edit either board in Tern or as Markdown.

For example, `- [ ] Launch the photo journal #photo-journal #urgent due:2027-04-30`. `#urgent` means it needs attention now. The due date is the deadline. Use either, both or neither.

A new board has setup cards for a Linux home base, Mac and Windows. Skip the ones you don’t use. Donna checks the apps you choose from the device that will do the work. She can keep a private map of your mail and calendars without importing your inbox. Chat imports are optional. Updates leave an existing board alone.

### How work gets done

Talk through ideas and edit the board with Donna or a project manager. When you decide to do something, they give it to a worker. You can keep talking while it runs.

**Arity** limits independent attempts per assignment. By default Donna sends one worker. One [research worker](dot_omp/private_agent/private_agents/private_research.md) can check many sources. To compare up to three attempts, put `3` in `~/.omp/arity` on the machine running Donna. The [extension](dot_omp/private_agent/private_extensions/private_arity.ts) reads this preference when a session starts, including in Tern and project managers. `omp --arity 2` overrides it for one session. Missing or invalid values mean one; available models limit the actual count.

Each researcher checks sources independently. For a meeting only one worker opens your calendar and sends the authorized invitation; others get just the shared brief. Ordinary coding has one writer and optional readers. Only authorized coding trials use separate non-applying checkouts.

```mermaid
flowchart LR
    U[You] <--> D[Donna or manager]
    D -->|One assignment| T[OMP task]
    T -->|Independent work| W[One or more attempts]
    T -->|Shared account| A[One operator, optional proposals]
    W & A --> V[Verify results]
    V --> D
    V -->|Private verdict| L[(Track record)]
    L --> T
```

The operator keeps its usual tools, integrations and `/prewalk` settings. OMP keeps usage in `omp stats`. Whoever assigned the work checks results and records private verdicts in `~/Research/`. Routing favors accepted work and samples less-tested models. If automatic effort picks low, the leaderboard records low and the router gives credit to the automatic choice, not to a separate low-effort request. A good suggestion doesn't count as a successful implementation.

What I care about is the cost of work I actually accept. A cheap model that needs three rounds of fixes isn't cheap:

$$
\text{cost of accepted work} = \frac{\text{planning} + \text{doing} + \text{reviewing} + \text{fixing} + \text{escalating}}{\text{results accepted}}
$$

Existing model access and spending limits still apply. Private briefs, explicit model choices and existing batches keep their native behavior. Coding trials require non-applying isolation and an approved budget. Run identical checks on the patches before accepting one.

### Where it runs

Donna runs on your Mac or on a cloud computer, like a free Oracle ARM64 VM. The setup is the same for both. On a VM, she keeps working while your Mac is asleep. Either way, you can reach her from your phone through Tern.

This repo doesn't create the VM or connect your phone yet.

Ask for the result, not a machine. A worker can usually answer “How’s the game going?” from the board and recent changes. If it needs a fresh Windows build, it can read `ssh://` in OMP to find a suitable computer, verify the workspace and tools, and use ordinary SSH within the approved scope.

OMP lists existing OpenSSH aliases. To describe one, use the same alias as both name and host, for example `omp ssh add builder --scope user --host builder --desc "Windows, NVIDIA GPU, Tern"`. This adds a hint, not access or a guarantee that the computer is ready. No job catalogue is needed. A shell connection alone doesn't give a worker control of the signed-in desktop.

### Make it yours

Tell Donna what gets in your way. For example, ask her to make finished terminal tasks take less space. She can use [chezmoi](https://www.chezmoi.io/) to keep the change and show you what it will replace.

If the change would help others, ask Donna to prepare a patch. Use a fresh example and test it in a new home and an existing one. Share the fix, not your settings, personal pages or Git history.

### Keep it small

Models are smart. They just need a little direction and some guardrails to stay organized, so I change as little of OMP as I can. This is all Markdown and YAML, plus a few small scripts.

## Roadmap

These are automation goals, not prerequisites for using Donna. See the [starter board](create_private_TODO.md).

1. **Set up the cloud computer for you.** Donna checks what an Oracle Cloud or Google Cloud VM would cost, asks before creating it and verifies the installation.
2. **Connect your devices.** Your phone, tablet and computer reach Donna out of the box.
3. **Log in with your face.** When a website needs a password, Apple Passwords asks for Face ID on your phone or a fingerprint on your Mac. I ask for a trade, it scans my face, and it's done.
4. **Measure routing quality.** Check whether selecting models from past results improves cost per accepted task compared with a fixed lineup.
5. **Managers that prewalk.** A manager plans the work, hands it to a copy of itself, and stays free to talk to you.

[MIT license](LICENSE)
