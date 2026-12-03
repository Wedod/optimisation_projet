# -*- coding: utf-8 -*-
"""Construit data.json (résumés) et streams/<cycliste>.json (séries décimées)."""
import json, re
from pathlib import Path
import numpy as np
import pandas as pd

RACINE = Path("Data_Cyclist_Tri/Sorties_velo")
PSY = Path("data_interne_psy")
OUT = Path(".")
DECIM = 10
DUREES = {"5s":5,"15s":15,"30s":30,"1min":60,"3min":180,"5min":300,"12min":720,"20min":1200}

def poids_de(nom):
    m = re.search(r"(\d+(?:\.\d+)?)kg", nom)
    return float(m.group(1)) if m else np.nan

def date_de(nom):
    m = re.search(r"(\d{4})[_-](\d{2})[_-](\d{2})", nom)
    return f"{m.group(1)}-{m.group(2)}-{m.group(3)}" if m else None

def best_power(w, n):
    if len(w) < n: return np.nan
    c = np.convolve(w, np.ones(n)/n, mode="valid")
    return float(np.nanmax(c))

def edwards(hr, fcmax, fcrepos=55.0, homme=True):
    """TRIMP Edwards, TRIMP Banister, minutes par zone, minutes sous Z1."""
    if not np.isfinite(fcmax) or fcmax <= 0: return np.nan, np.nan, [0]*5, 0.0
    p = hr / fcmax
    bornes = [(0.5,0.6,1),(0.6,0.7,2),(0.7,0.8,3),(0.8,0.9,4),(0.9,9,5)]
    mins = [float(np.sum((p >= a) & (p < b))) / 60.0 for a,b,_ in bornes]
    sous = float(np.sum(p < 0.5)) / 60.0
    edw = float(sum(m*k for m,k in zip(mins,[1,2,3,4,5])))
    x = np.clip((hr - fcrepos) / (fcmax - fcrepos), 0, 1)
    a, b = (0.64, 1.92) if homme else (0.86, 1.67)
    ban = float(np.sum((1/60.0) * x * a * np.exp(b * x)))
    return edw, ban, mins, sous

def lire(f):
    try:
        df = pd.read_csv(f, low_memory=False)
    except Exception:
        return None
    cols = {c.lower().strip(): c for c in df.columns}
    if "watts" not in cols or "secs" not in cols:
        return None
    df = df.rename(columns={v: k for k, v in cols.items()})
    if len(df) < 60 or df["watts"].notna().sum() < 30:
        return None
    return df

