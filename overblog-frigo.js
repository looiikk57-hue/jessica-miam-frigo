(function () {
  "use strict";

  const root = document.getElementById("jm-frigo");
  if (!root || root.dataset.ready) return;
  root.dataset.ready = "1";

  // Le fichier est hébergé sur GitHub Pages, mais toute l'interface reste sur Overblog.
  const scriptUrl = document.currentScript && document.currentScript.src;
  const catalogueUrl = new URL("recettes.json", scriptUrl || location.href).href;
  const CACHE = "jm-frigo-recettes-v4";
  const CACHE_DUREE = 6 * 60 * 60 * 1000;
  const RECETTES_PAR_PAGE = 5;

  // Les ingrédients proposés sont désormais construits depuis les recettes du catalogue.
  const familles = [
    ["🥕 Légumes", /carotte|courgette|champignon|pomme de terre|epinard|brocoli|tomate|poivron|oignon|aubergine|butternut|potimarron|chou|ail|persil|poireau|haricot|courge|endive|salade|concombre|navet|radis|celeri|fenouil|artichaut|asperge|betterave|courgette/i],
    ["🥩 Viandes et poissons", /poulet|boeuf|porc|veau|agneau|jambon|saumon|cabillaud|thon|crevette|dinde|canard|lardon|saucisse|poisson|moule|merlu|colin|chorizo|bacon/i],
    ["🥛 Produits frais", /oeuf|lait|creme|beurre|fromage|yaourt|yogourt|mozzarella|feta|parmesan|chevre|ricotta|mascarpone|emmental|comte|gruyere|skyr/i],
    ["🥫 Épicerie", /farine|riz|pate|lentille|chocolat|noisette|amande|pistache|sucre|levure|huile|vinaigre|miel|cannelle|vanille|curry|sel|poivre|semoule|quinoa|couscous|biscuit|cacao|noix|amidon|maizena|pain|chapelure|tomate sechee/i],
    ["🍎 Fruits", /pomme|banane|citron|figue|abricot|ananas|poire|fraise|framboise|myrtille|orange|mandarine|kiwi|mangue|peche|prune|quetsche|raisin|cerise|fruit|datte|rhubarbe/i]
  ];

  const variantes = {
    "tomates": ["tomate","tomates cerises","tomate cerise","tomates cocktail","tomates grappes","tomates concassees","tomates pelees"],
    "carottes": ["carotte","carottes rapees","carotte rapee"],
    "courgettes": ["courgette","courgettes rondes"],
    "champignons": ["champignon","champignons de paris","champignon de paris","champignons frais"],
    "pommes de terre": ["pomme de terre","patates","pommes de terre nouvelles"],
    "epinards": ["epinard","jeunes pousses d'epinards"],
    "brocoli": ["brocolis"],
    "poivrons": ["poivron","poivrons rouges","poivrons verts","poivrons jaunes"],
    "oignons": ["oignon","oignons rouges","oignon rouge","oignons jaunes","oignon jaune"],
    "aubergines": ["aubergine"],
    "poulet": ["blanc de poulet","filet de poulet","escalope de poulet","cuisses de poulet"],
    "boeuf": ["bœuf","steak hache","viande hachee","boeuf hache"],
    "jambon": ["jambon blanc","jambon cru","des de jambon"],
    "saumon": ["filet de saumon","saumon frais","saumon fume"],
    "oeufs": ["oeuf","œuf"],
    "creme fraiche": ["creme","creme liquide","creme epaisse","creme entiere"],
    "fromage": ["fromages","emmental","gruyere"],
    "pates": ["pate","penne","spaghetti","tagliatelles","macaroni"],
    "riz": ["riz basmati","riz complet","riz rond"],
    "pommes": ["pomme","pommes rouges","pommes vertes"],
    "bananes": ["banane"],
    "citrons": ["citron","citron jaune","citron vert"]
  };

  const zone = root.querySelector("#jm-categories");
  const selectionZone = root.querySelector("#jm-selection");
  const resultats = root.querySelector("#jm-resultats");
  const statut = root.querySelector("#jm-statut");
  const selection = new Set();

  let recettes = [];
  let recettesFiltrees = [];
  let pageActuelle = 1;

  function normaliser(texte) {
    return (texte || "")
      .toLocaleLowerCase("fr")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/œ/g, "oe")
      .replace(/[’']/g, " ")
      .replace(/[^a-z0-9 ]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function obtenirVariantes(ingredient) {
    const cle = normaliser(ingredient);
    const liste = [cle, ...(variantes[cle] || []).map(normaliser)];

    // Tolère le singulier et le pluriel pour les ingrédients simples.
    liste.slice().forEach(mot => {
      if (mot.endsWith("s") && mot.length > 3) liste.push(mot.slice(0, -1));
      else if (mot.length > 3) liste.push(mot + "s");
    });

    return [...new Set(liste.filter(Boolean))];
  }

  function contientExpression(texte, expression) {
    const t = " " + normaliser(texte) + " ";
    const e = " " + expression + " ";
    return t.includes(e);
  }

  function lignesCorrespondantes(recette, ingredient) {
    const expressions = obtenirVariantes(ingredient);
    return (recette.ingredients || []).filter(ligne =>
      expressions.some(expression => contientExpression(ligne, expression))
    );
  }

  function extraireNomIngredient(ligne) {
    let nom = String(ligne || "")
      .replace(/[\\u{1F300}-\\u{1FAFF}\\u{2600}-\\u{27BF}]/gu, " ")
      .replace(/\\([^)]*\\)/g, " ")
      .replace(/^\\s*(?:[-•*]+\\s*)?\\d+(?:[.,/]\\d+)?\\s*(?:g|kg|mg|ml|cl|l|dl|c\\.?\\s*à\\.?\\s*s(?:oupe)?|c\\.?\\s*à\\.?\\s*c(?:afé)?|cuillères? à soupe|cuillères? à café|sachets?|pincées?|tranches?|gousses?)?\\s*/i, "")
      .replace(/\\s*[:;,].*$/, "")
      .replace(/\\s+(?:pour|afin de|selon goût|facultatif|optionnel).*$/i, "")
      .replace(/^\\s*(?:de|du|des|d['’]|la|le|les|l['’])\\s*/i, "")
      .replace(/\\s+/g, " ")
      .trim();
    if (!nom || nom.length < 2 || nom.length > 48) return "";
    if (/^(eau|sel|poivre|facultatif|optionnel)$/i.test(nom)) return nom;
    return nom.charAt(0).toLocaleUpperCase("fr") + nom.slice(1);
  }

  function construireCategories(listeRecettes) {
    const groupes = new Map(familles.map(([nom]) => [nom, new Map()]));
    const autres = new Map();

    listeRecettes.forEach(recette => {
      (recette.ingredients || []).forEach(ligne => {
        const nom = extraireNomIngredient(ligne);
        if (!nom) return;
        const cle = normaliser(nom);
        if (!cle || cle.length < 2) return;
        const famille = familles.find(([, motif]) => motif.test(cle));
        const cible = famille ? groupes.get(famille[0]) : autres;
        if (!cible.has(cle)) cible.set(cle, nom);
      });
    });

    zone.replaceChildren();
    const donnees = familles.map(([nom]) => [nom, [...groupes.get(nom).values()]]);
    if (autres.size) donnees.push(["🧂 Autres ingrédients", [...autres.values()]]);
    donnees.forEach(([nom, aliments]) => {
      if (!aliments.length) return;
      const bloc = document.createElement("div");
      bloc.className = "jm-cat";
      const titre = document.createElement("h3");
      titre.textContent = nom;
      titre.setAttribute("role", "button");
      titre.setAttribute("tabindex", "0");
      titre.setAttribute("aria-expanded", "false");
      function basculer() {
        bloc.classList.toggle("ouverte");
        titre.setAttribute("aria-expanded", String(bloc.classList.contains("ouverte")));
      }
      titre.addEventListener("click", basculer);
      titre.addEventListener("keydown", e => {
        if (e.key === "Enter" || e.key === " ") {
          e.preventDefault();
          basculer();
        }
      });
      const liste = document.createElement("div");
      liste.className = "jm-aliments";
      aliments.sort((x, y) => x.localeCompare(y, "fr")).forEach(aliment => {
        const label = document.createElement("label");
        const input = document.createElement("input");
        input.type = "checkbox";
        input.value = aliment;
        input.checked = selection.has(aliment);
        input.addEventListener("change", () => {
          if (input.checked) selection.add(aliment);
          else selection.delete(aliment);
          actualiserSelection();
        });
        label.append(input, document.createTextNode(" " + aliment));
        liste.appendChild(label);
      });
      bloc.append(titre, liste);
      zone.appendChild(bloc);
    });
  }

  function actualiserSelection() {
    selectionZone.textContent = selection.size
      ? Array.from(selection).join(" • ")
      : "Aucun ingrédient sélectionné";
  }

  function rechercherCorrespondances() {
    if (!recettes.length) {
      resultats.textContent = "Les recettes sont encore en cours de chargement. Réessaie dans un instant.";
      return;
    }
    if (!selection.size) {
      resultats.textContent = "Choisis au moins un ingrédient !";
      return;
    }

    const ingredientsChoisis = Array.from(selection);
    recettesFiltrees = recettes.map(recette => {
      const correspondances = ingredientsChoisis
        .map(ingredient => ({
          ingredient,
          lignes: lignesCorrespondantes(recette, ingredient)
        }))
        .filter(item => item.lignes.length > 0);

      return {
        ...recette,
        score: correspondances.length,
        ingredientsTrouves: correspondances.map(item => item.ingredient),
        lignesTrouvees: [...new Set(correspondances.flatMap(item => item.lignes))]
      };
    })
    .filter(recette => recette.score > 0)
    .sort((a, b) => b.score - a.score || a.titre.localeCompare(b.titre, "fr"));

    pageActuelle = 1;
    afficherRecettes();
  }

  function afficherRecettes() {
    resultats.replaceChildren();

    const titre = document.createElement("h3");
    titre.textContent = "🍽️ Tes recettes Jessica-Miam";
    resultats.appendChild(titre);

    if (!selection.size) {
      resultats.appendChild(document.createTextNode("Choisis au moins un ingrédient !"));
      return;
    }
    if (!recettesFiltrees.length) {
      resultats.appendChild(document.createTextNode("Aucune correspondance trouvée. Essaie d'autres ingrédients !"));
      return;
    }

    const total = recettesFiltrees.length;
    const totalPages = Math.ceil(total / RECETTES_PAR_PAGE);
    pageActuelle = Math.min(Math.max(1, pageActuelle), totalPages);

    const info = document.createElement("p");
    info.className = "jm-pagination-info";
    info.textContent = total + " recette(s) trouvée(s) • Page " + pageActuelle + " / " + totalPages;
    resultats.appendChild(info);

    const debut = (pageActuelle - 1) * RECETTES_PAR_PAGE;
    recettesFiltrees.slice(debut, debut + RECETTES_PAR_PAGE).forEach(recette => {
      const carte = document.createElement("div");
      carte.className = "jm-recette";

      const nom = document.createElement("p");
      nom.textContent = "🍴 " + recette.titre;

      const score = document.createElement("p");
      score.textContent = "❤️ " + recette.score + " / " + selection.size +
        " ingrédient(s) correspondant(s)";

      const correspondances = document.createElement("p");
      correspondances.className = "jm-correspondances";
      correspondances.textContent = "Ingrédients trouvés : " +
        recette.lignesTrouvees.join(", ");

      const lien = document.createElement("a");
      lien.href = recette.url;
      lien.target = "_blank";
      lien.rel = "noopener noreferrer";
      lien.textContent = "Voir la recette →";

      carte.append(nom, score, correspondances, lien);
      resultats.appendChild(carte);
    });

    if (total > RECETTES_PAR_PAGE) {
      const pagination = document.createElement("div");
      pagination.className = "jm-pagination";

      const precedent = document.createElement("button");
      precedent.textContent = "← Précédent";
      precedent.disabled = pageActuelle === 1;
      precedent.addEventListener("click", () => {
        pageActuelle--;
        afficherRecettes();
      });
      pagination.appendChild(precedent);

      for (let i = 1; i <= totalPages; i++) {
        const bouton = document.createElement("button");
        bouton.textContent = i;
        if (i === pageActuelle) {
          bouton.classList.add("active");
          bouton.setAttribute("aria-current", "page");
        }
        bouton.addEventListener("click", () => {
          pageActuelle = i;
          afficherRecettes();
        });
        pagination.appendChild(bouton);
      }

      const suivant = document.createElement("button");
      suivant.textContent = "Suivant →";
      suivant.disabled = pageActuelle === totalPages;
      suivant.addEventListener("click", () => {
        pageActuelle++;
        afficherRecettes();
      });
      pagination.appendChild(suivant);
      resultats.appendChild(pagination);
    }
  }

  function validerCatalogue(data) {
    return Array.isArray(data) && data.length > 0 &&
      data.every(r => r && typeof r.titre === "string" &&
        typeof r.url === "string" && Array.isArray(r.ingredients));
  }

  async function charger(force) {
    statut.textContent = "🔄 Chargement des recettes Jessica-Miam…";

    if (!force) {
      try {
        const cache = JSON.parse(localStorage.getItem(CACHE) || "null");
        if (cache && cache.date && validerCatalogue(cache.recettes)) {
          recettes = cache.recettes;
          construireCategories(recettes);
          if (Date.now() - cache.date < CACHE_DUREE) {
            statut.textContent = "❤️ " + recettes.length + " recettes disponibles";
            return;
          }
        }
      } catch (e) {
        // Cache absent ou illisible : on récupère le catalogue en ligne.
      }
    }

    try {
      const reponse = await fetch(catalogueUrl, { cache: "no-cache" });
      if (!reponse.ok) throw new Error("Catalogue indisponible (" + reponse.status + ")");
      const donnees = await reponse.json();
      if (!validerCatalogue(donnees)) throw new Error("Le catalogue reçu est incomplet.");

      recettes = donnees;
      construireCategories(recettes);
      try {
        localStorage.setItem(CACHE, JSON.stringify({ date: Date.now(), recettes }));
      } catch (e) {}

      statut.textContent = "❤️ " + recettes.length + " recettes disponibles • " +
        new Date().toLocaleTimeString("fr-FR");

      if (selection.size) rechercherCorrespondances();
    } catch (erreur) {
      statut.textContent = recettes.length
        ? "⚠️ Actualisation impossible. Les recettes déjà chargées sont conservées."
        : "⚠️ Impossible de charger les recettes pour le moment. Réessaie plus tard.";
      console.error("Frigo Jessica-Miam :", erreur);
    }
  }

  root.querySelector("#jm-chercher").addEventListener("click", rechercherCorrespondances);

  actualiserSelection();
  charger(false);
  window.setInterval(() => charger(true), CACHE_DUREE);
})();
