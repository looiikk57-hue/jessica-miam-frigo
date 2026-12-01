#!/usr/bin/env python3
"""Construit recettes.json à partir du sitemap Overblog de Jessica-Miam."""

import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import urlparse

import requests
from bs4 import BeautifulSoup

SITEMAP_URL = "https://jessica-miam.fr/sitemap1.xml"
OUTPUT = "recettes.json"
HEADERS = {"User-Agent": "JessicaMiamRecipeIndexer/1.0 (+https://jessica-miam.fr)"}
TIMEOUT = 25
STOP_HEADINGS = re.compile(
    r"préparation|etapes?|étapes?|astuces?|conseils?|cuisson|montage|dressage|"
    r"variantes?|conservation|service|accompagnement|nutrition|conclusion",
    re.I,
)
INGREDIENT_HEADING = re.compile(r"ingr[eé]dients?", re.I)


def local_name(tag):
    return tag.rsplit("}", 1)[-1]


def sitemap_urls(url):
    response = requests.get(url, headers=HEADERS, timeout=TIMEOUT)
    response.raise_for_status()
    root = ET.fromstring(response.content)
    urls = []
    for node in root:
        kind = local_name(node.tag)
        loc = next((child.text for child in node if local_name(child.tag) == "loc"), None)
        if not loc:
            continue
        if kind == "sitemap":
            urls.extend(sitemap_urls(loc))
        elif kind == "url" and loc.startswith("https://jessica-miam.fr/"):
            if re.search(r"\.html?(?:$|\?)", loc, re.I):
                urls.append(loc)
    return urls


def extract_recipe(url, session):
    response = session.get(url, timeout=TIMEOUT)
    response.raise_for_status()
    soup = BeautifulSoup(response.text, "html.parser")

    title = ""
    og = soup.find("meta", property="og:title")
    if og and og.get("content"):
        title = og["content"].strip()
    if not title and soup.title:
        title = soup.title.get_text(" ", strip=True)
    if not title:
        h1 = soup.find("h1")
        title = h1.get_text(" ", strip=True) if h1 else ""

    article = soup.find("article") or soup.find("main") or soup.body or soup
    headings = article.find_all(re.compile(r"^h[1-6]$"))
    ingredient_heading = next(
        (h for h in headings if INGREDIENT_HEADING.search(h.get_text(" ", strip=True))),
        None,
    )
    if ingredient_heading is None:
        return None

    ingredients = []
    started = False
    for node in ingredient_heading.find_all_next(["h1", "h2", "h3", "h4", "h5", "h6", "li"], limit=500):
        if node.name.startswith("h"):
            heading_text = node.get_text(" ", strip=True)
            if started and STOP_HEADINGS.search(heading_text):
                break
            if node is ingredient_heading:
                started = True
            continue
        started = True
        text = re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()
        if text and len(text) <= 220 and text not in ingredients:
            ingredients.append(text)

    # Une vraie recette comporte généralement plusieurs lignes d'ingrédients.
    ingredients = [x for x in ingredients if len(re.sub(r"\W", "", x)) >= 2]
    if len(ingredients) < 2:
        return None

    return {
        "titre": title,
        "url": url,
        "ingredients": ingredients,
        "texte_recherche": (title + " " + " ".join(ingredients)).lower(),
    }


def main():
    old = []
    try:
        with open(OUTPUT, encoding="utf-8") as f:
            old = json.load(f)
    except (OSError, json.JSONDecodeError):
        pass

    session = requests.Session()
    session.headers.update(HEADERS)
    urls = sitemap_urls(SITEMAP_URL)
    recipes = []
    failures = 0

    for index, url in enumerate(dict.fromkeys(urls), 1):
        try:
            recipe = extract_recipe(url, session)
            if recipe:
                recipes.append(recipe)
        except requests.RequestException as exc:
            failures += 1
            print(f"Page ignorée ({url}): {exc}", file=sys.stderr)
        if index % 20 == 0:
            print(f"{index}/{len(urls)} pages traitées — {len(recipes)} recettes")
        time.sleep(0.15)

    # Garde-fou : ne jamais remplacer le catalogue valide par un résultat vide ou anormalement petit.
    if len(recipes) < 30:
        raise RuntimeError(
            f"Seulement {len(recipes)} recettes extraites ({failures} erreurs). "
            "Catalogue existant conservé."
        )

    recipes.sort(key=lambda r: r["titre"].casefold())
    with open(OUTPUT, "w", encoding="utf-8") as f:
        json.dump(recipes, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(f"Catalogue écrit : {len(recipes)} recettes, {failures} pages en erreur.")


if __name__ == "__main__":
    main()
