# Jessica Miam — Mon frigo

Première version de l’application web qui permet de cocher les ingrédients disponibles et de retrouver les recettes de Jessica Miam.

## Contenu
- `index.html` : interface de l’application
- `styles.css` : mise en page responsive
- `app.js` : recherche et classement des recettes
- `recettes.json` : copie de l’index fourni, soit 259 recettes

## Tester sur son ordinateur
Le navigateur bloque parfois le chargement du fichier JSON si on ouvre directement `index.html`. Lance plutôt un serveur local depuis ce dossier :

```bash
python -m http.server 8000
```

Puis ouvre http://localhost:8000.

## Publier gratuitement avec GitHub Pages
1. Créer un dépôt GitHub nommé `jessica-miam-frigo`.
2. Ajouter les quatre fichiers du projet à la racine du dépôt.
3. Dans GitHub : **Settings → Pages**.
4. Choisir **Deploy from a branch**, branche `main`, dossier `/ (root)`, puis enregistrer.
5. GitHub fournira l’adresse publique du site.

## À savoir
- Le frigo est alimenté manuellement en cochant les ingrédients.
- Le score de correspondance est une première estimation basée sur les libellés des ingrédients ; les quantités, substitutions et variantes doivent être affinées.
- La liste d’ingrédients est générée automatiquement depuis les lignes du fichier de recettes. Certaines formulations peuvent donc être imparfaites.
- L’index n’a pas encore été comparé de façon exhaustive à l’ensemble des articles publiés sur Overblog. Les liens ouvrent les articles originaux.
- Cette version ne se connecte pas à un réfrigérateur connecté et ne sauvegarde pas encore les cases cochées après fermeture.
