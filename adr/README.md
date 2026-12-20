# Architekturentscheidungen (ADR)

Eine Datei je Entscheidung, Vorlage in [0000-template.md](0000-template.md). Der Status steht in der jeweiligen Datei;
diese Übersicht nennt ihn nur, damit man nicht alle öffnen muss. Eine Entscheidung, die eine frühere ablöst, benennt sie
im Status, die frühere verweist zurück.

| Nr. | Entscheidung | Status |
|---|---|---|
| [0001](0001-separates-privates-repo-statt-ordner.md) | Separates privates Repo statt Ordner im OSS-Repo | überholt durch 0008 |
| [0002](0002-oss-basis-hosted-mehrwert-positionierung.md) | OSS als Basisversion, Hosted als kostenloser Mehrwert | überholt durch 0008 |
| [0003](0003-impressum-datenschutz-nur-hosted.md) | Echtes Impressum/Datenschutz nur im Hosted-Repo | angenommen, Umsetzung geändert |
| [0004](0004-druck-pdf-export-button-shared.md) | Druck/PDF-Export-Button als geteiltes Feature | angenommen |
| [0005](0005-vorgaenger-anforderung-alt-neu.md) | Vorgänger-Anforderung: Links statt Volltext | angenommen |
| [0006](0006-vergleichsseite-alt-neu.md) | Vergleichsseite alt↔neu und Quick-Nav | angenommen |
| [0007](0007-rollenbasierte-einstiegsseiten.md) | Rollenbasierte Einstiegsseiten | angenommen |
| [0008](0008-aufloesung-des-oss-hosted-splits.md) | Ein Repo, alles MIT | angenommen (ersetzt 0001, 0002; ein Punkt durch 0010 korrigiert) |
| [0009](0009-befunde-als-eigener-inhaltstyp.md) | Befunde als eigener Inhaltstyp | angenommen |
| [0010](0010-lizenz-fuer-eigene-texte.md) | Eigene Texte unter CC BY | angenommen |
| [0011](0011-seite-je-zielobjektkategorie.md) | Eine Seite je Zielobjektkategorie | angenommen |
| [0012](0012-dokumenten-landkarte.md) | Dokumenten-Landkarte | angenommen |
| [0013](0013-anforderungspaket-als-link-und-checkliste.md) | Anforderungspaket als Link und Checkliste | angenommen |
| [0014](0014-gefaehrdungs-ansicht.md) | Gefährdungs-Ansicht | angenommen |
| [0015](0015-verweise-zwischen-anforderungen.md) | Verweise zwischen Anforderungen | angenommen |
| [0016](0016-rueckmeldeformular.md) | Rückmeldeformular als eigener Dienst | angenommen (Dienst läuft, Seite noch nicht veröffentlicht) |
| [0017](0017-automatisierung-ueber-github-app.md) | Automatisierung über eine GitHub App statt über persönliche Tokens | angenommen |
| [0018](0018-content-security-policy-mit-hashes.md) | Content-Security-Policy mit Hashes je Seite | angenommen |
| [0019](0019-eigene-json-datei-fuer-werkzeuge.md) | Eine eigene JSON-Datei für Werkzeuge, mit UUID und festem Schema | vorgeschlagen |
| [0020](0020-suchseite.md) | Eine Suchseite mit Anforderungen als Treffern | vorgeschlagen |
| [0021](0021-befunde-aus-allen-repositorys.md) | Das Befund-Register umfasst alle Angebote der Organisation | angenommen |
| [0022](0022-daten-nur-aus-der-freigabe.md) | Die Seite liest die Daten des BSI nur aus der Freigabe von catalog | vorgeschlagen |
