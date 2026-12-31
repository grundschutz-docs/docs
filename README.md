<picture>
  <source media="(prefers-color-scheme: dark)" srcset=".github/images/banner-dark.png">
  <img alt="Grundschutz++ Docs: search it, link it, compare it, export it. A comparison of old IT-Grundschutz requirements and their Grundschutz++ counterparts." src=".github/images/banner-light.png">
</picture>

<sub>The banner is an illustration, not a screenshot. The placeholder bars stand for requirement text.</sub>

# Grundschutz++ Docs

[What's on the site](#whats-on-the-site) · [How it stays correct](#how-it-stays-correct) · [Getting started](#getting-started) · [Self-hosting](#self-hosting) · [Development](DEVELOPMENT.md) · [Contributing](#contributing) · [License](#license)

The BSI ships its Grundschutz++ security catalog as a 92,000-line OSCAL JSON
file — built for SSP-generation tooling, unreadable by a human who just
wants to know what a control requires. This project turns that same JSON
into a site you'd actually want to read: full-text search, one link
per control, security level / effort / base threats / target object
categories shown inline, a side-by-side mapping to the old
IT-Grundschutz-Kompendium control it replaces, entry pages per role, a
summary of the BSI methodology, an Excel/CSV export, a changelog of the
catalog, dark mode, and a print-to-PDF per topic area.

This is an unofficial, independent project — not affiliated with,
endorsed by, or produced by the Bundesamt für Sicherheit in der
Informationstechnik (BSI).

<p align="center">
  <a href="https://grundschutz-docs.de">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/images/home-dark.png">
      <img alt="Start page of grundschutz-docs.de: the headline 'Grundschutz++, lesbar aufbereitet', a search field for the catalog (it also finds old Kompendium IDs), an excerpt of the BSI's raw OSCAL entry for a requirement above and the readable page it becomes below, plus the key figures of the catalog" src=".github/images/home-light.png" width="860">
    </picture>
  </a>
  <br>
  <sub>The start page: a catalog search that also finds old Kompendium IDs, and an excerpt of the BSI's raw OSCAL entry above, the readable page it becomes below. German UI, English landing page at <a href="https://grundschutz-docs.de/en/">/en/</a>. The window frame is drawn; the page inside is the real site, rendered by <code>scripts/readme-bilder.cjs</code>.</sub>
</p>

<p align="center">
  <a href="https://grundschutz-docs.de/vergleich/">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset=".github/images/comparison-dark.png">
      <img alt="A comparison page: old IT-Grundschutz requirements in the left column, the relationship type as a coloured badge in the middle, the matching Grundschutz++ requirements with links on the right" src=".github/images/comparison-light.png" width="520">
    </picture>
  </a>
  <br>
  <sub>The comparison: each old sub-requirement next to its Grundschutz++ counterpart, with the relationship type from the BSI's mapping file (which the BSI marks as a draft; the site says so).</sub>
</p>

## What's on the site

The UI is German; the catalog text is the BSI's German original and is not translated.

| Area | What you get |
|---|---|
| [Catalog](https://grundschutz-docs.de/grundschutzpp/) | every requirement with its own link, obligation level, security level, effort, threats and target objects |
| [Comparison](https://grundschutz-docs.de/vergleich/) | old Kompendium requirement next to its successor, from the BSI's mapping file |
| [Target objects](https://grundschutz-docs.de/zielobjekte/), [documents](https://grundschutz-docs.de/dokumente/), [threats](https://grundschutz-docs.de/gefaehrdungen/) | the catalog seen from your systems, your documents and the elementary threats |
| [Export](https://grundschutz-docs.de/export/) | Excel, CSV or checklist for the selection you need |
| [Changelog](https://grundschutz-docs.de/aenderungen/) and [ID check](https://grundschutz-docs.de/id-check/) | what the BSI changed, also for your own list of IDs |
| [Methodology](https://grundschutz-docs.de/methodik/), [timeline](https://grundschutz-docs.de/grundschutzpp/zeitplan/), roles | BSI Standard 300-1 in five steps, milestones, entry pages for management, ISB and developers |
| [Findings](https://grundschutz-docs.de/befunde/) | inconsistencies in the catalog and this site's own mistakes, in public |

Every feature in detail: [DEVELOPMENT.md](DEVELOPMENT.md#features-in-detail).

## Why this exists

There's already a community-built viewer for the catalog with more visual
firepower than this site aims for — graphs, diagrams. This one is going
for something different: a clean, modern reading experience — searchable,
linkable, comfortable to sit down with. The BSI's catalog content stays
CC BY-SA, exactly as licensed; the code here is MIT.

Past that, the pilot catalog is JSON-first by design — built for tooling
and SSP generation, not for reading. Keeping it current here means running
the generator against the upstream source automatically, not
hand-transcribing it once and letting it rot.

For tools there is `public/downloads/grundschutzpp-katalog.json`: the same
rows as the export, plus the catalog's `uuid` per requirement (it survives
the BSI renumbering IDs), the group and the tags of each requirement, the list of groups and the tag
list (`tag_verzeichnis`), the date as ISO 8601 (`stand_iso`), the UUID of each parameter
(`parameter_uuid` in `festlegungen`), the implementation guidance and the result
specification of each requirement (`erlaeuterung`, `ergebnis_zusatz`), and a
`schema_version`. New fields may appear at any
time. Removing, renaming or re-meaning a field raises `schema_version`. The
file name and the `uuid` stay. The shape is described by
`public/downloads/grundschutzpp-katalog.schema.json` (JSON Schema, Draft
2020-12). What the BSI changes in its source is outside this promise (ADR 0019, "Zusage").

Reading the catalog this closely also surfaces places where it doesn't add
up — overlapping requirements, mappings that don't quite hold, missing
cross-references. Those findings get published too, in a public register
(`/befunde/`) — fact, interpretation, or observation, each labeled as
such, with a status from open to fixed. The site's own bugs go in the same
register, in the same format: a register that only points outward is an
instrument, not a register.

Two tools go with the reading. The export puts the requirements into a table
with columns for status, responsible person and deadline. The changelog
shows what changed between two published versions of the catalog: the
commit messages for those versions mostly read "publish rolling artifacts"
and don't say what changed, so the changelog compares the versions
themselves.

## How it stays correct

A reference site is only useful if you can rely on it. What keeps this one
right, and what checks that:

- **The figures are computed twice.** The generator recounts requirements,
  threats, documents, target objects, cross-references, the export and the
  changelog a second, independent way and stops with an error when the two
  disagree. A figure typed into a hand-written page is registered and
  checked the same way.
- **Stable identifiers.** The BSI has reassigned requirement IDs before
  ([finding](https://grundschutz-docs.de/befunde/vergleich-falsche-ziele-nach-neuvergabe/)),
  so the comparison joins requirements by their UUID, not by their readable
  ID. The generator stops when mapped UUIDs disappear.
- **No hand edits to generated pages.** CI regenerates the site from the
  pinned upstream commit and fails when the committed pages differ.
- **Catalog updates are reviewed, not just merged.** A job, scheduled hourly,
  opens a pull request when catalog releases a new state of the BSI catalog
  ([`adr/0022`](adr/0022-daten-nur-aus-der-freigabe.md)), from a GitHub App rather
  than a personal token ([`adr/0017`](adr/0017-automatisierung-ueber-github-app.md)).
  It goes through the same checks as any other change.
- **Tests that have been seen failing.** A new check is first run against a
  build without the fix, to see it fail. Browser tests cover accessibility
  (axe, WCAG 2.0 to 2.2 A and AA, light and dark, desktop and phone width),
  layout down to 320 px and the interactive parts.
- **A protected main branch.** No direct pushes, for the maintainer neither:
  every change needs a pull request that passes all required checks. Deploys
  are built from a commit on main, not from a working copy.
- **A short supply chain.** GitHub Actions are pinned to commits and base
  images to digests, Dependabot proposes updates, CodeQL and actionlint scan
  the code and the workflows.
- **Strict headers.** HSTS, and a content security policy whose `script-src`
  lists the hash of every inline script on each page
  ([`adr/0018`](adr/0018-content-security-policy-mit-hashes.md)).
- **Mistakes in public.** Errors in this site go into the same
  [findings register](https://grundschutz-docs.de/befunde/) as problems in
  the catalog, with cause and fix.

How the checks work in detail: [DEVELOPMENT.md](DEVELOPMENT.md#how-the-docs-are-generated).

## Hosted instance

A hosted instance is live at [grundschutz-docs.de](https://grundschutz-docs.de)
— free to use, no setup required. It runs **this** code: there is no
separate tier, no feature held back, nothing you can't run yourself. The
convenience is the hosting, not a different version of the site.

An earlier plan split the project into this repo plus a closed-source
"hosted" layer with richer components. That split was dissolved after a
day — the components live here now, under MIT like everything else. The
reasoning, including what it cost and why it was wrong, is in
[`adr/0008`](adr/0008-aufloesung-des-oss-hosted-splits.md).

## Status

The upstream catalog is being phased in alongside the existing
IT-Grundschutz-Kompendium, on a multi-year timeline (pilot, public
presentation, optional certification, eventual full replacement). The
site tracks whatever the catalog looks like at build time — see the
in-site "Status & Zeitplan" page for the current phase and dates, and the
changelog for what has changed in the catalog itself.

## Getting started

```sh
pnpm install
pnpm run dev      # http://localhost:4321
pnpm run build    # production build to ./dist/
pnpm run preview  # preview the production build locally
```

Requires the pnpm version pinned in `package.json` (`packageManager`).
Site name and operator data (imprint, privacy policy) come from `.env`, see
`.env.example`. Analytics (Plausible) is only included if
`PLAUSIBLE_SCRIPT_URL` is set.

### Self-hosting

```sh
docker compose up -d   # http://localhost:8080
```

The `Dockerfile` builds the site with Node and serves the result with nginx
(`docker/nginx.conf`). `.env` is read at build time, so changing it means
rebuilding the image. The generated pages are committed, so the build needs
neither Python nor access to the BSI catalog.

The image is based on `nginx-unprivileged`: nginx runs as user 101 instead of
root and listens on **port 8080** (an unprivileged user may not bind ports
below 1024). If you put a reverse proxy in front, point it at port 8080; with
the old image this was port 80, so a port mapping like `"8080:80"` or a Traefik
label `loadbalancer.server.port=80` has to become `8080`. nginx adds security
headers to every response (`docker/security-headers.conf`), including HSTS
(`Strict-Transport-Security`, without `includeSubDomains` or `preload`). Browsers
ignore HSTS over plain HTTP; behind your own TLS proxy it applies to your host,
so remove the line there if you do not want it.

Every page also carries a content security policy (`scripts/csp.mjs`) that
allows only its own inline scripts, scripts from the site itself, Plausible if `PLAUSIBLE_SCRIPT_URL` is set
and the feedback service if `FEEDBACK_URL` is set. If you add a script from
another origin or an inline handler such as `onclick`, the build stops and says
which page has it.

The short links (`/GC.5.1.1`) are a `map` plus one `location` in `docker/nginx.conf`, one rule per
practice. `scripts/tests/test_nginx.py` starts a real nginx and checks every practice of the catalog,
so a practice the BSI adds turns the test red until the map has it.

## Development

How the pages are generated and checked, the Excel export, tests and project structure are in
[DEVELOPMENT.md](DEVELOPMENT.md). Architecture decisions with their reasoning are in [`adr/`](adr/README.md).

## Contributing

Non-code input counts too — a different reading of a requirement, a gap,
an open question; see `CONTRIBUTING.md` for the low-friction way in. The
same file covers what's expected in a PR (build must pass, generator
changes need an actual run and diff review, check both color schemes and
both mobile/desktop layouts); `CODE_OF_CONDUCT.md` has the community
expectations.

## Related

- [`grundschutz-docs/catalog`](https://github.com/grundschutz-docs/catalog):
  checked, versioned facts from the catalog. A form guard stops when the BSI
  changes the shape of its data, two independent readers must agree byte for
  byte, and releases can be verified by anyone.
- [`grundschutz-docs/rag`](https://github.com/grundschutz-docs/rag): the
  catalog as data for language models, for people who want to build their
  own search or assistant on it: one requirement per line as JSONL, plus a
  small Qdrant indexing script.

## What's next

The site is maintained: it follows the BSI catalog and keeps its
dependencies current. New features are added when there is a concrete
need, so please open an issue and describe yours (see `CONTRIBUTING.md`).

Currently on the list, without promises:

- A shorter way from an old Kompendium module to an export of its
  successor requirements
- A sheet in the Excel export mapping old to new requirements, once the
  BSI's mapping file is no longer marked as a draft

On request: requirement packages per target object category as files under
stable addresses.

Not planned for now: an English translation of the catalog. The English
pages are hand-written for foreign companies operating in Germany.

## License

- **Code**: MIT — see `LICENSE`, except `reader/read_freigabe.py`.
- **`reader/read_freigabe.py`** is an unchanged copy from
  [`grundschutz-docs/catalog`](https://github.com/grundschutz-docs/catalog), Copyright (c) 2026 Bruno Deanoz,
  under the Apache License 2.0; its text is in [`LICENSES/Apache-2.0.txt`](LICENSES/Apache-2.0.txt).
- **Arrow font**: `src/assets/fonts/pfeile.woff2` is drawn by `design/pfeile-schrift.py`; both are MIT.
- **Where the catalog comes from**: the site is built from a state of the BSI's catalog that
  `grundschutz-docs/catalog` released; `src/data/upstream.json` names it (`freigabe`, the BSI commit, `fb1`).
- **Catalog content** (the Grundschutz++ text rendered under
  `src/content/docs/grundschutzpp/`): CC BY-SA 4.0, © BSI-Bund, per the
  upstream catalog's own license. This site's generated pages inherit that
  license from their source.
- **Files and pages derived from the catalog** (the export under
  `public/downloads/`, the Excel file the export page builds, and the
  changelog): they contain catalog text, so they are CC BY-SA 4.0 too. The
  attribution, the license and the note that they are modified are in the
  files themselves (`LIZENZ.txt`, the info sheet of the Excel file, the
  source column) and not only on the web page.
- **Every page** carries one line in the footer with the catalog's author, license, source and the
  note that it is modified (on `/methodik/` the line names the BSI's terms of use instead).
  `scripts/tests/test_lizenzzeile.py` checks the built site.
- **The page on the BSI Standard 300-1** (`/methodik/`): an own summary. The
  source is © BSI and is not under CC BY-SA; the BSI's
  [terms of use](https://www.bsi.bund.de/DE/Service/Nutzungsbedingungen/Nutzungsbedingungen_node.html)
  apply to it. The old IT-Grundschutz-Kompendium is not reproduced: the
  comparison pages and the export only name its requirement IDs and link to
  the BSI's PDFs.
- **Original text** (the findings register under `src/content/docs/befunde/`,
  and the ADRs under `adr/`): CC BY 4.0 — a content license fits prose
  better than a software license does, see [`adr/0010`](adr/0010-lizenz-fuer-eigene-texte.md).

The BSI-OSCAL catalog itself follows [OSCAL](https://pages.nist.gov/OSCAL/),
a standard originating from NIST that the BSI adopted rather than building
a proprietary format.
