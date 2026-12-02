"""Lit les CSV bruts (puissance, FC) + les CSV psy et écrit data.json pour dashboard.html."""
import re, json
from pathlib import Path
import numpy as np
import pandas as pd

# ---------- À ADAPTER ----------
RACINE = Path("Data_Cyclist_Tri/Sorties_velo")
PSY = Path("data_interne_psy")
MOTIF_SEANCES = "*seances*.csv"      # noms de vos fichiers psy
MOTIF_HOOPER = "*hooper*.csv"
SORTIE = "data.json"
# --------------------------------
DUREES = {"5s": 5, "15s": 15, "30s": 30, "1min": 60, "5min": 300, "20min": 1200}
DIST_MIN_KM, V_MIN, V_MAX = 15, 12, 70      # filtre des sorties (comme dans vos notebooks)
BORNES = [0.5, 0.6, 0.7, 0.8, 0.9]          # zones d'Edwards (% FC max)
GAP_MAX_S = 5                               # un trou > 5 s n'est pas du temps d'effort
SEUIL_SPECIALITE, ECART_MIN = 0.5, 0.25


def norm_cols(df):
    df.columns = df.columns.astype(str).str.strip().str.lower().str.replace("\ufeff", "", regex=False)
    return df


def puissance_normalisee(w):
    lisse = w.rolling(30).mean().dropna()
    return float((lisse ** 4).mean() ** 0.25) if len(lisse) else np.nan


def analyser_fichier(f, cyc, poids):
    df = norm_cols(pd.read_csv(f))
    if "secs" not in df or "watts" not in df or len(df) < 60:
        return None
    for c in ["secs", "km", "hr", "watts"]:
        if c in df:
            df[c] = pd.to_numeric(df[c], errors="coerce")
    dt = df["secs"].diff().fillna(1).clip(lower=0, upper=GAP_MAX_S)
    duree_h = dt.sum() / 3600
    dist = df["km"].max() - df["km"].min() if "km" in df else np.nan
    v = dist / duree_h if duree_h > 0 else np.nan
    if not (dist >= DIST_MIN_KM and V_MIN <= v <= V_MAX):      # NaN -> sortie écartée
        return None
    w = df["watts"].dropna().reset_index(drop=True)
    np_ = puissance_normalisee(w)
    if not np_ > 0:
        return None

    hist = pd.Series(dtype=float)                               # secondes passées à chaque FC
    if "hr" in df:
        hr = df["hr"].where((df["hr"] >= 30) & (df["hr"] <= 230)).interpolate(limit=10, limit_area="inside")
        d = pd.DataFrame({"hr": hr.round(), "dt": dt}).dropna()
        hist = d.groupby("hr")["dt"].sum()

    ligne = {"cycliste": cyc, "seance": f.stem, "poids": poids, "duree_h": duree_h, "NP": np_,
             "P20": w.rolling(1200).mean().max(), "_hist": hist}
    for nom, s in DUREES.items():
        ligne[nom] = w.rolling(s).mean().max()                  # fenêtre complète obligatoire
    return ligne


# ---------- 1. Lecture des CSV de séances ----------
rows = []
for dossier in sorted(p for p in RACINE.iterdir() if p.is_dir()):
    m = re.search(r"(\d+)\s*kg", dossier.name)
    poids = float(m.group(1)) if m else np.nan
    fichiers = sorted(dossier.rglob("*.csv"))
    n0 = len(rows)
    for i, f in enumerate(fichiers, 1):
        try:
            r = analyser_fichier(f, dossier.name, poids)
        except Exception as e:
            print(f"  ignoré : {f.name} ({e})")
            continue
        if r:
            rows.append(r)
        if i % 50 == 0:
            print(f"  {dossier.name} : {i}/{len(fichiers)}")
    print(f"{dossier.name} : {len(rows) - n0} séances gardées sur {len(fichiers)}")
ext = pd.DataFrame(rows)

# ---------- 2. Charge externe : FTP, IF, TSS ----------
ext["FTP"] = ext["cycliste"].map(ext.groupby("cycliste")["P20"].max() * 0.95)
ext["IF"] = ext["NP"] / ext["FTP"]
ext["TSS"] = ext["duree_h"] * ext["IF"] ** 2 * 100
ext["d"] = pd.to_datetime(ext["seance"], format="%Y_%m_%d_%H_%M_%S", errors="coerce").dt.strftime("%Y-%m-%d")

# ---------- 3. Charge interne : FC max, zones, TRIMP Edwards ----------
fcmax = {}
for c, g in ext.groupby("cycliste"):
    h = pd.concat(g["_hist"].tolist()).groupby(level=0).sum()
    ok = h[h >= 10]                                  # >= 10 s cumulées : évite les pics de capteur
    fcmax[c] = ok.index.max() if len(ok) else np.nan
print("FC max :", fcmax)


