#!/usr/bin/env python3
"""Construit le catalogue Jessica-Miam depuis le sitemap et les données structurées du blog."""

import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

SITEMAP_URL = "https://jessica-miam.fr/sitemap1.xml"
SITE_HOST = "jessica-miam.fr"
OUTPUT = "recettes.json"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; JessicaMiamRecipeIndexer/2.0; +https://jessica-miam.fr)"}
TIMEOUT = 30
STOP_HEADINGS = re.compile(
    r"préparation|etapes?|étapes?|astuces?|conseils?|cuisson|montage|dressage|"
    r"variantes?|conservation|service|accompagnement|nutrition|conclusion|"
    r"notes?|conseil[s]?\s+du\s+chef",
    re.I,
)
INGREDIENT_HEADING = re.compile(r"ingr[eé]dients?|pour\s+(?:la\s+)?recette", re.I)


def make_session():
    session = requests.Session()
    session.headers.update(HEADERS)
    retry = Retry(
        total=5,
        connect=3,
        read=3,
        status=5,
        backoff_factor=8,
        respect_retry_after_header=True,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset(["GET"]),
        raise_on_status=False,
    )
    adapter = HTTPAdapter(max_retries=retry, pool_connections=10, pool_maxsize=10)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def sitemap_urls(url, session, seen=None):
    """Lit récursivement les index de sitemap sans supposer une extension .html."""
    if seen is None:
        seen = set()
    if url in seen:
        return []
    seen.add(url)
    response = session.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    root = ET.fromstring(response.content)
    urls = []
    for node in root:
        kind = local_name(node.tag)
        loc = next((child.text for child in node if local_name(child.tag) == "loc"), None)
        if not loc:
            continue
        if kind == "sitemap":
            urls.extend(sitemap_urls(loc, session, seen))
        elif kind == "url":
            parsed = urlparse(loc)
            if parsed.netloc.lower().removeprefix("www.") == SITE_HOST and parsed.scheme in ("http", "https"):
                urls.append(loc.split("#", 1)[0])
    return list(dict.fromkeys(urls))


def clean_text(value):
    return re.sub(r"\s+", " ", str(value or "")).strip()


def iter_jsonld(value):
    if isinstance(value, list):
        for item in value:
            yield from iter_jsonld(item)
    elif isinstance(value, dict):
        yield value
        graph = value.get("@graph")
        if graph:
            yield from iter_jsonld(graph)


def jsonld_recipe(soup):
    """Retourne la première recette Schema.org présente dans les scripts JSON-LD."""
    for script in soup.find_all("script", type="application/ld+json"):
        raw = script.string or script.get_text()
        try:
            data = json.loads(raw)
        except (TypeError, json.JSONDecodeError):
            continue
        for item in iter_jsonld(data):
            kind = item.get("@type", [])
            kinds = kind if isinstance(kind, list) else [kind]
            if any(str(k).lower().endswith("recipe") for k in kinds):
                ingredients = item.get("recipeIngredient") or item.get("ingredients") or []
                ingredients = [clean_text(x) for x in ingredients if clean_text(x)]
                title = clean_text(item.get("name"))
                if title and len(ingredients) >= 2:
                    return title, ingredients
    return None, []


def title_from_page(soup):
    for attrs in ({"property": "og:title"}, {"name": "twitter:title"}):
        tag = soup.find("meta", attrs=attrs)
        if tag and tag.get("content"):
            return clean_text(tag["content"])
    h1 = soup.find("h1")
    if h1:
        return clean_text(h1.get_text(" ", strip=True))
    return clean_text(soup.title.get_text(" ", strip=True)) if soup.title else ""


def extract_from_heading(article):
    """Extraction HTML tolérante : titres, listes et paragraphes après le bloc ingrédients."""
    headings = article.find_all(re.compile(r"^h[1-6]$"))
    heading = next(
        (h for h in headings if INGREDIENT_HEADING.search(h.get_text(" ", strip=True))),
        None,
    )
    if heading is None:
        return []

    ingredients = []
    started = False
    for node in heading.find_all_next(["h1", "h2", "h3", "h4", "h5", "h6", "li", "p"], limit=700):
        if node.name.startswith("h"):
            if started and STOP_HEADINGS.search(node.get_text(" ", strip=True)):
                break
            if node is heading:
                started = True
            continue
        started = True
        text = clean_text(node.get_text(" ", strip=True))
        if text and len(text) <= 240 and text not in ingredients:
            if node.name == "p" and len(text) > 180:
                continue
            ingredients.append(text)
    return ingredients


