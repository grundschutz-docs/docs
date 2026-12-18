import type { APIRoute } from 'astro';
import changelog from '../../data/changelog.json';
import katalog from '../../../public/downloads/grundschutzpp-anforderungen.json';
import type { Aenderung, IdDaten, Markierung, Umbenennung } from '../../lib/id-check';
import { tag } from '../../lib/datum';
import { praktikenJeId } from '../../lib/orte';

// Die Daten für den ID-Check (/id-check/): je Anforderung, was das BSI wann geändert hat. Alles stammt aus
// src/data/changelog.json und dem Katalog-Export, nichts wird gerechnet oder bewertet. Der Check selbst
// läuft im Browser; diese Datei ist der einzige Abruf, und sie enthält keine Angaben der Nutzenden.
type Eintrag = {
	commit: string;
	veroeffentlicht: string;
	aenderungen: { id: string; titel: string; praktik: string; felder: { name: string }[] }[];
	neu: (string | { id: string })[];
	entfernt: (string | { id: string })[];
	umnummeriert?: { alt: string; neu: string }[];
};

const idVon = (x: string | { id: string }) => (typeof x === 'string' ? x : x.id);

export const GET: APIRoute = () => {
	const daten: IdDaten = {
		stand: changelog.stand,
		beginn: tag(changelog.basis.veroeffentlicht),
		ids: (katalog.anforderungen as { id: string }[]).map((a) => a.id),
		aenderungen: {},
		neu: {},
		entfernt: {},
		umnummeriert: {},
		umnummeriertZu: {},
		// Praktik je heutiger ID, für die Links des Checks (nicht aus dem Präfix: RISK.1.x stehen in RRM/RBT).
		praktik: praktikenJeId(),
	};
	// Stelle in zeitlicher Reihenfolge: Zwei Stände desselben Tages (13.08.2026) sind sonst nicht zu unterscheiden.
	const zeitlich = [...(changelog.eintraege as unknown as Eintrag[])].sort((a, b) => Date.parse(a.veroeffentlicht) - Date.parse(b.veroeffentlicht));
	const pos = new Map(zeitlich.map((e, i) => [e.commit, i]));
	const marke = (e: Eintrag): Markierung => ({ datum: tag(e.veroeffentlicht), commit: e.commit.slice(0, 7), pos: pos.get(e.commit) });
	const merke = (ziel: Record<string, Markierung[]>, id: string, e: Eintrag) => (ziel[id] ??= []).push(marke(e));

	for (const e of changelog.eintraege as unknown as Eintrag[]) {
		for (const u of e.umnummeriert ?? []) {
			const schritt: Umbenennung = { ...marke(e), alt: u.alt, neu: u.neu };
			(daten.umnummeriert![u.alt] ??= []).push(schritt);
			(daten.umnummeriertZu![u.neu] ??= []).push(schritt);
		}
		for (const a of e.aenderungen) {
			const eintrag: Aenderung = {
				...marke(e),
				titel: a.titel,
				praktik: a.praktik,
				felder: a.felder.map((f) => f.name),
			};
			(daten.aenderungen[a.id] ??= []).push(eintrag);
		}
		e.neu.forEach((x) => merke(daten.neu, idVon(x), e));
		e.entfernt.forEach((x) => merke(daten.entfernt, idVon(x), e));
	}
	return new Response(JSON.stringify(daten), { headers: { 'Content-Type': 'application/json; charset=utf-8' } });
};
