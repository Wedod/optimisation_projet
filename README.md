# Suivi de la charge de travail et de la performance en cyclisme

## 🔗 Accéder au site : [charge-cyclisme.onrender.com](https://charge-cyclisme.onrender.com)

Outil web d'analyse destiné au staff technique d'une équipe cycliste professionnelle (entraîneurs, directeurs sportifs). Projet réalisé en groupe pour l'UE *Méthodologie et optimisation de la performance sportive* (Université Rennes 2 / ENS Rennes).

## Objectif

Suivre et évaluer les cyclistes à partir de trois types de charge, avec une comparaison collective et des focus individuels :

- **Charge externe** : ce que le coureur a fait (puissance, NP, IF, TSS, énergie, dénivelé, zones de puissance, trace GPS).
- **Charge interne** : ce que cela lui a coûté (FC, TRIMP Edwards et Banister, lactate).
- **Charge perçue** : le ressenti (RPE, sRPE, indice de Hooper).

## Pages du site

| Page | Contenu |
|---|---|
| Équipe | Comparaison collective des cyclistes |
| Charge externe | Analyse d'une séance : puissance, zones, TSS, altitude, carte |
| Charge interne | FC, TRIMP, zones de FC, RPE, lactate |
| Suivi | Évolution dans le temps : CTL / ATL / TSB, rampe de charge, ACWR, sRPE et Hooper, cumuls |
| Profil de performance | Courbe puissance-durée, FTP, puissance critique |
| Méthodes | Formules et choix de visualisation |

## Méthodes principales

- **TSS** = durée × IF² × 100, avec IF = NP / FTP. La FTP est estimée à 0,95 × la meilleure puissance moyenne sur 20 min.
- **TRIMP** : Edwards (minutes par zone de FC pondérées de 1 à 5) et Banister.
- **sRPE** = RPE (CR10) × durée en minutes ; **indice de Hooper** = somme de 4 items notés de 1 à 7 (de 4 à 28).
- **Modèle forme-fatigue** : CTL (42 jours) et ATL (7 jours) sont des moyennes mobiles exponentielles de la charge quotidienne ; TSB = CTL − ATL.
- **ACWR** = charge des 7 derniers jours / (charge des 28 derniers jours ÷ 4).
- La charge peut être calculée en TSS, TRIMP ou sRPE : leurs unités ne sont pas comparables entre elles.

## Fonctionnement

1. `build_data.py` lit les CSV bruts (une ligne par seconde), nettoie les séances, calcule les indicateurs et écrit `data.json` ainsi que les séries détaillées dans `streams/`.
2. La page web (HTML/JavaScript, graphiques Plotly) charge ces fichiers et recalcule dans le navigateur les courbes qui dépendent des choix de l'utilisateur.
3. Le site est publié en statique sur Render, à partir de ce dépôt.

## Limites

- La CTL décrit la charge passée, pas la forme réelle.
- Un jour sans donnée est traité comme un jour de repos ; les périodes sans FC ou sans séance sont à interpréter avec prudence.
- Les données psychologiques (RPE, lactate, Hooper) sont fictives.
- Les séries de puissance affichées sont échantillonnées toutes les 10 s.

## Auteurs

Wedrik-Odal Caux, Timothée Jamin, Noé Gabillaud, Batu Demiriz
