# Repository structure

## Skeleton vs. apps

The **skeleton** owns the shared pipeline: capture, memory, idea board, generation, rule checks, calendar, and voice/video
rendering. A **style pack** is the only thing an app adds — its channels, content formats, prompts, visual templates, hard
rules, and networks. Two apps, same skeleton, visibly different products.

Adding a third business takes minutes: creating `apps/<business>/style/` triggers a **Kiro hook** that wires the new style
into the skeleton, generates its tests and sample content, and documents it in the README.

## Layout

```
contentbu/
├── docs/
│   ├── product-brief.md          # the source brief (input to steering + specs)
│   └── kiro-log.md               # running build log with screenshots, written as we go
├── .kiro/
│   ├── steering/                 # product, tech, structure, testing, privacy + one per style pack
│   ├── hooks/                    # new-style auto-wiring, run tests on save, EN/ES strings check, README/write-up upkeep
│   └── specs/                    # skeleton core · capture · idea board · content pipeline · style packs · media rendering
├── skeleton/
│   ├── backend/                  # FastAPI core: capture, memory, idea board, content pipeline, rules, calendar, media
│   └── web/                      # React PWA core
└── apps/                         # one folder per business (the two Skeleton Crew apps)
    ├── contabu/
    │   ├── style/                # style pack: prompts, formats, networks, hard rules, visual templates
    │   ├── config/               # app-specific config
    │   └── seed/                 # seed data for the demo
    └── master-of-the-fixes/
        ├── style/                # style pack: prompts, formats, networks, hard rules, visual templates
        ├── config/
        └── seed/
```

The new-style hook fires on creating an `apps/<business>/style/` folder.

## Apps at a glance

- `apps/contabu/` — ContaBu bookkeeping. Text-first: deadlines, explainers, data carousels. LinkedIn, X. Desktop capture
  via the extension. Hard rule: no personalized tax advice; every number cites its source.
- `apps/master-of-the-fixes/` — bilingual contractor. Visual: job-site photos, before/after, bilingual reels with
  voice-over (EN + ES). Instagram, Facebook, TikTok. WhatsApp voice notes from the job site. Hard rule: CSLB license
  number on every promotional post (California law); only real projects.
