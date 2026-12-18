"""Build and refresh the Anime Vault catalog.

`build_from_csv` turns the scraped CSV into data.json.
Running this file checks the first five home pages and merges new posts.
"""

from __future__ import annotations

import csv
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_PATH = ROOT / "data.json"
CSV_PATH = ROOT / "catalog.csv.csv"
ALT_CSV_PATH = ROOT / "catalog.csv"
HOME = "https://www.rareanimes.foo/home/"
PAGE_COUNT = 5
USER_AGENT = "AnimeVaultCatalog/1.0 (+https://github.com/anime_vault)"

# Longer phrases are matched first so "my-hero-academia" wins over shorter stems.
KNOWN = [
    ("my-hero-academia", "My Hero Academia"),
    ("spy-x-family", "Spy x Family"),
    ("attack-on-titan", "Attack on Titan"),
    ("shingeki-no-kyojin", "Attack on Titan"),
    ("jujutsu-kaisen", "Jujutsu Kaisen"),
    ("demon-slayer", "Demon Slayer"),
    ("kimetsu-no-yaiba", "Demon Slayer"),
    ("chainsaw-man", "Chainsaw Man"),
    ("solo-leveling", "Solo Leveling"),
    ("detective-conan", "Detective Conan"),
    ("case-closed", "Detective Conan"),
    ("mighty-morphin", "Power Rangers"),
    ("power-rangers", "Power Rangers"),
    ("tom-and-jerry", "Tom & Jerry"),
    ("tom-jerry", "Tom & Jerry"),
    ("scooby-doo", "Scooby-Doo"),
    ("scooby", "Scooby-Doo"),
    ("super-dragon-ball", "Dragon Ball"),
    ("dragon-ball", "Dragon Ball"),
    ("crayon-shin-chan", "Shin-chan"),
    ("shin-chan", "Shin-chan"),
    ("shinchan", "Shin-chan"),
    ("doraemon", "Doraemon"),
    ("ben-10010", "Ben 10"),
    ("ben-10", "Ben 10"),
    ("one-piece", "One Piece"),
    ("beyblade", "Beyblade"),
    ("pokemon", "Pokemon"),
    ("pokémon", "Pokemon"),
    ("naruto", "Naruto & Shippuden"),
    ("shippuden", "Naruto & Shippuden"),
    ("boruto", "Naruto & Shippuden"),
    ("bleach", "Bleach"),
]

FEATURED_ORDER = [
    "Naruto & Shippuden",
    "Pokemon",
    "Dragon Ball",
    "Doraemon",
    "Shin-chan",
    "Ben 10",
    "Demon Slayer",
    "Jujutsu Kaisen",
    "Attack on Titan",
    "One Piece",
    "Solo Leveling",
    "Chainsaw Man",
    "My Hero Academia",
    "Bleach",
    "Spy x Family",
    "Beyblade",
    "Detective Conan",
    "Power Rangers",
    "Tom & Jerry",
    "Scooby-Doo",
]

