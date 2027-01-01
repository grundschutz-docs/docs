# Development

Back to the [README](README.md). Rules for changes are in [CONTRIBUTING.md](CONTRIBUTING.md).

[Features in detail](#features-in-detail) · [How the docs are generated](#how-the-docs-are-generated) · [Excel export](#the-excel-export) · [Tests](#tests) · [Project structure](#project-structure)

## How the docs are generated

The pages under `src/content/docs/grundschutzpp/` are generated, not
hand-written. `scripts/generate_docs.py` reads the BSI's
`Grundschutz++-resolved_catalog.json` (OSCAL) and renders Starlight MDX
from it — MDX rather than plain markdown so the generated pages can use
real components (`ControlMeta` for the obligation/level/effort pills,
`PdcaCycle`, the filter inputs) instead of bold-text metadata. It needs
`python3` and nothing from PyPI (standard library only), plus `git` for the
changelog.

The BSI's data comes only from a state released by
[`grundschutz-docs/catalog`](https://github.com/grundschutz-docs/catalog) ([`adr/0022`](adr/0022-daten-nur-aus-der-freigabe.md)).
Locally, the generator expects a checkout of catalog as the sibling directory `Grundschutz-Catalog` (or the one in
`GRUNDSCHUTZPP_FREIGABE_REPO`). Make it a full clone, not a shallow one: the changelog compares the released states,
so it needs the history. The generator reads only the files in `freigabe-bedarf.json`, each checked for size and
SHA-256 by `reader/read_freigabe.py` (`scripts/freigabe.py` writes them into a temporary folder, removed when the
run ends). The checkout must show a released state: no changes in `conformance/states/freigabe/`, and the commit
that released it on catalog's `main`; otherwise the run stops.

```sh
git clone https://github.com/grundschutz-docs/catalog.git Grundschutz-Catalog   # once, next to this repository
cd Grundschutz-Catalog && git pull
python3 ../Grundschutz-Docs/scripts/generate_docs.py
cd ../Grundschutz-Docs && pnpm run build
```

What a run writes:

- the pages under `src/content/docs/` `grundschutzpp/`, `rollen/`,
  `vergleich/`, `zielobjekte/`, `dokumente/` and `gefaehrdungen/`. Edit those in `scripts/generate_docs.py`, never in the
  `.mdx` — the next run overwrites them. `DESCRIPTION_OVERRIDES` there keeps
  a few shortened meta descriptions for search results
- `src/data/*.json` — the figures for the homepage and timeline, the
  baustein lookup, and `changelog.json`
- `public/downloads/` — the CSV files (all requirements and one per practice),
  the JSON the export page filters from, `LIZENZ.txt`, and `grundschutzpp-katalog.json`
  for tools: the same data plus the catalog's `uuid` (`alt-identifier`) per requirement,
  the group (`gruppe_id`) and the tags of each requirement, the lists of groups and tags
  (`gruppen`, `tag_verzeichnis`), the date as ISO 8601 (`stand_iso`), the own UUID of each
  parameter in `festlegungen` (`parameter_uuid`), the guidance and result specification
  (`erlaeuterung`, `ergebnis_zusatz`),
  and a `schema_version`. The BSI reassigns IDs, the UUID stays with the requirement.
  The page never loads that file (ADR 0019)

**The changelog is incremental.** `changelog.json` has one entry per BSI
commit that changed the catalog. A run only computes commits that are not in
the file yet. Without git history (shallow clone, no git repository) it says
so and leaves the file alone. The oldest version covered is 27 July 2026;
before that the catalog lived at a different path in the BSI repository.

**The generator stops a run that would publish something wrong.** Before it writes anything it checks
that every practice of the catalog has a row and a known focus (`Schwerpunkt`) in the BSI's `practices.csv`,
which orders the practices on the role pages (`check_gruppenlisten()`), that the sidebar in
`astro.config.mjs` matches the catalog (`check_sidebar()`), that no title contains characters MDX or
Markdown would interpret (`check_titel()`), and that the requirements in the BSI's mapping are still found by
their UUID (`check_mapping_uuids()`). After writing it checks the numbers on the pages
(`check_invariants()`), the export files (`check_export()`), the target object pages (`check_zielobjekte()`),
the document pages (`check_dokumente()`), the threat pages (`check_gefaehrdungen()`), the links between
requirements (`check_zusammenhang()`), the figures typed into hand-written pages (`check_handwritten_numbers()`,
registered in `handwritten_claims()`) and the changelog (`check_changelog()`) against the source, each
recomputed by a second path that does not reuse the code that produced the value (for the changelog it reads
the same git history, but flattens the whole tree instead of picking fields). A failed check ends the run with
an error, so the hourly sync opens no pull request and `generated.yml` fails. The rule and the incident behind
it are in `CONTRIBUTING.md` ("Numbers on the site"). One more check is not about numbers: `check_sync_paths()`
fails the run if the generator writes into a folder that the sync PR would not pick up.

Instead of preparing the files itself, the generator can read them from files you name
(the workflows do this, after `python3 scripts/freigabe.py catalog upstream`): `GRUNDSCHUTZPP_CATALOG`, `GRUNDSCHUTZPP_BASETHREATS`,
`GRUNDSCHUTZPP_MAPPING`, `GRUNDSCHUTZPP_TAGS`, `GRUNDSCHUTZPP_TARGETS`,
`GRUNDSCHUTZPP_DOCUMENTATION` and `GRUNDSCHUTZPP_PRACTICES` (the practices with the focus, "Schwerpunkt", that orders
them on the role pages). The variables are listed in `.github/workflows/sync-catalog.yml`.

Each run also writes `src/data/upstream.json`: the released state it read (`freigabe`, the identifier `fg1:…`), its
BSI commit and date, `fb1`, and the commit of catalog that released it (`catalog_commit`). Before writing it, the
generator checks, before it writes anything, that every input it reads is byte for byte the file of that state. The workflow
`.github/workflows/generated.yml` checks catalog out at exactly that commit on every push and pull request, runs
the generator and fails if anything differs from what is committed, including files that are missing
from the commit. That catches a hand edit of a generated page, a generator change nobody re-ran and an
overwritten `upstream.json` before the next sync would silently undo them. If it fails, run the
generator against the commit it names and commit the result.

In CI, `.github/workflows/sync-catalog.yml` runs hourly (minute 37), checks catalog out with its full history,
regenerates everything above from the released state in the job `sync` (no key), and hands the generated files
to the job `pr` (environment `sync`, main only), which opens a
pull request if anything changed — review the diff before merging (see
CONTRIBUTING.md). It opens the pull request with a token of the GitHub App
`grundschutz-docs-sync`, so CI runs on it ([`adr/0017`](adr/0017-automatisierung-ueber-github-app.md)).

On every pull request, and except `commits.yml` also on every push to `main`:

| Workflow | Jobs |
|---|---|
| `ci.yml` | `build` (production build and the tests on the built site), `excel`, `nginx`, `browser` in three groups (accessibility, layout, interaction) on the same build, `no-feedback` (build without the feedback form), `docker` (builds the image and checks what it promises) |
| `lint.yml` | `shellcheck`, `ruff`, `actionlint` (the workflow files themselves) |
| `generated.yml` | regenerates the pages from the pinned BSI commit and compares |
| `commits.yml` | commit messages |
| `lighthouse.yml` | Lighthouse, does not block |

CodeQL (default setup) scans the Actions, JavaScript/TypeScript and Python. `main` takes changes only through
pull requests that pass the required checks, for the maintainer too.

### The Excel export

The export page builds the Excel file in the browser with a small writer of
its own (`src/lib/xlsx/`, on top of `fflate`) instead of a general-purpose
library: the export needs a handful of features (several sheets, frozen rows,
autofilter, dropdowns, hyperlinks), and a general-purpose library would have
brought about 175 transitive packages. The writer is only loaded when
the button is clicked.

Excel is strict about the order of XML elements and answers a mistake with
"repair this file" and no hint what is wrong. `scripts/xlsx/verify.py`
checks a file four independent ways (the ECMA-376 schema, package
consistency, a read-back with `exceljs`, and LibreOffice), and
`scripts/xlsx/compare.py` compares every cell with the CSV the generator
wrote. Both need things that are not in this repository (the schema,
`exceljs`); the header of `verify.py` says where to get them. `compare.py`
runs in CI for every filter of the export page (`test_xlsx_filter.py`, job
`excel`, with a pinned `exceljs`); `verify.py` runs by hand.

## Tests

**Everything the CI checks, in one run:**

```bash
scripts/pruefen-lokal.sh <path to a full clone of grundschutz-docs/catalog> [--ohne-browser] [--ohne-generator]
```

It reads the catalog commit from `src/data/upstream.json`, clones your catalog clone with `--shared` into a temporary
folder and checks the commit out there (your clone is only read), prepares the checked files with `scripts/freigabe.py`,
sets the `GRUNDSCHUTZPP_*` variables from
`.github/workflows/generated.yml`, runs shellcheck, ruff and actionlint if they are installed, runs the generator and compares its output with the committed files, builds the
site, and runs every Python, Node and browser test. At the end it lists each result as ok, FEHLER or übersprungen
with the reason (no Playwright in `NODE_PATH`, no `XLSX_ORACLE_DIR`, no nginx). The generator writes into the working
tree, so the script stops before it if a generated file has uncommitted changes. `BUILD_CMD` replaces
`pnpm run build`.

The single steps:

```bash
pnpm build                                                          # some tests read the built site (dist/)
python3 -m unittest discover -s scripts/tests -p "test_*.py"
node --experimental-strip-types --test scripts/tests/*.test.mjs      # the rules in src/lib/ and scripts/csp.mjs
```

Some older tests that read `dist/` skip when it is missing; the newer ones fail instead. Others need the BSI
catalog and its documentation files (`GRUNDSCHUTZPP_CATALOG` and the other variables of the generator), `nginx`
in the `PATH`, or `exceljs` (`XLSX_ORACLE_DIR`); without them they fail with a message saying what is missing.
The tests on the feedback form compare the build with `FEEDBACK_URL` and `FEEDBACK_FORM`: run them with the
same values the build had. `test_tests_in_ci.py` fails when a test file is not called by any workflow.

### Browser tests

Some tests drive a real browser against `dist/`. They use Playwright, and the accessibility tests also axe-core. CI
installs both with pinned versions outside `package.json` (see `.github/workflows/ci.yml`); do the same locally:

```bash
pnpm build
npm install --no-save --prefix /tmp/pw playwright@1.63.0 axe-core@4.14.1
/tmp/pw/node_modules/.bin/playwright install chromium
NODE_PATH=/tmp/pw/node_modules node scripts/tests/a11y.test.cjs dist
```

If the Chromium that Playwright wants is not installed, the newer tests (`layout-rechte-leiste`, `layout-thrash`, `vorgaenger-tooltip`,
`pillen-tooltip-breite`, `reflow-320`, `target-size`, `toc-folgt`, `label-in-name`, `baustein-sprung`, `csp`) read `CHROMIUM_PATH=<program>`. The older ones (`a11y`, `print`, `banner`, `suche`, `suche-abbrechen`,
`theme-toggle`, `touch-tooltip`) do not; for those, preload a small script that sets `executablePath`:

```js
// chromium-pfad.cjs, used as: node -r ./chromium-pfad.cjs scripts/tests/a11y.test.cjs dist
const pw = require('playwright');
const launch = pw.chromium.launch.bind(pw.chromium);
pw.chromium.launch = (o = {}) => launch({ ...o, executablePath: process.env.CHROMIUM_PATH });
```

| Test | What it checks |
|---|---|
| `a11y.test.cjs` | axe-core, WCAG 2.0 to 2.2 A and AA plus best practice, light and dark, 1280 and 390 px, plus the states after interaction listed in `STATES`; the four variants run at the same time. `test_a11y_seiten.py` fails when a page is missing from its list |
| `target-size.test.cjs` | WCAG 2.5.8 in Lighthouse's desktop window (1350x940) on the pages of the Lighthouse configuration, and the export form shifted in 21 steps |
| `reflow-320.test.cjs` | no sideways scrolling at 320 and 360 px on all practice pages and one page per group |
| `pillen-tooltip-breite.test.cjs` | the page does not scroll sideways at any width from 800 to 1500 px on seven practice pages (the tooltips of the pills used to reach over the edge), and the tooltip of the rightmost pill stays inside the window when it is open |
| `layout-thrash.test.cjs` | the longest main-thread task on the largest practice pages stays under 1 s with the CPU slowed down 4x |
| `vorgaenger-tooltip.test.cjs` | the predecessor tables stand in no scroll box (not in the HTML, not built by a script), no ancestor clips the tooltip of their pills and it stays inside the window at 820 to 1500 px, the table never gets wider than its space at 320 to 1500 px, and a real scroll box that overflows is reachable by keyboard with a role and a name (one that does not overflow has no tab stop) |
| `toc-folgt.test.cjs` | the "Auf dieser Seite" list scrolls along with the page |
| `layout-rechte-leiste.test.cjs` | width and position of the right bar at five window widths |
| `export-filter-ueberlauf.test.cjs` | the filters of the export page: no text sticks out of its entry and no entries overlap at 320 to 2560 px; a counter-check without the fix must find overflow |
| `handy-menue.test.cjs` | at 320 and 390 px, pages without a sidebar have a menu with links, colour scheme and language, and the header does not cover the "Auf dieser Seite" button |
| `label-in-name.test.cjs` | WCAG 2.5.3: the accessible name of each control contains its visible text (axe runs this rule only as experimental) |
| `baustein-sprung.test.cjs` | the module field on the start page: suggestions while typing, keyboard use, nothing below it moves |
| `csp.test.cjs` | no content security policy violation on 14 page types, with search (WebAssembly), suggestions, print button and theme switch; a page with one hash removed must report one |
| `touch-tooltip`, `print`, `banner`, `theme-toggle`, `suche`, `suche-abbrechen` | the behaviour their names say |

Three traps that cost time, so that the next test does not repeat them:

- **Do not measure overflow with `isMobile`.** Chromium then widens the layout viewport to the content, so `scrollWidth` is
  never larger than `innerWidth` and the check passes without testing anything. Use a plain window of the width you mean, and
  check that `innerWidth` really is that width (`reflow-320.test.cjs` does).
- **A counter-test that blocks `*.js` blocks nothing.** Astro inlines small scripts into the HTML, so remove the `<script>` from the
  document response instead (see `TOC_GEGENPROBE` in `toc-folgt.test.cjs`).
- **A single axe run says little about rules that depend on position.** `target-size` reports the same form differently when it sits
  at another height in the window, on `main` too. `target-size.test.cjs` shifts the form in steps.

Every new invariant gets a counter-test: run the test against a build without the fix and expect it to fail.

Lighthouse runs in CI as well (`.github/workflows/lighthouse.yml`, thresholds in `.github/lighthouse/`). It does not block
the merge. The tests above are the blocking ones; Lighthouse is the wider net.

### README images

`scripts/readme-bilder.cjs` renders the four images in `.github/images/` from a finished build (`pnpm build` first), so they can
be retaken after each design change. The window frame around the start page is drawn, the page inside is real; the status bar is
hidden because it carries an end date. See the header of the script for the call.

## Project structure

```
.
├── adr/                       # architecture decisions, with the reasoning
├── design/                    # sources of the banner and the bot avatar
├── docker/                    # nginx.conf and security-headers.conf for the image
├── Dockerfile                 # build with Node, serve with nginx
├── docker-compose.yml         # generic self-hosting template
├── public/downloads/          # generated — CSV, JSON and license text of the export
├── scripts/
│   ├── generate_docs.py       # OSCAL catalog → MDX, data files, export, changelog
│   ├── csp.mjs                # content security policy for every built page (adr/0018)
│   ├── readme-bilder.cjs      # renders the README images from a build
│   ├── deploy.sh, setup-git.sh, check_bsi_milestones.py
│   ├── tests/                 # Python, Node and browser tests (see Tests)
│   └── xlsx/                  # checks for the Excel files (run by hand)
├── src/
│   ├── components/            # ControlMeta, CatalogPreview, TocFolgt, ScrollBereiche, PdcaCycle, ExportTabelle, IdCheck, Kurzlink, ZuletztGeaendert, Aenderungsprotokoll, Befund*, Methodik* (drawings, frame `MethodikAbb`), filters, header/hero/sidebar overrides (`Sidebar`, `SeitenleisteListe`: derived from Starlight's `SidebarSublist`, `test_methodik_bereich.py` checks the version)
│   ├── data/                  # generated — landing, status, bausteine, changelog (JSON)
│   ├── lib/                   # id-check.ts (the ID check's rules), anforderung-dom.ts, feed.ts, export helpers
│   ├── lib/xlsx/              # the Excel writer used by the export page
│   ├── content/docs/
│   │   ├── grundschutzpp/     # generated — the catalog, one page per practice
│   │   ├── rollen/            # generated — entry pages per role
│   │   ├── vergleich/         # generated — one page per old↔new mapping
│   │   ├── zielobjekte/       # generated — one page per target object category (see adr/0011)
│   │   ├── dokumente/         # generated — one page per document type (see adr/0012)
│   │   ├── gefaehrdungen/     # generated — one page per elementary threat (see adr/0014)
│   │   ├── befunde/           # the findings register (see adr/0009)
│   │   ├── en/                # hand-written English pages (not a catalog translation)
│   │   ├── index.mdx          # homepage
│   │   ├── methodik/          # the methodology: BSI Standard 300-1 in nine pages, drawings, glossary, cheat sheet
│   │   ├── export.mdx         # the export page
│   │   ├── aenderungen.mdx    # the changelog page
│   │   ├── rag.mdx            # the catalog as data for language models
│   │   ├── ueber.mdx          # about
│   │   ├── impressum.mdx      # legal notice template (see adr/0003)
│   │   └── datenschutz.mdx    # privacy policy template
│   ├── vendor/leaveword/      # pinned copy of the feedback widget (adr/0016)
│   └── styles/custom.css      # OKLCH palette, light + dark
├── .github/
│   ├── workflows/             # ci.yml (build and tests), lint.yml, lighthouse.yml, generated.yml, commits.yml, sync-catalog.yml (hourly catalog PR), bsi-milestones.yml
│   ├── lighthouse/            # Lighthouse thresholds and page list (mobile and desktop)
│   └── images/                # README images (see scripts/readme-bilder.cjs)
├── astro.config.mjs           # site title, sidebar, i18n, Starlight plugins
└── .env                       # SITE_NAME, operator data (see .env.example)
```

## Features in detail

The UI is German; the catalog text is the BSI's German original and is not
translated.

- **Catalog** (`/grundschutzpp/`) — every requirement, one page per practice,
  with obligation level, security level, effort, base threats and target
  object categories inline, and the BSI's topic tags (`/grundschutzpp/themen/`)
- **Roles** (`/rollen/geschaeftsfuehrung/`, `/rollen/isb/`, `/rollen/devs/`) —
  entry pages for management, ISB and developers
- **Comparison** (`/vergleich/`) — old Kompendium requirement ↔ new
  requirement, from the BSI's mapping file
- **Methodology** (`/methodik/`) — the BSI Standard 300-1 in five steps, as
  an own summary
- **Status & timeline** (`/grundschutzpp/zeitplan/`) — the BSI's milestones
- **Target object categories** (`/zielobjekte/`) — one page per category of the
  BSI hierarchy: the requirements that apply directly, and those inherited
  from the categories above (STM.2.1.4.1), with the BSI's synonyms and examples
  to find a category by the word you use for your system
- **Links between requirements** — under the labels of each requirement: the prerequisite(s) the catalog names
  (`required`), what it is a prerequisite for, and related requirements (`related`, both directions), each with a link
  (see adr/0015). The catalog gives no order of implementation; the pages don't suggest one.
- **Threats** (`/gefaehrdungen/`) — one page per elementary threat (G 0.x) with the BSI definition verbatim
  (with source), the requirements the catalog assigns to it, and a split by practice and modal verb; the
  "Gefährdungen" pill on each requirement links there. The pages say that the assignment is not a risk assessment
  (see adr/0014).
- **Documents** (`/dokumente/`) — the document types the catalog names in
  `documentation`, grouped by the BSI category, with the BSI description
  verbatim (with source) and the requirements that name each type; the
  requirement pages carry a "Dokumentiert in" pill, and each target-object
  page lists the documents its requirements name. The pages say that this is
  not evidence: `result` is the subject of the requirement
- **Export** (`/export/`) — the requirements as an Excel file or CSV, as a checklist
  (Markdown or formatted, for tickets and wikis), and every selection has an address
  (`?ziel=Webserver,Cloud-Dienste`), where a value that no longer exists is reported
  instead of silently widening the selection,
  filterable by practice, obligation level, security level, effort and target
  object category (the categories above a chosen one are included, as the
  catalog requires in STM.2.1.4.1), with columns for tracking the implementation status
  (status, "Bewertet am" = the date of your own assessment, owner, deadline, note), the
  prerequisites the catalog names ("Voraussetzungen", IDs only), a sheet **"Festlegungen"**
  (one row per parameter the catalog leaves to the organisation, e.g. "regelmäßig",
  with empty columns for your value, approval and date; the
  sheet proposes no values) and an overview of the documents the catalog names. The Excel
  file is built in the browser; nothing is sent to a server
- **ID check** (`/id-check/`) — paste or load a list of requirement IDs (or the export CSV with
  its "Bewertet am" column) and see which of them the BSI changed since a date, or since your own
  assessment date per row. It runs in the browser: the only request fetches the change data
  (`/aenderungen/ids.json`), nothing you enter is sent. It reports what changed, not whether it
  matters to you
- **Last changed** — a line under the labels of each requirement the BSI changed since the
  changelog starts ("Zuletzt geändert: date (fields)"), added in the browser from the same data
- **Module lookup** (start page) — type an old Kompendium module ID or part of its title and jump to its
  comparison page; suggestions while typing, usable by keyboard
- **Search** — full-text search (Pagefind) with a direct jump for requirement IDs; the changelog ranks below
  the catalog pages
- **Short links** — `/GC.5.1.1` redirects to the requirement (nginx, `docker/nginx.conf`; they
  don't work in `astro dev`/`astro preview`), and a "Kurzlink" button next to each requirement's
  labels copies ID, title, catalog version and the link
- **What this site is — and is not** (`/grenzen/`) — scope and limits in one page, with the links
  for ideas, needs and errors (issue templates `idea_need`, `catalog_finding`, `site_bug`)
- **Changelog** (`/aenderungen/`) — what changed in the catalog between two
  published versions, as a diff (old and new wording, changed words
  highlighted). Built from the git history of the BSI repository; it
  describes, it doesn't rate. Subscribe via RSS: `/aenderungen/feed.xml`
  (one item per published version that changed something; IDs, titles and
  counts, never the changed wording)
- **Findings** (`/befunde/`) — a public register of inconsistencies found in
  the catalog, and of this site's own mistakes. RSS: `/befunde/feed.xml` (new
  findings, and when one was reported or fixed; the fix date is a required field)
- **Data for language models** (`/daten/rag/`, before 2026-12-20 `/rag/`, which redirects) — the catalog as JSONL, see
  [Related](README.md#related)