def zones(h, fm):
    if h.empty or pd.isna(fm):
        return [np.nan] * 5
    z = np.digitize(h.index.values / fm, BORNES)     # 0 = <50 %, 1..5 = Z1..Z5
    mins = h.values / 60
    return [mins[z == k].sum() for k in range(1, 6)]


Z = [f"min_Z{i}" for i in range(1, 6)]
ext[Z] = [zones(h, fcmax[c]) for h, c in zip(ext["_hist"], ext["cycliste"])]
ext["trimp_edwards"] = sum(ext[f"min_Z{k}"] * k for k in range(1, 6))
ext = ext.drop(columns="_hist")

# ---------- 4. Données psy : RPE, lactate, Hooper ----------
def lire_psy(motif):
    fs = list(PSY.rglob(motif))
    print(motif, "->", [f.name for f in fs])
    if not fs:
        raise FileNotFoundError(f"Aucun fichier '{motif}' dans {PSY}")
    return pd.concat([norm_cols(pd.read_csv(f)) for f in fs], ignore_index=True)


seances = lire_psy(MOTIF_SEANCES)
seances["seance"] = seances["fichier"].astype(str).str.strip().str.replace(".csv", "", regex=False)
seances["cycliste"] = seances["cycliste"].astype(str).str.strip()
seances = seances[["cycliste", "seance", "rpe", "lactate"]].drop_duplicates(["cycliste", "seance"])
ext = ext.merge(seances, on=["cycliste", "seance"], how="left")
print(f"RPE trouvé pour {ext.rpe.notna().mean() * 100:.0f} % des séances")
ext["srpe"] = ext["rpe"] * ext["duree_h"] * 60       # sRPE de Foster (UA)

hooper = lire_psy(MOTIF_HOOPER)
hooper["cycliste"] = hooper["cycliste"].astype(str).str.strip()
hooper["date"] = pd.to_datetime(hooper["date"], errors="coerce").dt.strftime("%Y-%m-%d")
hooper["hooper_index"] = hooper[["sommeil", "stress", "fatigue", "courbatures"]].sum(axis=1, min_count=4)

# ---------- 5. Profil de performance (scores relatifs au groupe) ----------
mmp_w = ext.groupby("cycliste")[list(DUREES)].max()
mmp_wkg = mmp_w.div(ext.groupby("cycliste")["poids"].first(), axis=0)
z = lambda s: (s - s.mean()) / s.std(ddof=0)
zw = mmp_wkg.apply(z)
niveau = zw[["5s", "1min", "5min", "20min"]].mean(axis=1)    # niveau général
spec = zw.sub(niveau, axis=0)                                # écart au niveau = spécialité
scores = pd.DataFrame({
    "sprinteur": spec[["5s", "15s"]].mean(axis=1),
    "puncheur": spec[["30s", "1min"]].mean(axis=1),
    "grimpeur": spec[["5min", "20min"]].mean(axis=1),
    "rouleur": z(mmp_w["20min"]) - niveau,
})


def libelle(l):
    o = l.sort_values(ascending=False)
    if o.iloc[0] < SEUIL_SPECIALITE:
        return "polyvalent"
    return f"{o.index[0]} / {o.index[1]}" if o.iloc[0] - o.iloc[1] < ECART_MIN else o.index[0]


scores["profil"] = scores.apply(libelle, axis=1)
scores = scores.reset_index()

# ---------- 6. Export ----------
cols = ["cycliste", "seance", "d", "poids", "duree_h", "NP", "FTP", "IF", "TSS", *DUREES,
        "trimp_edwards", "srpe", "rpe", "lactate", *Z]
rec = lambda df: json.loads(df.to_json(orient="records"))   # NaN -> null
with open(SORTIE, "w", encoding="utf-8") as f:
    json.dump({"sessions": rec(ext[cols]), "hooper": rec(hooper[["cycliste", "date", "sommeil", "stress",
              "fatigue", "courbatures", "hooper_index"]]), "scores": rec(scores)}, f, ensure_ascii=False)
print(f"\n{SORTIE} écrit : {len(ext)} séances, {ext.cycliste.nunique()} cyclistes")
print(scores.round(2))

    # ---------- 7. Fichier HTML autonome ----------
CDN = '<script src="https://cdnjs.cloudflare.com/ajax/libs/plotly.js/2.35.2/plotly.min.js"></script>'
DATA_TAG = '<script src="data.js"></script>'

html = Path("Dashboard.html").read_text(encoding="utf-8")
assert CDN in html, "Ligne Plotly CDN introuvable dans Dashboard.html"
assert DATA_TAG in html, "Ligne data.js introuvable dans Dashboard.html"

plotly_js = Path("plotly-2.35.2.min.js").read_text(encoding="utf-8")
donnees = Path(SORTIE).read_text(encoding="utf-8")

html = html.replace(CDN, "<script>" + plotly_js + "</script>")
html = html.replace(DATA_TAG, "<script>window.DATA=" + donnees + ";</script>")

Path("Dashboard_final.html").write_text(html, encoding="utf-8")
print("Dashboard_final.html écrit")