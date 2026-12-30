#!/usr/bin/env python3
"""Construit le catalogue Jessica-Miam depuis le sitemap et les données structurées du blog."""

import json
import re
import sys
import time
from urllib.parse import quote
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry
from bs4 import BeautifulSoup

SITEMAP_URL = "https://jessica-miam.fr/sitemap1.xml"
SITE_HOST = "jessica-miam.fr"
OUTPUT = "recettes.json"
JINA_PREFIX = "https://r.jina.ai/"
USE_PROXY = False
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


def get_response(url, session):
    """Essaie le blog directement, puis le proxy de lecture si le runner ne peut pas le joindre."""
    global USE_PROXY
    if USE_PROXY:
        response = session.get(JINA_PREFIX + quote(url, safe=":/?=&%"), timeout=60)
        response.raise_for_status()
        return response, True
    try:
        response = session.get(url, timeout=TIMEOUT)
        response.raise_for_status()
        return response, False
    except requests.RequestException as direct_error:
        print("Accès direct impossible pour " + url + " ; essai du relais de lecture.", file=sys.stderr)
        USE_PROXY = True
        try:
            response = session.get(JINA_PREFIX + quote(url, safe=":/?=&%"), timeout=60)
            response.raise_for_status()
            return response, True
        except requests.RequestException as proxy_error:
            raise RuntimeError("Blog et relais inaccessibles. Direct : " + str(direct_error) + " ; relais : " + str(proxy_error))


def sitemap_urls(url, session, seen=None):
    """Lit récursivement les sitemaps ; accepte aussi les URL extraites d'une réponse texte du relais."""
    if seen is None:
        seen = set()
    if url in seen:
        return []
    seen.add(url)
    response, via_proxy = get_response(url, session)
    try:
        root = ET.fromstring(response.content)
    except ET.ParseError:
        # Le relais peut convertir le XML en texte : récupérer les URL du domaine.
        found = re.findall(r"https?://(?:www\\.)?jessica-miam\\.fr[^\\s<>\"')]+", response.text, re.I)
        return list(dict.fromkeys(x.rstrip(".,;") for x in found if not re.search(r"sitemap", x, re.I)))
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
    response, via_proxy = get_response(url, session)
    if via_proxy:
        return extract_recipe_text(url, response.text)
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



def extract_recipe_text(url, raw):
    """Extrait titre et ingrédients d'une page convertie en texte/Markdown par le relais."""
    lines = [clean_text(x.lstrip("#*-•> ").strip()) for x in raw.splitlines()]
    lines = [x for x in lines if x]
    title = ""
    for line in raw.splitlines():
        match = re.match(r"^#\\s+(.+)$", line.strip())
        if match:
            title = clean_text(match.group(1))
            break
    if not title:
        title = next((x for x in lines if len(x) > 5 and len(x) < 120), "")
    start = None
    for i, line in enumerate(lines):
        if INGREDIENT_HEADING.search(line):
            start = i + 1
            break
    ingredients = []
    if start is not None:
        for line in lines[start:]:
            if STOP_HEADINGS.search(line) and len(line) < 90:
                break
            if len(line) <= 180 and len(line) >= 2:
                line = re.sub(r"^\\d+[.)]\\s*", "", line)
                if line and line.lower() not in ("ingrédients", "ingredients"):
                    ingredients.append(line)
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
    except (requests.RequestException, RuntimeError) as exc:
        print(
            f"Blog temporairement inaccessible ({exc}). "
            f"Catalogue existant conservé : {len(old)} recettes.",
            file=sys.stderr,
        )
        raise RuntimeError("Mise à jour annulée : impossible de lire le blog. Le catalogue existant est conservé.")
    if not urls:
        print(
            f"Sitemap vide ou inaccessible. Catalogue existant conservé : {len(old)} recettes.",
            file=sys.stderr,
        )
        raise RuntimeError("Mise à jour annulée : aucun article trouvé dans le sitemap. Le catalogue existant est conservé.")

    extracted = []
    failures = 0
    for index, url in enumerate(urls, 1):
        try:
            recipe = extract_recipe(url, session)
            if recipe:
                extracted.append(recipe)
        except (requests.RequestException, RuntimeError) as exc:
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
