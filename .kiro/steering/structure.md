# Repository structure

## Skeleton vs. apps

The **skeleton** owns the shared pipeline: capture, memory, idea board, generation, rule checks, calendar, and card
rendering. Apps are organized on **two levels**:

| Level | Where | What it defines |
|---|---|---|
| **Industry** = the app | `apps/<industry>/` | What goes in (photos or sources), formats, networks, card templates, prompts, industry rules, home screen |
| **Business** = data inside the app | `apps/<industry>/businesses/<business>/profile.json` | Name, voice samples, audience, topics, trusted sources, license number and state |

A **style pack** belongs to an industry. A business points to its industry's pack through `businesses.style_pack`, which
holds the industry slug (`professional-services`, `construction`). Rules live at both levels: the industry defines the
rule, the business supplies the data it needs.

Each app folder has its own style pack, card templates, home screen, README and subdomain, so it reads as an application,
not a config file.

Adding an industry takes minutes: creating `apps/<industry>/style/` triggers a **Kiro hook** that wires the new style
into the skeleton, generates its tests and sample content, and documents it in the README. The demo shows it live with a
third industry, **restaurant**.

## Layout

```
contentbu/
├── docs/
│   ├── product-brief.md          # the source brief (v2), input to steering + specs
│   └── kiro-log.md               # running build log with screenshots, written as we go
├── .kiro/
│   ├── steering/                 # product, tech, structure, testing, privacy + one per industry
│   ├── hooks/                    # new-industry auto-wiring, run tests on save, EN/ES strings check, README/write-up upkeep
│   └── specs/                    # skeleton core · capture (MCP + extension) · cards · industries · new-industry hook · (phase 2) short video
├── skeleton/
│   ├── backend/                  # FastAPI core: capture, memory, idea board, content pipeline, rules, calendar, cards
│   └── web/                      # React PWA core
└── apps/                         # one folder per industry (the two Skeleton Crew apps)
    ├── professional-services/
    │   ├── style/                # style pack: prompts, formats, networks, rules, card templates
    │   └── businesses/
    │       └── contabu/
    │           └── profile.json
    └── construction/
        ├── style/
        └── businesses/
            └── master-of-the-fixes/
                └── profile.json
```

The new-industry hook fires on creating an `apps/<industry>/style/` folder.

## Apps at a glance

- `apps/professional-services/`: sources in, text and data carousels out. LinkedIn, X. Business: ContaBu. Hard rules: no
  personalized tax advice; every number cites its source.
- `apps/construction/`: real photos in, bilingual photo posts and informative cards out. Instagram, Facebook. Business:
  Master of the Fixes. Hard rules: license number on every promotional post (CSLB in California); only real projects.