def extract_from_microdata(article):
    found = []
    for node in article.select('[itemprop="recipeIngredient"], [itemprop="ingredients"]'):
        text = clean_text(node.get("content") or node.get_text(" ", strip=True))
        if text and text not in found:
            found.append(text)
    return found


def extract_recipe(url, session):
    response = session.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    if "text/html" not in response.headers.get("Content-Type", "text/html").lower():
        return None

    soup = BeautifulSoup(response.text, "html.parser")
    title = title_from_page(soup)
    structured_title, ingredients = jsonld_recipe(soup)
    if structured_title:
        title = structured_title

    if len(ingredients) < 2:
        # Overblog peut placer le contenu hors du premier <article>, parfois limité aux métadonnées.
        # Chercher dans tout le document permet de retrouver le vrai bloc ingrédients.
        ingredients = extract_from_microdata(soup)
        if len(ingredients) < 2:
            ingredients = extract_from_heading(soup)

    ingredients = [x for x in ingredients if len(re.sub(r"\W", "", x)) >= 2]
    ingredients = list(dict.fromkeys(ingredients))
    if not title or len(ingredients) < 2:
        return None

    return {
        "titre": title,
        "url": url,
        "ingredients": ingredients,
        "texte_recherche": (title + " " + " ".join(ingredients)).lower(),
    }


def load_old_catalogue():
    try:
        with open(OUTPUT, encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, list) else []
    except (OSError, json.JSONDecodeError):
        return []


def main():
    old = load_old_catalogue()
    session = make_session()

    try:
        urls = sitemap_urls(SITEMAP_URL, session)
    except requests.RequestException as exc:
        print(
            f"Blog temporairement inaccessible ({exc}). "
            f"Catalogue existant conservé : {len(old)} recettes.",
            file=sys.stderr,
        )
        return
    if not urls:
        print(
            f"Sitemap vide ou inaccessible. Catalogue existant conservé : {len(old)} recettes.",
            file=sys.stderr,
        )
        return

    extracted = []
    failures = 0
    for index, url in enumerate(urls, 1):
        try:
            recipe = extract_recipe(url, session)
            if recipe:
                extracted.append(recipe)
        except requests.RequestException as exc:
            failures += 1
            print(f"Page ignorée ({url}): {exc}", file=sys.stderr)
        if index % 20 == 0:
            print(f"{index}/{len(urls)} pages traitées — {len(extracted)} recettes reconnues")
        time.sleep(0.2)

    # Fusion par URL : une extraction incomplète ne fait jamais disparaître les anciennes recettes.
    merged = {}
    for recipe in old + extracted:
        if not isinstance(recipe, dict) or not recipe.get("url") or not recipe.get("titre"):
            continue
        key = recipe["url"].rstrip("/").lower()
        previous = merged.get(key)
        if previous is None or len(recipe.get("ingredients", [])) > len(previous.get("ingredients", [])):
            merged[key] = recipe

    recipes = sorted(merged.values(), key=lambda r: r["titre"].casefold())
    if not recipes:
        raise RuntimeError("Aucune recette disponible : catalogue existant conservé.")
    if len(extracted) < 10 and len(urls) > 30:
        print(
            f"AVERTISSEMENT : seulement {len(extracted)} nouvelles recettes reconnues sur "
            f"{len(urls)} URL. Les {len(old)} anciennes entrées sont conservées.",
            file=sys.stderr,
        )

    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(recipes, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(
        f"Catalogue écrit : {len(recipes)} recettes au total "
        f"({len(extracted)} reconnues lors de cette exécution, {failures} erreurs réseau)."
    )


if __name__ == "__main__":
    main()
