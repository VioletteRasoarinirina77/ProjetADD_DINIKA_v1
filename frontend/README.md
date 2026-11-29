# DINIKA — Frontend (interface React)

Espace Trader de DINIKA : barre latérale (Tableau de bord D7, Paper Trading D8, Flux temps réel, Piste QUANT,
Historique, Profil). L'interface **ne calcule rien** et n'importe aucun code du backend : elle lit et envoie tout par
l'API HTTP du backend (fichier `src/api.js`).

## Organisation

| Dossier ou fichier | Rôle |
|---|---|
| `src/App.jsx` | Mise en page : barre latérale, en-tête, choix de l'instrument, page ouverte |
| `src/navigation.js` | Plan des rubriques et des pages (adresses `#tableau`, `#risque`…) |
| `src/api.js` | **Seul point de contact avec le backend** (adresse : `VITE_API_URL`) |
| `src/composants/` | Écrans et éléments d'affichage |
| `src/preferences.js` | Préférences du trader, gardées dans le navigateur |
| `src/test/` | Tests Vitest |

## Configurer l'adresse du backend

Copier `.env.example` en `.env` si le backend n'est pas sur `http://localhost:8002`. Le backend doit autoriser
l'adresse de l'interface (variable `DINIKA_CORS_ORIGINES`, par défaut `localhost:5173` et `localhost:8080`).

## Lancer et tester (depuis `frontend\`)

```bat
npm ci
npm run dev      :: http://localhost:5173
npm test         :: tests de l'interface
npm run build    :: version de production (dist/)
```

## Image Docker

`Dockerfile` (contexte : ce dossier) : construction Node, service par nginx sur le port 80 (8080 sur l'hôte).
`VITE_API_URL` est figée au moment de la construction.