DROP = {
    "episodes", "episode", "hindi", "tamil", "telugu", "english", "japanese",
    "bengali", "malayalam", "dubbed", "dub", "subbed", "subtitle", "subtitles",
    "sub", "multi", "audio", "download", "watch", "hd", "jio", "cinema",
    "crunchyroll", "netflix", "480p", "720p", "1080p", "2160p", "360p", "4k",
    "fhd", "censored", "uncensored", "webrip", "bluray", "online", "free",
    "hq", "sony", "yay", "hungama", "pogo", "toonami", "nick",
}
TRAILING = {"xd", "cn", "in", "remastered", "web", "dl", "rip"}
ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4, "v": 5, "vi": 6, "vii": 7, "viii": 8, "ix": 9, "x": 10}
CUT_WORDS = {"season", "movie", "film", "ova", "oad", "special", "shorts", "chapter"}
SMALL = {"a", "an", "the", "of", "and", "or", "vs", "in", "on", "to", "for", "from", "with", "at", "by", "as"}
CONTRACTIONS = {
    "im": "I'm", "ill": "I'll", "dont": "Don't", "cant": "Can't", "wont": "Won't",
    "youre": "You're", "whats": "What's", "theres": "There's", "isnt": "Isn't",
    "didnt": "Didn't", "lets": "Let's", "thats": "That's", "heres": "Here's",
    "theyre": "They're", "ive": "I've", "youll": "You'll", "wasnt": "Wasn't",
    "arent": "Aren't", "couldnt": "Couldn't", "wouldnt": "Wouldn't",
    "shouldnt": "Shouldn't", "kuns": "kun's", "ls": "L's",
    "dexters": "Dexter's", "shinchan": "Shin-chan",
}
PHRASES = [
    (re.compile(r"\bTom and Jerry\b"), "Tom & Jerry"),
    (re.compile(r"\bShin Chan\b"), "Shin-chan"),
    (re.compile(r"\bScooby Doo\b"), "Scooby-Doo"),
    (re.compile(r"\bSpy X Family\b"), "Spy x Family"),
    (re.compile(r"\bDr Stone\b"), "Dr. Stone"),
    (re.compile(r"\bRe Zero\b"), "Re:Zero"),
    (re.compile(r"\bRanma1 2\b"), "Ranma 1/2"),
    (re.compile(r"\bRanma 1 2\b"), "Ranma 1/2"),
    (re.compile(r"\bSpongebob\b"), "SpongeBob"),
    (re.compile(r"\bSpider Man\b"), "Spider-Man"),
    (re.compile(r"\bx Men\b"), "X-Men"),
]


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def normalize_url(url: str) -> str:
    url = (url or "").strip()
    if not url:
        return ""
    url = url.split("#")[0].split("?")[0]
    if url.endswith("/"):
        url = url[:-1]
    return url + "/"


def slug_of(url: str) -> str:
    path = normalize_url(url).rstrip("/")
    slug = path.rsplit("/", 1)[-1].lower()
    slug = slug.replace("’", "").replace("'", "")
    return slug


