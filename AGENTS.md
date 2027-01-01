# Project rules

Read `DEVELOPMENT.md` ("How the docs are generated") and `CONTRIBUTING.md` before changing content. What matters most:

## Generated files: never edit by hand

`scripts/generate_docs.py` writes these; the next run overwrites a hand edit, and `.github/workflows/generated.yml`
fails the build when committed files differ from the generator output:

- `src/content/docs/` `grundschutzpp/`, `en/grundschutzpp/` (the English timeline), `rollen/`, `vergleich/`, `zielobjekte/`, `dokumente/`, `gefaehrdungen/`
- `src/data/*.json`, `public/downloads/`

Change the generator, then run it and commit both. Hand-written pages (`impressum.mdx`, `methodik/`, `befunde/`, ...)
are edited directly. Shortened meta descriptions live in `DESCRIPTION_OVERRIDES` in the generator.

The BSI's data comes only from a state released by `grundschutz-docs/catalog` (its ADR 0005 and 0006; here ADR 0022):
never read the BSI's repository directly. Running the generator needs a checkout of catalog with its full history,
next to this repository as `Grundschutz-Catalog` (or named in `GRUNDSCHUTZPP_FREIGABE_REPO`); `scripts/freigabe.py`
checks the files in `freigabe-bedarf.json` with `reader/read_freigabe.py` (a copy from catalog: never edit it here,
copy a newer version unchanged). CI rebuilds from the catalog commit in `src/data/upstream.json`. The generator
refuses to write numbers it cannot recompute by a second path (`check_*()` functions); do not weaken a check to make a
run pass.

## Numbers and legal statements

Figures about the catalog come from the generator. A figure typed into a hand-written page needs an entry in
`handwritten_claims()` in the generator; without one nothing checks it. `test_handwritten_numbers.py` tests that check.
The methodology pages (`methodik/`) take the other way: they type no catalog figure but read it from
`src/data/methodik-zahlen.json` (generator, with a second-path count in `test_methodik_zahlen.py`) or from a component.
Do not type a catalog figure into those pages; extend the JSON and its test instead.
Legal and BSI statements need a primary source (BSIG, BSI FAQ, EU text); the BSI standard 300-1 is under the BSI terms
of use, not under CC BY-SA (see the licence line in `Footer.astro`).
When a statement about the BSIG changes, read the German and the English page together against the text of the law, also for
what is missing (see `befunde/groessenunabhaengige-einrichtungen-gf-seite.mdx`).
The same goes for the methodology pages and BSI Standard 300-1: before restructuring a page, list the duties it states and check
afterwards that each one is still there (see `befunde/methodik-offenes-risiko-institutionsleitung.mdx`).

## Identifiers and cross-checks

Lessons from the wrong mapping targets (see the finding
`befunde/vergleich-falsche-ziele-nach-neuvergabe.mdx`):

- Before joining external data, find out which identifier is permanent and check it against the history of the
  source. Never assume a readable ID is stable. BSI requirement IDs have been reassigned: link requirements by
  UUID (`oscal_uuid` in the mapping, `alt-identifier` in the catalog). The `rag` repository does the same in
  `export.py`; change both together.
- For a second-path check, name the assumption both paths share. A recount that relies on the same identifier
  proves nothing about that identifier.
- After a finding, search for every place that makes the same assumption, not only the one found. The change log,
  its feed, the ID check and "Zuletzt geändert" kept comparing states by ID for two weeks after the finding on the
  mapping targets (see `befunde/aenderungsprotokoll-ueber-id-statt-uuid.mdx`). `changelog.json` format 2 compares by UUID.
- Requirement UUIDs have been stable across all catalog states since July 2026; parameter UUIDs were all reassigned
  once (2026-08-13). Neither is promised by the BSI.
- Do not just label an anomaly (a missing ID, a count that jumps). Find the cause first, or record the open
  question with a date to return to it.
- If the generator stops because mapping UUIDs disappeared or moved, review the requirements it names before
  extending `MAPPING_UUID_BEKANNT_FEHLEND` or deleting `src/data/mapping-uuids.json`.

## Before you call something done

1. `rm -rf dist && pnpm run build`, then check the exit code and that the log contains "All internal links are valid".
   The links validator reports its error after the "Completed" lines; do not cut the log with `head`.
2. Run the tests in `scripts/tests/`: `python3 -B scripts/tests/test_<name>.py`, `node --test scripts/tests/id-check.test.mjs`
   (Node 22: add `--experimental-strip-types`). The ones that read `dist/` skip silently without a build.
   The browser tests (`a11y.test.cjs`, `print.test.cjs`, ...) need Playwright and axe-core, see `ci.yml`.
3. Every new invariant gets a counter-test: break the thing on purpose and see the test fail.

## Accessibility

Target WCAG 2.2 AA, AAA where cheap. `a11y.test.cjs` runs axe on a fixed list of pages and interaction states (`STATES`) in four variants (add new pages to the list; `test_a11y_seiten.py` fails when one is missing).
Colour tokens: do not use `--sl-color-accent` for small text in the light theme (3.6:1); `--sl-color-gray-3` is tuned
for 7:1, see the comments in `src/styles/custom.css`. Wide tables and code blocks are made keyboard-reachable by
`ScrollBereiche.astro`; do not wrap them by hand.

## Content Security Policy

Every page gets a `script-src` with the hashes of its inline scripts (`scripts/csp.mjs`, ADR 0018). Do not add
inline event handlers (`onclick=...`) or scripts from other origins: the build stops. Add a listener in a `<script>`
instead. A new page type with its own scripts goes into the list in `scripts/tests/csp.test.cjs`.

## Architecture decisions

`adr/README.md` lists them with status. Add an ADR for a decision that someone would otherwise re-open.

## Git

Commit messages in English, no AI attribution trailer. Sync PRs are opened by the GitHub App `grundschutz-docs-sync`
(organisation variable `SYNC_APP_CLIENT_ID`, secret `SYNC_APP_PRIVATE_KEY` of the environment `sync`, which only
`main` may use; only the job `pr` of `sync-catalog.yml` holds it, see ADR 0017 and ADR 0022). If the
sync job fails at "Token of the sync app", the app, its installation or its key is missing ("Not Found" means not
installed): tell the maintainer and do not bypass the required checks. Read the diff before merging either way.

## Development

When starting the dev server, use background mode:

```
astro dev --background
```

Manage the background server with `astro dev stop`, `astro dev status`, and `astro dev logs`.

## Documentation

Full documentation: https://docs.astro.build

Consult these guides before working on related tasks:

- [Adding pages, dynamic routes, or middleware](https://docs.astro.build/en/guides/routing/)
- [Working with Astro components](https://docs.astro.build/en/basics/astro-components/)
- [Using React, Vue, Svelte, or other framework components](https://docs.astro.build/en/guides/framework-components/)
- [Adding or managing content](https://docs.astro.build/en/guides/content-collections/)
- [Adding styles or using Tailwind](https://docs.astro.build/en/guides/styling/)
- [Supporting multiple languages](https://docs.astro.build/en/guides/internationalization/)
