const CATEGORY_RULES = [
  ["Fruits & légumes", /pomme|poire|banane|citron|orange|figue|abricot|fraise|framboise|myrtille|quetsche|prune|tomate|courgette|carotte|oignon|ail|échalote|poireau|pomme de terre|patate douce|champignon|épinard|salade|avocat|poivron|aubergine|brocoli|chou|concombre|herbe|persil|basilic|thym|ciboulette|menthe|coriandre|gingembre/i],
  ["Viandes, poissons & œufs", /œuf|oeuf|poulet|dinde|bœuf|boeuf|porc|jambon|lard|saumon|thon|crevette|poisson|moule|cabillaud|viande/i],
  ["Produits laitiers", /lait|beurre|crème|creme|yaourt|fromage|feta|mozzarella|parmesan|ricotta|mascarpone|chèvre|chevre|comté|comte|emmental|burrata/i],
  ["Épicerie & féculents", /farine|sucre|levure|pâte|pate|riz|pâtes|pates|lentille|pois chiche|haricot|semoule|avoine|maïzena|chapelure|couscous|quinoa|pain|biscuit|chocolat|cacao|miel|confiture|huile|vinaigre|sel|poivre|épice|epice|cannelle|vanille|curry|noisette|amande|noix|pistache|noix de coco|tomate séchée/i]
];

