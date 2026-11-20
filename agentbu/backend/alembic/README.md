# Migrations of the base

One linear chain, `0001` to `0008`, and one rule: **an applied migration is never rewritten**.

- **`0001` to `0007`** created the tables that existed before the skeleton was extracted: the first app's tables were born before
  the skeleton. They are history. They stay exactly as they are (a test compares their SHA-256), even where a table now belongs to
  one app's code. Production is at `0007` until `0008` is released.
- **`0008`** adds what the skeleton itself offers every app: the owner hand-off (`owner_handoffs`), the limits of public access
  (`public_rate_events`) and the public part of the profile (`business_profiles.public_info`). It is additive and compatible with
  `0007`.
- **An app's own new tables** do not go in this chain. They go in the app's own branch, in `<app package>/migrations/versions/`
  (`branch_labels` = the app's name, `down_revision = None`, `depends_on = "0007"` or later when it needs a base table). The
  command that runs the base chain and every installed app's branch is `python -m agentbu.migrate upgrade heads`
  (`agentbu/migrate.py`: the same arguments as `alembic`, without `-c`; the app's plugin names its folder as `migrations_dir`).
  While no app has a revision of its own, the chain has one head and `alembic upgrade head` gives the same result.
- No `DROP`, `RENAME` or `stamp` in a new revision, and never on production.

`env.py` loads every installed app (`agentbu.apps` entry points) before it reads the metadata, so each app's models are in it.
Run `alembic check` and autogenerate **from an environment where the apps are installed**. In a base-only environment `env.py`
refuses them with a message: the apps' tables would look "removed". Upgrades and downgrades work in any environment.
