# dotfiles

This is my approach to a human-friendly computer experience. Idiomatic use of Unix and harness fundamentals like directories and `AGENTS.md` separates a secretary agent and per-project managers, all encouraged to spawn competing subagents.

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

### On a Mac (or existing account)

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

### On a fresh Linux VM (Oracle or Google Cloud)

Keep `admin` for plain Linux maintenance (no Donna on `admin`). Paste this into `admin` to create your non-sudo everyday account `/home/<username>`, apply system-wide VM memory caps, and install Donna into `/home/<username>`:

```sh
curl -fsSL https://raw.githubusercontent.com/asavs/dotfiles/main/scripts/setup-vm-user.sh | sudo sh -s -- <username>
```

Then connect as `<username>` in Tern (`tern remote attach <username>@<host>`) and type `omp`.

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

Every board is a `TODO.md` file, which Tern shows as a board. Donna keeps [the one in `~`](create_private_TODO.md) for your own life and anything that spans projects. Each manager keeps one in its project. You can edit any of them yourself.

### How work gets done

Donna and the managers hand work to subagents, their workers. Cheap models go first: a strong model plans, then a cheaper one builds. OMP calls that handoff `/prewalk`, and I think it's the best thing in OMP. The names in parentheses are model roles, which [the config](dot_omp/private_agent/create_private_config.yml) maps to real models.

```mermaid
---
config:
  layout: dagre
  look: classic
  flowchart:
    minNodeWidth: 0
---
flowchart TD
    subgraph X["Subagents"]
        direction LR
        A@{ shape: procs, label: "Plans<br/>(slow)" } -->|"/prewalk"| B@{ shape: procs, label: "Builds<br/>(smol)" }
        B --->|"major issue"| S["Takes over<br/>(coder)"]
        B -->|"minor<br/>issue"| B
    end
    L[(Leaderboard)]
    subgraph T["Whoever asks"]
        direction LR
        U[You] <--> D[Donna] <--> M[Manager]
        U <--> M
    end
    J@{ shape: f-circ, label: " " }
    X --- J
    T --- J
    J -->|qualitative| L
    L ~~~ X
    T -->|"TODO.md"| X
    X -->|"quantitative:<br/>time, cost"| L
    style J fill:#999,stroke:#999
```

- **Whoever asked is the judge.** Minor issues go back to the same worker. Major ones go to `coder`, a stronger model like Astra low.
- **Workers can compete.** I call the number of workers on a task its arity. One is a normal handoff. With more, they all try, and you get back the best of what they made.
- **The leaderboard keeps score.** The run gives the numbers, and whoever asked says whether it did what they wanted. Together they show which model to pick next time.

What I care about is the cost of work I actually accept. A cheap model that needs three rounds of fixes isn't cheap:

$$
\text{cost of accepted work} = \frac{\text{planning} + \text{doing} + \text{reviewing} + \text{fixing} + \text{escalating}}{\text{results accepted}}
$$

OMP already records the time and cost of every worker, in `omp stats`. Recording the verdict and picking models from the leaderboard aren't built yet. For now, [research](dot_omp/private_agent/private_agents/private_research.md) compares two models by default, and coding does only when you ask and set a spending limit.

### Where it runs

Donna runs on your Mac or on a cloud computer, like a free Oracle ARM64 VM. The setup is the same for both. On a VM, she keeps working while your Mac is asleep. Either way, you can reach her from your phone through Tern.

This repo doesn't create the VM or connect your phone yet.

### Keep it small

Models are smart. They just need a little direction and some guardrails to stay organized, so I change as little of OMP as I can. This is all Markdown and YAML, plus a few small scripts.

## Roadmap

None of this is finished yet. It's also on the [starter board](create_private_TODO.md), under Later.

1. **Set up the cloud computer for you.** The AI helps you make an account, starts a free Oracle or Google Cloud VM and installs everything on it.
2. **Connect your devices.** Your phone, tablet and computer reach Donna out of the box.
3. **Log in with your face.** When a website needs a password, Apple Passwords asks for Face ID on your phone or a fingerprint on your Mac. I ask for a trade, it scans my face, and it's done.
4. **Arity for anything.** Any number of agents on any kind of task, with the results deciding which models get used next.
5. **Managers that prewalk.** A manager plans the work, hands it to a copy of itself, and stays free to talk to you.

[MIT license](LICENSE)
