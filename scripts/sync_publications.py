"""Add Crossref journal articles associated with Junsu Ha's ORCID to the site."""
import html
import json
import re
import subprocess
import unicodedata
from pathlib import Path
from urllib.parse import quote, unquote, urlencode
from urllib.request import Request, urlopen

ORCID = "0000-0002-0642-351X"
CATALOG = Path(__file__).resolve().parents[1] / "pubs-data.js"
ARRAY_START = "const publications = [\n"
SORT = "publications.sort((a, b) => Number(b.year) - Number(a.year));"


def crossref_articles():
    cursor = "*"
    while True:
        params = urlencode({"filter": f"orcid:{ORCID},type:journal-article",
                            "rows": 100, "cursor": cursor})
        request = Request("https://api.crossref.org/works?" + params,
                          headers={"User-Agent": "JunsuHaPublications/1.0 (https://junsuchem.github.io)"})
        with urlopen(request, timeout=40) as response:
            page = json.load(response)["message"]
        yield from page["items"]
        if len(page["items"]) < 100:
            return
        cursor = page["next-cursor"]


def plain(value):
    return html.unescape(re.sub(r"<[^>]+>", "", value)).strip()


def title_key(title):
    normalized = unicodedata.normalize("NFKC", plain(title)).casefold()
    return "".join(ch for ch in normalized if ch.isalnum())


def update(path, works):
    source = path.read_text()
    if source.count(ARRAY_START) != 1:
        raise ValueError("Cannot locate the publications array")
    existing = json.loads(subprocess.check_output(
        ["node", "-"], input=source + "\nconsole.log(JSON.stringify(publications));", text=True))
    dois = {unquote(pub["link"].split("doi.org/", 1)[-1]).lower() for pub in existing}
    titles = {title_key(pub["title"]) for pub in existing}
    additions = []
    for work in works:
        doi = work["DOI"].lower()
        title = plain(work["title"][0])
        key = title_key(title)
        if doi in dois or key in titles:
            continue
        if not key or not re.fullmatch(r"10\.\d{4,9}/\S+", doi):
            raise ValueError(f"Incomplete Crossref metadata for {doi}")
        year = str(int(work["published"]["date-parts"][0][0]))
        journal = html.escape(plain(work["container-title"][0]))
        names = []
        role = "Author"
        for index, person in enumerate(work.get("author", [])):
            name = person.get("name") or " ".join(filter(None, (person.get("given"), person.get("family"))))
            name = html.escape(name)
            if person.get("ORCID", "").rsplit("/", 1)[-1] == ORCID:
                name = f'<span class="me">{name}</span>'
                if index == 0:
                    role = "First author"
            names.append(name)
        additions.append(dict(journal=journal, year=year, status="", role=role,
                              title=html.escape(title), authors=", ".join(names),
                              journalFull=f"<em>{journal}</em> <strong>{year}</strong>.",
                              note="", link="https://doi.org/" + quote(doi, safe="/():;"),
                              toc=""))
        dois.add(doi)
        titles.add(key)

    if additions:
        additions.sort(key=lambda p: (-int(p["year"]), p["link"]))
        rows = json.dumps(additions, ensure_ascii=False, indent=2)[2:-2]
        source = source.replace(ARRAY_START, ARRAY_START + rows + ",\n", 1)
        if SORT not in source:
            source = source.rstrip() + "\n\n" + SORT + "\n"
        path.write_text(source)
    return len(additions)


if __name__ == "__main__":
    print(f"Added {update(CATALOG, crossref_articles())} publications.")
