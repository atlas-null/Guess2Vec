"""Refresh optional Wikipedia category evidence separately from offline training."""
import argparse
import hashlib
import re
import sqlite3
from contextlib import closing
import json
import time
from datetime import datetime, timezone

import requests

from config import METADATA_DIR, WIKIPEDIA_REVISION
from corpus import save_json

CACHE = METADATA_DIR / "agriculture_categories.json"
API = "https://en.wikipedia.org/w/api.php"
# Explicit scope keeps geographic, historical and entertainment branches out.
CATEGORIES = (
    "Agriculture", "Agricultural practices", "Animal husbandry", "Apiculture",
    "Agricultural buildings", "Composting", "Crops", "Agricultural economics",
    "Harvest", "Horticulture", "Agricultural land", "Agricultural pests",
    "Plant agriculture", "Polyculture", "Precision agriculture", "Agricultural science",
    "Agricultural technology", "Farming tools", "Agricultural machinery", "Agronomy",
    "Soil science", "Irrigation", "Drainage", "Fertilizers", "Pesticides",
    "Livestock", "Poultry farming", "Animal feed", "Plant breeding", "Pest control",
    "Agricultural equipment", "Tillage", "Cereals", "Organic farming", "Agroforestry",
    "Dairy farming", "Agricultural robots", "Farm vehicles", "Sustainable agriculture",
    "Plant pathogens and diseases", "Plant propagation", "Pig farming", "Vegetables",
    "Animal nutrition", "Crop protection", "Agricultural soil science", "Grain storage",
)


def members(session, category):
    params = dict(action="query", list="categorymembers", cmtitle="Category:" + category,
                  cmnamespace="0|14", cmtype="page|subcat", cmlimit=500, format="json", maxlag=5)
    while True:
        for attempt in range(5):
            time.sleep(0.25 if not attempt else 2**attempt)
            try:
                response = session.get(API, params=params, timeout=30)
                if response.status_code in (429, 503):
                    time.sleep(int(response.headers.get("Retry-After", 5)))
                    continue
                response.raise_for_status()
                data = response.json()
                if data.get("error", {}).get("code") == "maxlag":
                    continue
                if "error" in data:
                    raise RuntimeError(data["error"])
                break
            except requests.RequestException:
                if attempt == 4:
                    raise
        else:
            raise RuntimeError(f"Retry limit for {category}")
        yield from data["query"]["categorymembers"]
        if "continue" not in data:
            return
        params.update(data["continue"])


def load():
    if not CACHE.exists():
        return {"pages": {}, "fetched": None}
    return json.loads(CACHE.read_text())


# Additional entry points for applied agriculture and food production.
RELATED = (
    "Cultivars", "Fruit", "Edible fruits", "Edible nuts and seeds", "Root vegetables",
    "Legumes", "Herbs", "Spices", "Medicinal plants", "Fodder", "Forages",
    "Plant diseases", "Insect pests of agricultural plants", "Weeds", "Plant nutrition",
    "Plant physiology", "Botany", "Economic botany", "Domesticated plants",
    "Gardening", "Ornamental plants", "Garden plants", "Floriculture", "Viticulture",
    "Winemaking", "Pomology", "Forestry", "Aquaculture", "Beekeeping",
    "Livestock breeds", "Cattle breeds", "Sheep breeds", "Goat breeds", "Pig breeds",
    "Chicken breeds", "Horse breeds", "Domesticated animals", "Veterinary medicine",
    "Animal diseases", "Food production", "Food preservation", "Food processing",
    "Dairy products", "Meat", "Agricultural chemicals", "Agricultural pests and diseases",
    "Agricultural engineering", "Plant morphology", "Plant reproduction",
)
REJECT = re.compile(
    r"\b(?:by country|by continent|by region|by nationality|people|farmers|scientists|"
    r"companies|manufacturers|organizations|universities|institutes|schools|museums|"
    r"associations|festivals|awards|history|lists?|stubs?|templates?|wikiprojects?|"
    r"culture|politics|fiction|religion|law|books|journals|films|brands|occupations|"
    r"chemists|economists|agriculturalists|agronomists|nutritionists|aquaculturists|"
    r"beekeepers|horticulturists|engineers|breeders|breeding farms|veterinarians|"
    r"politicians|ministries|committees|legislation|unions|universities|societies|"
    r"ceremonies|colonies|weapons|attacks|disasters|districts|registries|education|"
    r"events|magazines|competitions|exhibitions|metaphors|dishes|drinks|brand name|"
    r"dogs?|cats?|rabbits? as pets|fictional|films?|restaurants|heritage|listed|"
    r"individual|businesspeople|coffeeware|breweries|aircraft|liqueurs|cocktails|websites|deities|works|fiction|mythology|"
    r"viticulturists|professions|breweries|cocktails|soups|cuisine|beverages|"
    r"recipes|desserts|dessert|dessert wines|artists|political|ministers|writers|"
    r"economists|media|unions|trade shows|cars|cemeteries|religious|cinema|"
    r"tourism|sports|villages|towns|establishments|disestablishments|businesses)\b", re.I)