def traiter(f, cyc, poids):
    df = lire(f)
    if df is None: return None
    w = pd.to_numeric(df["watts"], errors="coerce").fillna(0).clip(lower=0).to_numpy(float)
    if w.max() <= 0: return None
    n = len(w); duree_h = n / 3600
    if "km" in df:
        kmv = pd.to_numeric(df["km"], errors="coerce").ffill().bfill()
        dist = float(kmv.iloc[-1] - kmv.iloc[0]) if len(kmv) else 0
    else:
        dist = 0
    if dist < 15: return None
    v = dist / duree_h if duree_h > 0 else 0
    if not (12 <= v <= 70): return None

    r30 = pd.Series(w).rolling(30, min_periods=1).mean().to_numpy()
    np_ = float((np.mean(r30**4)) ** 0.25)
    if np_ <= 0: return None

    hr = pd.to_numeric(df["hr"], errors="coerce").fillna(0).to_numpy(float) if "hr" in df else np.zeros(n)
    fcmax = float(np.nanmax(np.where(hr > 0, hr, np.nan))) if np.any(hr > 0) else np.nan
    trimp, ban, zmins, sous = edwards(hr, fcmax)

    s = {"cycliste": cyc, "d": date_de(f.name), "fichier": f.stem, "poids": poids,
         "duree_h": round(duree_h, 3), "km": round(dist, 1), "NP": round(np_, 1),
         "TSS": None, "IF": None,
         "trimp_edwards": round(trimp, 1) if np.isfinite(trimp) else None,
         "trimp_banister": round(ban, 1) if np.isfinite(ban) else None,
         "fc_moy": round(float(np.nanmean(np.where(hr > 0, hr, np.nan))), 0) if np.any(hr > 0) else None,
         "fc_max": round(fcmax, 0) if np.isfinite(fcmax) else None,
         "min_sous_Z1": round(sous, 1),
         "energie_kJ": round(float(np.sum(w)) / 1000, 0),
         "D_plus": None, "vitesse": round(v, 1)}
    for i, m in enumerate(zmins): s[f"min_Z{i+1}"] = round(m, 1)
    for k, dur in DUREES.items():
        bp = best_power(w, dur)
        s[k] = None if not np.isfinite(bp) else round(bp, 1)

    if "alt" in df:
        alt = pd.to_numeric(df["alt"], errors="coerce").ffill().bfill().to_numpy(float)
        s["D_plus"] = int(np.nansum(np.clip(np.diff(alt), 0, None)))
        s["alt_min"] = round(float(np.nanmin(alt)), 0)
        s["alt_max"] = round(float(np.nanmax(alt)), 0)

    serie = {"t": [], "w": [], "hr": [], "alt": [], "km": [], "lat": [], "lon": []}
    alt = pd.to_numeric(df["alt"], errors="coerce").ffill().bfill().to_numpy(float) if "alt" in df else np.full(n, np.nan)
    kmv = pd.to_numeric(df["km"], errors="coerce").ffill().bfill().to_numpy(float) if "km" in df else np.full(n, np.nan)
    lat = pd.to_numeric(df["lat"], errors="coerce").ffill().bfill().to_numpy(float) if "lat" in df else np.full(n, np.nan)
    lon = pd.to_numeric(df["lon"], errors="coerce").ffill().bfill().to_numpy(float) if "lon" in df else np.full(n, np.nan)
    wl, hrl = w.tolist(), hr.tolist()
    for i in range(0, n, DECIM):
        serie["t"].append(i)
        serie["w"].append(round(wl[i], 1))
        serie["hr"].append(round(hrl[i]))
        serie["alt"].append(None if not np.isfinite(alt[i]) else round(float(alt[i]), 1))
        serie["km"].append(None if not np.isfinite(kmv[i]) else round(float(kmv[i]), 2))
        serie["lat"].append(None if not np.isfinite(lat[i]) else round(float(lat[i]), 5))
        serie["lon"].append(None if not np.isfinite(lon[i]) else round(float(lon[i]), 5))
    return s, serie

def charger_psy():
    rpe, hooper = {}, []
    if not PSY.exists(): return rpe, hooper
    for f in sorted(PSY.glob("*.xlsx")):
        m = re.search(r"cycliste(\d+)", f.name, re.I)
        if not m: continue
        cyc = f"cyclist{m.group(1)}"
        try:
            x = pd.ExcelFile(f)
        except Exception:
            continue
        if len(x.sheet_names) > 0:
            d = x.parse(x.sheet_names[0])
            d.columns = [str(c).strip().lower() for c in d.columns]
            for _, r in d.iterrows():
                fich = str(r.get("fichier", "") or "").replace(".csv", "")
                if not fich: continue
                rpe[(cyc, fich)] = {k: (None if pd.isna(r.get(k)) else float(r.get(k)))
                                    for k in ("rpe", "lactate") if k in d.columns}
        if len(x.sheet_names) > 1:
            h = x.parse(x.sheet_names[1])
            h.columns = [str(c).strip().lower() for c in h.columns]
            for _, r in h.iterrows():
                dt = pd.to_datetime(r.get("date"), errors="coerce")
                if pd.isna(dt): continue
                hooper.append({"cycliste": cyc, "date": dt.strftime("%Y-%m-%d"),
                               "hooper_index": None if pd.isna(r.get("hooper_index")) else int(r.get("hooper_index"))})
    return rpe, hooper