const norm = s => (s || "").toLocaleLowerCase("fr").normalize("NFD").replace(/[\u0300-\u036f]/g,"").replace(/[’']/g," ").replace(/[^a-z0-9 ]/g," ").replace(/\s+/g," ").trim();
const STOP = new Set(["de","du","des","la","le","les","un","une","d","a","au","aux","et","ou","pour","facultatif","option","frais","fraiche","fraiches","frais","mou","molle","fondu","fondue","tiède","tiede","sec","seche","seches","liquide","en poudre","environ","selon"]);
function cleanIngredient(raw) {
  let s = raw.replace(/^[^\p{L}\p{N}]*/u,"").replace(/^\s*(?:\d+[½¼¾.,/]?\d*\s*)?(?:g|kg|mg|ml|cl|l|c\.?\s*à\s*(?:café|soupe)|cuillères? à (?:café|soupe)|sachets?|pincées?|tranches?|gousses?|boules?|boîtes?|boites?)\b\s*/i,"");
  s = s.replace(/^\s*\d+(?:[.,]\d+)?\s*/,"").replace(/\([^)]*\)/g," ").replace(/:.*/,"").replace(/\s+(?:pour la dorure|pour servir|facultatif|optionnel).*$/i,"").trim();
  s = s.replace(/^(?:de |d['’]|du |des |la |le |les |un |une )/i,"");
  s = s.replace(/\s+/g," ").replace(/[,.]+$/,"").trim();
  if (s.length < 2 || s.length > 42) return "";
  const n = norm(s);
  if (!n || STOP.has(n)) return "";
  return s.charAt(0).toLocaleUpperCase("fr") + s.slice(1);
}
function categoryFor(name) {
  const n = norm(name);
  for (const [label, re] of CATEGORY_RULES) if (re.test(n)) return label;
  return "Autres";
}
function makeCatalogue(recipes) {
  const map = new Map();
  recipes.forEach(r => (r.ingredients || []).forEach(raw => {
    const name = cleanIngredient(raw);
    if (!name) return;
    const key = norm(name);
    if (!map.has(key) || name.length < map.get(key).length) map.set(key,name);
  }));
  return [...map.values()].sort((a,b)=>a.localeCompare(b,"fr"));
}
function ingredientMatches(recipeIngredient, selected) {
  const a = norm(recipeIngredient), b = norm(selected);
  if (!a || !b) return false;
  return a.includes(b) || b.includes(a) || (b.endsWith("s") && a.includes(b.slice(0,-1)));
}
let recipes = [], catalogue = [], selected = new Set();
const $ = id => document.getElementById(id);
function renderIngredients() {
  const query = norm($("ingredient-search").value);
  const filtered = catalogue.filter(x => !query || norm(x).includes(query));
  const groups = new Map();
  filtered.forEach(x => { const c=categoryFor(x); if(!groups.has(c))groups.set(c,[]); groups.get(c).push(x); });
  $("ingredient-groups").innerHTML = groups.size ? [...groups].map(([cat,items]) =>
    `<section class="group"><h3>${cat}</h3><div class="ingredient-list">${items.map(x =>
      `<label class="ingredient"><input type="checkbox" data-ingredient="${encodeURIComponent(x)}" ${selected.has(norm(x))?"checked":""}><span>${x}</span></label>`
    ).join("")}</div></section>`).join("") : `<p class="muted">Aucun ingrédient trouvé.</p>`;
  $("ingredient-groups").querySelectorAll("input").forEach(input => input.addEventListener("change", e => {
    const name = decodeURIComponent(e.target.dataset.ingredient), key=norm(name);
    e.target.checked ? selected.add(key) : selected.delete(key);
    renderStats(); renderRecipes();
  }));
}
function recipeScore(recipe) {
  const ingredients = recipe.ingredients || [];
  if (!selected.size) return {matched:0,total:ingredients.length,missing:ingredients.length,percent:0};
  const matched = ingredients.filter(line => [...selected].some(s => ingredientMatches(line,s)));
  const total = ingredients.length || 1;
  return {matched:matched.length,total,missing:Math.max(0,total-matched.length),percent:Math.round(matched.length/total*100)};
}
function renderStats() {
  $("recipe-count").textContent = `${recipes.length} recettes indexées`;
  $("ingredient-count").textContent = `${selected.size} ingrédient${selected.size>1?"s":""} coché${selected.size>1?"s":""}`;
}
function renderRecipes() {
  const mode=$("match-mode").value;
  let ranked=recipes.map(recipe=>({recipe,score:recipeScore(recipe)}));
  if(selected.size) ranked.sort((a,b)=>b.score.percent-a.score.percent || a.score.missing-b.score.missing);
  if(mode==="best" && selected.size) ranked=ranked.filter(x=>x.score.matched>0).slice(0,60);
  if(mode==="exact" && selected.size) ranked=ranked.filter(x=>x.score.missing===0);
  if(!selected.size && mode!=="all") ranked=[];
  $("results-summary").textContent = !selected.size
    ? `${recipes.length} recettes disponibles. Coche les ingrédients que tu as pour les classer selon ce qui correspond à ton frigo.`
    : `${ranked.length} recette${ranked.length>1?"s":""} affichée${ranked.length>1?"s":""} pour ${selected.size} ingrédient${selected.size>1?"s":""} coché${selected.size>1?"s":""}.`;
  $("recipe-results").innerHTML = ranked.length ? ranked.map(({recipe:r,score:s}) => {
    const missing = (r.ingredients||[]).filter(line=>![...selected].some(k=>ingredientMatches(line,k))).slice(0,4);
    const missingText = s.missing===0 ? "Tous les ingrédients semblent correspondre." :
      `<strong>À vérifier / prévoir :</strong> ${missing.join(", ")}${s.missing>4?"…":""}`;
    return `<article class="recipe-card"><h3>${r.titre}</h3><div class="recipe-meta">${s.matched} ingrédient(s) correspondant(s) · ${s.percent}% des lignes détectées</div><div class="bar"><span style="width:${s.percent}%"></span></div><p class="missing">${missingText}</p><a class="recipe-link" href="${r.url}" target="_blank" rel="noopener noreferrer">Voir la recette ↗</a></article>`;
  }).join("") : `<div class="empty">${selected.size ? "Aucune recette ne correspond au filtre choisi. Essaie « Toutes les recettes » ou coche d’autres ingrédients." : "Coche des ingrédients dans la colonne de gauche pour découvrir les recettes."}</div>`;
}
$("ingredient-search").addEventListener("input",renderIngredients);
$("match-mode").addEventListener("change",renderRecipes);
$("clear-all").addEventListener("click",()=>{selected.clear();renderIngredients();renderStats();renderRecipes();});
fetch("recettes.json").then(r=>{if(!r.ok)throw new Error("Impossible de charger recettes.json");return r.json();}).then(data=>{
  recipes=data; catalogue=makeCatalogue(recipes); renderIngredients(); renderStats(); renderRecipes();
}).catch(err=>{
  $("ingredient-groups").innerHTML=`<p class="muted">Erreur de chargement des recettes. Ouvre le projet avec un petit serveur local ou publie-le sur GitHub Pages.</p>`;
  $("results-summary").textContent=err.message;
});