def tokenize(slug: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", slug.lower()) if t]


def is_year(token: str) -> bool:
    return bool(re.fullmatch(r"(19|20)\d{2}", token))


def is_number(token: str) -> bool:
    return bool(re.fullmatch(r"\d{1,3}", token))


def strip_noise(tokens: list[str]) -> list[str]:
    cleaned = [t for t in tokens if t not in DROP]
    while cleaned and cleaned[-1] in TRAILING:
        cleaned.pop()
    # Site slugs often end in a leftover file number ("download-01").
    while cleaned and is_number(cleaned[-1]) and (len(cleaned) < 2 or cleaned[-2] not in {"season", "movie", "film", "part", "volume", "vol"}):
        cleaned.pop()
    kept = []
    for i, token in enumerate(cleaned):
        if token != "in":
            kept.append(token)
            continue
        nxt = cleaned[i + 1] if i + 1 < len(cleaned) else ""
        if kept and nxt and nxt not in TRAILING and not is_number(nxt):
            kept.append(token)
    return kept


def known_franchise(tokens: list[str]) -> str | None:
    hay = "-" + "-".join(tokens) + "-"
    for phrase, title in KNOWN:
        if f"-{phrase}-" in hay:
            return title
    return None


def _cut_index(tokens: list[str]) -> int:
    for i, token in enumerate(tokens):
        if token in CUT_WORDS:
            return i
        if token in {"part", "volume", "vol"} and i + 1 < len(tokens):
            nxt = tokens[i + 1]
            if is_number(nxt) or nxt in ROMAN:
                return i
    return len(tokens)


def stem_tokens(tokens: list[str]) -> list[str]:
    cut = tokens[: _cut_index(tokens)]
    stem = []
    for token in cut:
        if token in DROP or token in TRAILING or is_year(token) or is_number(token):
            continue
        if token in ROMAN:
            continue
        stem.append(token)
    while stem and stem[0] in {"the", "a", "an"}:
        stem.pop(0)
    while stem and stem[-1] in {"the", "a", "an", "and"}:
        stem.pop()
    return stem or ["untitled"]


def pretty_token(token: str, previous: str | None, index: int, is_last: bool) -> str:
    if token in CONTRACTIONS:
        return CONTRACTIONS[token]
    if index > 0 and token in SMALL:
        return token
    if token in ROMAN and token not in {"v", "x", "i"}:
        return token.upper()
    if token in {"v", "x", "i"} and previous == "part":
        return token.upper()
    if token == "x":
        return "X" if is_last else "x"
    if len(token) == 1:
        return token.upper()
    if token in {"tv", "ova", "oad", "bw", "xy", "gt", "xd", "cn", "ii", "iii", "iv"}:
        return token.upper()
    if token.endswith(("st", "nd", "rd", "th")) and token[:-2].isdigit():
        return token
    if is_number(token) or is_year(token):
        return str(int(token)) if is_number(token) else token
    return token.capitalize()


def pretty(tokens: list[str]) -> str:
    words = []
    previous = None
    last = len(tokens) - 1
    for index, token in enumerate(tokens):
        words.append(pretty_token(token, previous, index, index == last))
        previous = token
    text = " ".join(words).strip()
    text = re.sub(r"\s+", " ", text)
    for pattern, repl in PHRASES:
        text = pattern.sub(repl, text)
    return text or "Untitled"


def split_title(tokens: list[str]) -> tuple[list[str], list[str]]:
    """Break a long slug into a short name and a subtitle at a later 'the'."""
    for i in range(2, len(tokens)):
        if tokens[i] == "the" and tokens[i - 1] not in {"of", "in", "and", "for", "to", "vs"}:
            return tokens[:i], tokens[i:]
    return tokens, []


def season_info(tokens: list[str]) -> tuple[int | None, list[str], list[str]]:
    for i, token in enumerate(tokens):
        if token == "season" and i + 1 < len(tokens) and is_number(tokens[i + 1]):
            number = int(tokens[i + 1])
            return number, tokens[:i], tokens[i + 2 :]
    return None, tokens, []


def movie_info(tokens: list[str]) -> tuple[int | None, list[str]]:
    number = None
    kept = []
    i = 0
    while i < len(tokens):
        token = tokens[i]
        if token in {"movie", "film"}:
            if kept and kept[-1] == "the":
                kept.pop()
            if i + 1 < len(tokens) and is_number(tokens[i + 1]):
                number = int(tokens[i + 1])
                i += 2
                continue
            i += 1
            continue
        kept.append(token)
        i += 1
    while kept and kept[-1] in {"the", "a", "an"}:
        kept.pop()
    return number, kept


def classify(slug: str) -> dict:
    raw = tokenize(slug)
    tokens = strip_noise(raw)
    season_no, before, after = season_info(tokens)
    years = [int(t) for t in tokens if is_year(t)]
    year = years[-1] if years else None
    movie_no = None
    is_movie = bool(re.search(r"(^|-)(movie|film)(-|$)", slug))
    compilation = "all" in tokens and any(t in tokens for t in ("seasons", "movies", "series", "movie"))

    def without_years(seq: list[str]) -> list[str]:
        return [t for t in seq if not is_year(t)]

    def with_year(text: str) -> str:
        if year and f"({year})" not in text:
            return f"{text} ({year})"
        return text

    if season_no is not None and not is_movie:
        head, subtitle = split_title(without_years(before))
        arc = without_years(after)
        title = pretty(head)
        if subtitle:
            title = f"{title}: {pretty(subtitle)}"
        title = f"{title} — Season {season_no}"
        if arc:
            title = f"{title}: {pretty(arc)}"
        title = with_year(title)
        media = "Series"
    elif is_movie:
        movie_no, kept = movie_info(without_years(tokens))
        head, subtitle = split_title(kept)
        title = pretty(head)
        if subtitle:
            title = f"{title}: {pretty(subtitle)}"
        if movie_no:
            title = f"{title} — Movie {movie_no}"
        title = with_year(title)
        media = "Movie"
    else:
        head, subtitle = split_title(without_years(tokens))
        title = pretty(head)
        if subtitle:
            title = f"{title}: {pretty(subtitle)}"
        title = with_year(title)
        media = "Series"

    if re.search(r"(subbed|subtitle|subtitles)", slug) or re.search(r"hindi-sub", slug):
        language = "Sub / Multi"
    elif "multi-audio" in slug or "english" in slug or re.search(r"(^|-)japanese(-|$)", slug):
        language = "Sub / Multi" if "hindi" not in slug else "Hindi Dub"
    else:
        language = "Hindi Dub"

    special = any(t in tokens for t in ("ova", "oad", "special", "shorts"))
    if compilation:
        tier = 3
    elif media == "Movie":
        tier = 2
    elif season_no is not None:
        tier = 0
    elif special:
        tier = 1
    else:
        tier = 1

    sort_num = season_no if season_no is not None else (movie_no if movie_no is not None else 10_000)
    franchise = known_franchise(raw) or ""
    return {
        "title": title,
        "type": media,
        "language": language,
        "season": season_no,
        "movie": movie_no,
        "year": year,
        "tier": tier,
        "sort_num": sort_num,
        "franchise_name": franchise,
        "stem": stem_tokens(tokens),
    }


def _same_show(left: tuple[str, ...], right: tuple[str, ...]) -> bool:
    if len(left) >= 2 and right[: len(left)] == left:
        return True
    if len(left) >= 2 and len(right) >= 2 and left[:2] == right[:2]:
        a, b = left[0], left[1]
        if len(a) >= 4 and len(b) >= 4 and b not in SMALL:
            return True
    if len(left) >= 3 and len(right) >= 3 and left[:3] == right[:3]:
        if len(left[0]) >= 4 and left[2] not in SMALL:
            return True
    return False


def assign_franchises(entries: list[dict]) -> None:
    """Fill franchise_name for rows that are not in the known list, then merge sequels."""
    stems: list[tuple[str, ...]] = []
    seen = set()
    for entry in entries:
        if entry["franchise_name"]:
            continue
        stem = tuple(entry["stem"])
        if stem not in seen:
            seen.add(stem)
            stems.append(stem)

    parent = {stem: stem for stem in stems}

    def find(stem: tuple[str, ...]) -> tuple[str, ...]:
        while parent[stem] != stem:
            parent[stem] = parent[parent[stem]]
            stem = parent[stem]
        return stem

    def union(a: tuple[str, ...], b: tuple[str, ...]) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    for i, left in enumerate(stems):
        for right in stems[i + 1 :]:
            if _same_show(left, right) or _same_show(right, left):
                union(left, right)

    groups: dict[tuple[str, ...], list[tuple[str, ...]]] = {}
    for stem in stems:
        groups.setdefault(find(stem), []).append(stem)

    names: dict[tuple[str, ...], str] = {}
    for root, members in groups.items():
        prefix = members[0]
        for stem in members[1:]:
            n = 0
            while n < len(prefix) and n < len(stem) and prefix[n] == stem[n]:
                n += 1
            prefix = prefix[:n]
        if len(prefix) < 2:
            prefix = min(members, key=len)
        names[root] = pretty(list(prefix))

    for entry in entries:
        if entry["franchise_name"]:
            continue
        entry["franchise_name"] = names[find(tuple(entry["stem"]))]


def slugify_id(text: str) -> str:
    text = text.lower().replace("&", " and ")
    text = re.sub(r"[^a-z0-9]+", "-", text).strip("-")
    return text or "show"


def build_catalog(pairs: list[tuple[str, str]]) -> dict:
    """pairs are (url, poster) already deduped, first poster wins."""
    entries = []
    for url, poster in pairs:
        slug = slug_of(url)
        if not slug or "official-android-app" in slug:
            continue
        meta = classify(slug)
        meta["url"] = normalize_url(url)
        meta["poster"] = poster or ""
        meta["slug"] = slug
        entries.append(meta)

    assign_franchises(entries)
    groups: dict[str, list[dict]] = {}
    for entry in entries:
        groups.setdefault(entry["franchise_name"], []).append(entry)

    featured_rank = {name: i for i, name in enumerate(FEATURED_ORDER)}
    franchises = []
    for name, items in groups.items():
        items.sort(
            key=lambda e: (
                e["tier"],
                e["title"].split(" — ")[0].split(" (")[0].lower(),
                e["sort_num"],
                e["year"] or 9999,
                e["title"].lower(),
            )
        )
        poster = next((e["poster"] for e in items if e["poster"]), "")
        franchises.append(
            {
                "id": slugify_id(name),
                "title": name,
                "poster": poster,
                "featured": name in featured_rank,
                "count": len(items),
                "items": [
                    {
                        "title": e["title"],
                        "url": e["url"],
                        "poster": e["poster"],
                        "type": e["type"],
                        "language": e["language"],
                    }
                    for e in items
                ],
            }
        )

    franchises.sort(
        key=lambda f: (
            0 if f["featured"] else 1,
            featured_rank.get(f["title"], 999),
            -f["count"],
            f["title"].lower(),
        )
    )
    # Guarantee unique ids if two auto titles slugify the same way.
    seen = set()
    for franchise in franchises:
        base = franchise["id"]
        n = 2
        while franchise["id"] in seen:
            franchise["id"] = f"{base}-{n}"
            n += 1
        seen.add(franchise["id"])

    return {
        "updated": now_iso(),
        "items": sum(f["count"] for f in franchises),
        "franchises": franchises,
    }


def read_csv_pairs(path: Path) -> list[tuple[str, str]]:
    pairs: list[tuple[str, str]] = []
    seen = set()
    with path.open(encoding="utf-8-sig", newline="") as handle:
        for row in csv.DictReader(handle):
            url = normalize_url(row.get("anime_link") or "")
            if not url or url in seen or "official-android-app" in url:
                continue
            seen.add(url)
            pairs.append((url, (row.get("poster") or "").strip()))
    return pairs


def write_catalog(catalog: dict, path: Path = DATA_PATH) -> None:
    path.write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")


def build_from_csv(csv_path: Path = CSV_PATH, out_path: Path = DATA_PATH) -> dict:
    catalog = build_catalog(read_csv_pairs(csv_path))
    write_catalog(catalog, out_path)
    return catalog


def flatten(catalog: dict) -> list[tuple[str, str]]:
    pairs = []
    seen = set()
    for franchise in catalog.get("franchises", []):
        for item in franchise.get("items", []):
            url = normalize_url(item.get("url") or "")
            if not url or url in seen:
                continue
            seen.add(url)
            pairs.append((url, item.get("poster") or ""))
    return pairs


def original_image(src: str) -> str:
    if not src:
        return ""
    return re.sub(r"-\d+x\d+(?=\.(?:jpe?g|png|webp))", "", src, flags=re.I)


def parse_listing(html: str) -> list[tuple[str, str]]:
    from bs4 import BeautifulSoup

    soup = BeautifulSoup(html, "html.parser")
    found = []
    for article in soup.select("article.herald-post"):
        link = article.select_one(".herald-post-thumbnail a[href]") or article.select_one("h2 a[href]")
        if link is None:
            continue
        url = normalize_url(link.get("href") or "")
        if not url or "official-android-app" in url or "/home/" in url:
            continue
        img = article.select_one("img")
        raw_src = ""
        if img:
            for attr in ("data-lazy-src", "data-src", "src"):
                candidate = (img.get(attr) or "").strip()
                if candidate and not candidate.startswith("data:"):
                    raw_src = candidate
                    break
        poster = original_image(raw_src)
        found.append((url, poster))
    return found


def fetch_pages(session) -> list[tuple[str, str]]:
    found: list[tuple[str, str]] = []
    for page in range(1, PAGE_COUNT + 1):
        url = HOME if page == 1 else f"{HOME}page/{page}/"
        response = session.get(url, timeout=40)
        response.raise_for_status()
        found.extend(parse_listing(response.text))
        print(f"fetched {url} ({len(found)} posts so far)")
    return found


def merge_pairs(existing: list[tuple[str, str]], fresh: list[tuple[str, str]]) -> tuple[list[tuple[str, str]], int]:
    seen = {url for url, _ in existing}
    added = 0
    merged = list(existing)
    for url, poster in fresh:
        if not url or "official-android-app" in url or url in seen:
            continue
        seen.add(url)
        merged.append((url, poster))
        added += 1
    return merged, added


def update_from_web(data_path: Path = DATA_PATH) -> int:
    import requests

    if data_path.exists():
        catalog = json.loads(data_path.read_text(encoding="utf-8"))
        existing = flatten(catalog)
    elif CSV_PATH.exists():
        existing = read_csv_pairs(CSV_PATH)
    elif ALT_CSV_PATH.exists():
        existing = read_csv_pairs(ALT_CSV_PATH)
    else:
        existing = []

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})
    fresh = fetch_pages(session)
    if not fresh:
        print("no posts parsed; leaving data.json unchanged")
        return 0

    merged, added = merge_pairs(existing, fresh)
    if added == 0:
        print(f"catalog already current ({len(existing)} items)")
        return 0

    catalog = build_catalog(merged)
    write_catalog(catalog, data_path)
    print(f"added {added} items; catalog now has {catalog['items']} items")
    return added


def main() -> int:
    try:
        import requests

        update_from_web()
    except requests.RequestException as exc:
        print(f"scrape failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