def main():
    sessions, streams = [], {}
    RPE, HOOPER = charger_psy()
    if not RACINE.exists():
        raise SystemExit(f"Dossier introuvable : {RACINE.resolve()}")
    for d in sorted([p for p in RACINE.iterdir() if p.is_dir()]):
        cyc, poids = d.name, poids_de(d.name)
        fiches = sorted(d.rglob("*.csv"))
        print(f"{cyc} : {len(fiches)} fichiers")
        st = {}
        for f in fiches:
            r = traiter(f, cyc, poids)
            if r is None: continue
            s, serie = r
            psy = RPE.get((cyc, f.stem), {})
            s["rpe"] = psy.get("rpe"); s["lactate"] = psy.get("lactate")
            sessions.append(s); st[f.stem] = serie
        streams[cyc] = st
    df = pd.DataFrame(sessions)
    if df.empty:
        raise SystemExit("Aucune séance valide.")

    colonnes_num = ["duree_h", "km", "NP", "FTP", "IF", "TSS", "trimp_edwards",
                    "trimp_banister", "fc_moy", "fc_max", "srpe", "rpe", "lactate",
                    "energie_kJ", "D_plus", "vitesse", "min_sous_Z1",
                    "min_Z1", "min_Z2", "min_Z3", "min_Z4", "min_Z5"] + list(DUREES)
    for c in colonnes_num:
        if c not in df.columns:
            df[c] = np.nan
        df[c] = pd.to_numeric(df[c], errors="coerce")

    for cyc, g in df.groupby("cycliste"):
        ftp = 0.95 * g["20min"].max() if g["20min"].notna().any() else np.nan
        m = df["cycliste"] == cyc
        if np.isfinite(ftp):
            df.loc[m, "FTP"] = round(ftp, 0)
            df.loc[m, "IF"] = (df.loc[m, "NP"] / ftp).round(3)
            df.loc[m, "TSS"] = (df.loc[m, "duree_h"] * (df.loc[m, "IF"] ** 2) * 100).round(1)
        else:
            df.loc[m, ["FTP", "IF", "TSS"]] = np.nan
        df.loc[m, "TSS"] = (df.loc[m, "duree_h"] * (df.loc[m, "IF"] ** 2) * 100).round(1) if np.isfinite(ftp) else None
    df["srpe"] = (df["rpe"] * df["duree_h"] * 60).round(0)

    ppr, mensuel, scores = {}, {}, []
    bestes = df.groupby("cycliste")[list(DUREES)].max()
    zs = ((bestes - bestes.mean()) / bestes.std(ddof=0)).fillna(0.0)
    for cyc, g in df.groupby("cycliste"):
        p = {"poids": float(g["poids"].iloc[0])}
        for k in DUREES:
            p["max_" + k] = None if g[k].isna().all() else float(g[k].max())
        sub = [(180, p["max_3min"]), (300, p["max_5min"]), (720, p["max_12min"])]
        sub = [(t, w) for t, w in sub if w]
        if len(sub) == 3:
            t = np.array([x[0] for x in sub], float); w = np.array([x[1] for x in sub], float)
            b1, a1 = np.polyfit(t, w * t, 1)
            b2, a2 = np.polyfit(1 / t, w, 1)
            p["cp_Wt"], p["wp_Wt"] = round(float(b1), 0), round(float(a1 / 1000), 1)
            p["cp_P1t"], p["wp_P1t"] = round(float(a2), 0), round(float(b2 / 1000), 1)
        ppr[cyc] = p
        g2 = g.dropna(subset=["d"]).copy(); g2["mois"] = g2["d"].str[:7]
        mensuel[cyc] = [{"mois": m, "pma5": round(float(x["5min"].max()) / p["poids"], 2) if x["5min"].notna().any() else None,
                         "seuil20": round(float(x["20min"].max()) / p["poids"], 2) if x["20min"].notna().any() else None}
                        for m, x in g2.groupby("mois")]
        sc = {"cycliste": cyc}
        for k in DUREES:
            sc[k] = float(zs.loc[cyc, k])
        moy = np.mean([sc[k] for k in DUREES])
        for sp in ("sprinteur", "puncheur", "grimpeur", "rouleur"):
            cle = {"sprinteur": "5s", "puncheur": "1min", "grimpeur": "5min", "rouleur": "20min"}[sp]
            sc[sp] = round(sc[cle] - moy, 2)
        sc["profil"] = max(("sprinteur", "puncheur", "grimpeur", "rouleur"), key=lambda k: sc[k])
        scores.append(sc)

    cols = ["cycliste","d","fichier","poids","duree_h","km","NP","FTP","IF","TSS",
            "trimp_edwards","trimp_banister","fc_moy","fc_max","srpe","rpe","lactate",
            "energie_kJ","D_plus","vitesse","min_sous_Z1",
            "min_Z1","min_Z2","min_Z3","min_Z4","min_Z5"] + list(DUREES)
    out = {"sessions": df[cols].replace({np.nan: None}).to_dict("records"),
           "hooper": HOOPER, "scores": scores, "ppr": ppr, "mensuel": mensuel}
    (OUT / "data.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (OUT / "streams").mkdir(exist_ok=True)
    for cyc, st in streams.items():
        (OUT / "streams" / f"{cyc}.json").write_text(json.dumps(st, separators=(",", ":")), encoding="utf-8")
    print(f"{len(df)} séances · {df['cycliste'].nunique()} cyclistes")
    print("data.json et streams/ écrits")

if __name__ == "__main__":
    main()
