"""Jedes Basis-Image im Dockerfile ist auf einen Digest gepinnt, nicht nur auf einen Tag.

Ein Tag wie node:22-slim zeigt laufend auf neue Bytes. Ohne Digest baut der Server ein anderes Image als das,
das die CI eben getestet hat, und ein uebernommenes Image auf Docker Hub kaeme ungeprueft in den Build.
Gleicher Gedanke wie test_actions_gepinnt.py fuer die GitHub Actions.
"""
import re
import unittest
from pathlib import Path

DOCKERFILE = Path(__file__).resolve().parent.parent.parent / "Dockerfile"
FROM = re.compile(r"^FROM\s+(?:--platform=\S+\s+)?(\S+)", re.M | re.I)


def probleme(text):
    out = []
    stufen = set(re.findall(r"^FROM\s+\S+\s+AS\s+(\S+)", text, re.M | re.I))
    for image in FROM.findall(text):
        if image in stufen or image == "scratch":
            continue  # eine fruehere Stufe desselben Dockerfiles
        if not re.search(r"@sha256:[0-9a-f]{64}$", image):
            out.append(f"{image}: kein Digest")
        elif ":" not in image.split("@")[0]:
            out.append(f"{image}: Tag fehlt (fuer Menschen und Dependabot)")
    return out


class ImagesGepinnt(unittest.TestCase):
    def test_dockerfile(self):
        text = DOCKERFILE.read_text(encoding="utf-8")
        self.assertGreaterEqual(len(FROM.findall(text)), 2, "Muster findet die FROM-Zeilen nicht mehr")
        self.assertEqual(probleme(text), [])

    def test_gegenprobe(self):
        self.assertEqual(len(probleme("FROM node:22-slim AS build\n")), 1)
        self.assertEqual(len(probleme("FROM node@sha256:" + "a" * 64 + "\n")), 1)
        self.assertEqual(probleme("FROM node:22-slim@sha256:" + "a" * 64 + " AS build\nFROM build\n"), [])


if __name__ == "__main__":
    unittest.main()
