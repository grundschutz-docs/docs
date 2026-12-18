import type { APIRoute } from 'astro';
import data from '../../data/changelog.json';
import { changelogFeed, type Eintrag } from '../../lib/feed';
import { anforderungHref, heutigeId } from '../../lib/orte';

// Links folgen der UUID an die heutige Stelle der Anforderung.
const ort = (a: { uuid?: string }) => {
	const id = heutigeId(a.uuid);
	const href = id ? anforderungHref(id) : undefined;
	return id && href ? { id, href } : undefined;
};

export const GET: APIRoute = ({ site }) =>
	new Response(changelogFeed(data.eintraege as unknown as Eintrag[], site!.href, ort), {
		headers: { 'Content-Type': 'application/rss+xml; charset=utf-8' },
	});