ALLOW = re.compile(
    r"\bagricultur|\bagronom|\bagro|\bfarm|food (?:production|preservation|processing|storage)|"
    r"crop|livestock|breed|husbandry|animal (?:feed|disease|nutrition)|veterinar|"
    r"cattle|poultry|chicken|sheep|swine|dairy|pig |goat|apicultur|beekeep|aquacultur|"
    r"soil|irrigat|drainage|fertili|compost|tillage|harvest|pest|insecticid|herbicid|"
    r"plant (?:disease|pathogen|pest|nutrition|physiology|morphology|reproduction|breeding|propagation)|"
    r"diseases of|phytopath|weeds|fungicid|\bseed|germination|pollinat|horticultur|"
    r"gardening|garden plants|ornamental plant|cultivar|orchard|edible|fruit|vegetable|legume|"
    r"medicinal plant|herbs|spices|forage|fodder|cereal|grain|maize|wheat|\brice |sugarcane|"
    r"potato|soybean|cassava|barley|grape|viticultur|winemaking|forestry|silvicultur|"
    r"plantation|cash crop|coffee|tea production|apples|citrus|tomato|berry|berries", re.I)


def approved(name):
    return bool(ALLOW.search(name) and not REJECT.search(name)
                and not re.search(r"\bin (?:the )?[A-Z]", name))


def cached_rows(session, name, directory):
    path = directory / (hashlib.sha256(name.encode()).hexdigest() + ".json")
    if path.exists():
        return json.loads(path.read_text())["rows"]
    if session is None:
        return None
    rows = list(members(session, name))
    save_json(path, dict(category=name, rows=rows, fetched=datetime.now(timezone.utc).isoformat()))
    return rows


def crawl(session, directory, depth, target, roots, local):
    pages, counts, depths, excluded = {}, {}, {}, {}
    matched = 0
    frontier = set(roots)
    for level in range(depth + 1):
        following = set()
        for name in sorted(frontier):
            if name in counts:
                continue
            rows = cached_rows(session, name, directory)
            if rows is None:
                excluded[name] = "not fetched"
                continue
            counts[name] = 0
            depths[name] = level
            for row in rows:
                if row["ns"] == 14:
                    child = row["title"].split(":", 1)[1]
                    if child in counts or child in frontier:
                        continue
                    if not approved(child):
                        excluded[child] = "outside scope"
                    elif level == depth:
                        excluded[child] = "depth limit"
                    else:
                        following.add(child)
                elif row["ns"] == 0:
                    key = str(row["pageid"])
                    counts[name] += 1
                    if key not in pages:
                        present = local(key)
                        matched += int(present)
                        pages[key] = dict(title=row["title"], categories=[], depth=level,
                                          in_snapshot=present)
                    pages[key]["categories"].append(name)
            if len(counts)%20 == 0:
                print(level, len(counts), name, len(pages), "IDs", flush=True)
            if level and matched >= target:
                break
        print("depth", level, "matched", matched, "next", len(following), flush=True)
        if matched >= target or not following:
            break
        frontier = following
    return dict(pages=pages, counts=counts, depths=depths, excluded=excluded, matched=matched)


def refresh(target=30000, depth=3, directory=None, cached_only=False):
    from offline_index import INDEX
    start = time.perf_counter()
    directory = directory or METADATA_DIR / "category_responses"
    directory.mkdir(parents=True, exist_ok=True)
    def local(key):
        return db.execute("SELECT 1 FROM pages WHERE id=?", (key,)).fetchone() is not None
    with closing(sqlite3.connect(INDEX.as_uri() + "?mode=ro", uri=True)) as db, requests.Session() as session:
        session.headers["User-Agent"] = "Guess2Vec/0.1 (https://github.com/atlas-null/Guess2Vec)"
        result = crawl(None if cached_only else session, directory, depth, target, CATEGORIES + RELATED, local)
    result.update(source=API, fetched=datetime.now(timezone.utc).isoformat(),
                  seconds=time.perf_counter()-start, target=target, revision=WIKIPEDIA_REVISION,
                  max_depth=depth, response_cache=directory.name)
    save_json(directory / "inventory.json", result)
    if cached_only and result["matched"]:
        target = min(target, result["matched"])
    if result["matched"] < target:
        raise ValueError("Target not reached. Active cache unchanged.")
    publish(result, target)
    print("Saved", target, "matched IDs")


def publish(result, target):
    # Keep shallow discoveries first, breaking ties independently of API ordering.
    eligible = [k for k,v in result["pages"].items() if v["in_snapshot"]]
    eligible.sort(key=lambda k: (result["pages"][k]["depth"], hashlib.sha256(k.encode()).digest()))
    if len(eligible) < target:
        raise ValueError("Insufficient snapshot matches")
    active = {k: result["pages"][k] for k in eligible[:target]}
    save_json(CACHE, dict(result, pages=active, active_count=len(active)))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target", type=int, default=30000)
    parser.add_argument("--depth", type=int, default=3)
    parser.add_argument("--fresh", action="store_true", help="Use a new dated cache of API responses")
    parser.add_argument("--cached-only", action="store_true", help="Publish available matches without API calls")
    args = parser.parse_args()
    if args.fresh and args.cached_only:
        parser.error("Choose either --fresh or --cached-only")
    if args.depth < 0 or args.target < 1:
        parser.error("Invalid target or depth")
    directory = METADATA_DIR / "category_responses"
    if args.fresh:
        directory = METADATA_DIR / f"category_responses-{time.time_ns()}"
    refresh(args.target, args.depth, directory, args.cached_only)
