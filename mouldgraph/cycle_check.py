# -*- coding: utf-8 -*-
"""Controlli di affidabilita' del ciclo e utilita' per i grafici.

- extend_ticks: usato dai generatori PDF per non tagliare i dati fuori
  dall'asse del tempo. Le linee sono sempre continue, come nei PDF originali:
  i dati mancanti vengono solo segnalati negli avvisi (find_gaps).
- check_cycle: elenco di avvisi in italiano semplice, mostrati nel tab
  Grafici prima di generare il PDF.
"""
import os
import re
import math
from collections import Counter, defaultdict
from datetime import datetime


# -- Utilita' grafici -------------------------------------------------------

def median_step(xs):
    """Passo di campionamento tipico (mediana delle differenze)."""
    d = sorted(b - a for a, b in zip(xs, xs[1:]) if b > a)
    if not d:
        return 0.0
    return d[len(d) // 2]


def gap_threshold(xs):
    """Oltre questa distanza tra due campioni c'e' un buco nei dati.

    Tiene conto del campionamento variabile (Cannon: 1 s in chiusura,
    30 s a regime): soglia = la maggiore tra 20 s, 3 volte il passo tipico
    e 1,5 volte il passo lungo abituale (90 percentile, max 90 s)."""
    d = sorted(b - a for a, b in zip(xs, xs[1:]) if b > a)
    if not d:
        return float("inf")
    med = d[len(d) // 2]
    p90 = d[min(len(d) - 1, int(len(d) * 0.9))]
    # il passo lungo e' limitato a 90 s: in file con pochi campioni il
    # percentile potrebbe coincidere con il buco stesso
    return max(20.0, 3.0 * med, min(1.5 * p90, 90.0))


def find_gaps(xs):
    """Ritorna [(x_prima, x_dopo)] per ogni buco nei dati."""
    th = gap_threshold(xs)
    return [(a, b) for a, b in zip(xs, xs[1:]) if b - a > th]


def extend_ticks(ticks, xmax):
    """Allunga la lista di tacche (stesso passo) finche' copre xmax."""
    ticks = list(ticks)
    if not ticks or xmax is None or len(ticks) < 2:
        return ticks
    step = ticks[-1] - ticks[-2]
    if step <= 0:
        return ticks
    while ticks[-1] < xmax:
        ticks.append(ticks[-1] + step)
    return ticks


def data_xmax(data):
    """Tempo massimo presente nei dati {param: [(sec, val, step, sp)]}."""
    m = None
    for pts in data.values():
        for p in pts:
            if isinstance(p[0], (int, float)) and (m is None or p[0] > m):
                m = p[0]
    return m


def setpoint_of(data, keys, default):
    """Setpoint letto dal file (valore piu' frequente), altrimenti default."""
    c = Counter()
    for k in keys:
        for p in data.get(k, []):
            sp = p[3] if len(p) > 3 else None
            if isinstance(sp, (int, float)) and not math.isnan(sp):
                c[round(sp, 3)] += 1
    return c.most_common(1)[0][0] if c else default


# -- Lettura grezza del CSV long-format (per i controlli) --------------------

def _read_text(path):
    with open(path, "rb") as f:
        raw = f.read()
    for enc in ("utf-8-sig", "utf-8", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("latin-1", errors="replace")


def is_unreadable(path):
    """True se il file non e' testo (es. file rovinato con caratteri strani)."""
    try:
        with open(path, "rb") as f:
            raw = f.read(4096)
    except Exception:
        return True
    if not raw:
        return True
    if b"\x00" in raw:
        return True
    ok = sum(1 for c in raw if 32 <= c < 127 or c in (9, 10, 13) or c >= 0xC0)
    return ok / len(raw) < 0.90


_TS_FMTS = ("%d_%m_%Y_%H_%M_%S", "%Y-%m-%dT%H:%M:%S", "%Y-%m-%d %H:%M:%S",
            "%d/%m/%Y %H:%M:%S", "%Y-%m-%dT%H:%M:%S.%f")


def _parse_ts(s):
    s = s.strip().rstrip("Z")
    for fmt in _TS_FMTS:
        try:
            return datetime.strptime(s, fmt)
        except Exception:
            pass
    return None


def read_long_rows(csv_path):
    """Righe del CSV come dict (Partita, IdCiclo, Parametro, _ts, Valore)."""
    lines = [l for l in _read_text(csv_path).splitlines() if l.strip()]
    start = 1 if lines and lines[0].upper().startswith("REPORT") else 0
    if start >= len(lines):
        return []
    hdr = [h.strip() for h in lines[start].split(",")]
    sep = ";" if (start + 1 < len(lines) and ";" in lines[start + 1]) else ","
    if sep == "," and len(hdr) == 1:
        hdr = [h.strip() for h in lines[start].split(";")]
    rows = []
    for l in lines[start + 1:]:
        parts = l.split(sep)
        r = {h: parts[i].strip() if i < len(parts) else "" for i, h in enumerate(hdr)}
        r["_ts"] = _parse_ts(r.get("Timestamp", ""))
        rows.append(r)
    return rows


def file_cycle_number(path):
    """Numero di ciclo dal nome file: CN016-C01_26184_..., FORZA_26184.CSV."""
    b = os.path.basename(path)
    m = re.search(r"[A-Z]{2}\d{3}-C\d{2}_(\d+)_", b, re.IGNORECASE)
    if m:
        return m.group(1)
    m = re.search(r"(?:FORZA|POSIZIONE|TEMPS_SUP|TEMPS_INF|VUOTO_SUP|VUOTO_INF|DATI_GENERALI)_(\d+)\.csv$",
                  b, re.IGNORECASE)
    return m.group(1) if m else None


# -- Controlli ---------------------------------------------------------------

ERR = "errore"      # il grafico e' sicuramente sbagliato
WARN = "avviso"     # da verificare


def _fmt_t(dt):
    return dt.strftime("%H:%M:%S") if dt else "?"


def _fmt_dur(sec):
    sec = int(round(sec))
    if sec < 120:
        return f"{sec} s"
    return f"{sec // 60} min {sec % 60:02d} s"


def _expected_seconds(pr):
    """Durata registrata attesa per il profilo (fine dell'asse previsto)."""
    for k in ("x_max",):
        if pr.get(k):
            return float(pr[k])
    for k in ("x_ticks_forza", "x_ticks_tv", "x_ticks"):
        if pr.get(k):
            return float(pr[k][-1])
    return None


def force_out_of_limits(data, pr=None, share=0.25):
    """Avviso se la forza resta lontana dal suo setpoint (oltre la
    tolleranza del profilo, di solito 1000 kN) per piu' di 'share' del
    ciclo. Usa solo i punti che hanno il setpoint nel CSV (Cannon).
    Il tempo e' pesato sulla durata di ogni campione, cosi' i tratti
    campionati fitti (chiusura) non contano piu' del resto."""
    pr = pr or {}
    tol = pr.get("forza_delta") or 1000.0
    worst = None
    for k in ("F1", "F2", "F3", "F4"):
        pts = sorted({p[0]: p for p in data.get(k, [])
                      if len(p) > 3 and isinstance(p[1], (int, float))
                      and isinstance(p[3], (int, float))}.values())
        if len(pts) < 5:
            continue
        tot = pts[-1][0] - pts[0][0]
        if tot <= 0:
            continue
        out_t = 0.0; ex = None
        for a, b in zip(pts, pts[1:]):
            dt = b[0] - a[0]
            if abs(a[1] - a[3]) > tol:
                out_t += dt
                if ex is None or abs(a[1] - a[3]) > abs(ex[1] - ex[3]):
                    ex = a
        frac = out_t / tot
        if frac > share and (worst is None or frac > worst[1]):
            worst = (k, frac, ex)
    if not worst:
        return None
    k, frac, ex = worst
    return (f"Forza fuori dai limiti per gran parte del ciclo ({frac*100:.0f}% del tempo): "
            f"es. {k} {ex[1]:.0f} kN con setpoint {ex[3]:.0f} kN. "
            f"Controllare il ciclo sulla pressa.")


def check_cycle(csv_path, data, meta, pr=None, native_paths=None, native_meta=None):
    """Ritorna lista di (livello, testo) con i problemi trovati.

    csv_path: CSV del ciclo; data/meta: dati gia' letti (eventualmente uniti
    ai nativi); pr: profilo stampo; native_paths: {tipo: path}.
    """
    pr = pr or {}
    native_paths = native_paths or {}
    native_meta = native_meta or {}
    out = []

    rows = []
    try:
        rows = read_long_rows(csv_path) if csv_path else []
    except Exception as e:
        out.append((ERR, f"Impossibile leggere il CSV: {e}"))

    if rows:
        ts_rows = [r for r in rows if r["_ts"]]
        times = sorted(set(r["_ts"] for r in ts_rows))

        # 1. piu' cicli nello stesso file
        cicli = list(dict.fromkeys(r.get("IdCiclo", "") for r in rows if r.get("IdCiclo")))
        if len(cicli) > 1:
            out.append((ERR, f"Il CSV contiene piu' cicli: {', '.join(cicli)}."))

        # 2. partita che cambia durante il ciclo (non segnala piu' partite
        #    presenti insieme per tutto il ciclo, normale su Cannon)
        by_part = defaultdict(set)
        for r in ts_rows:
            by_part[r.get("Partita", "")].add(r["_ts"])
        if len(by_part) > 1 and times:
            alltimes = set(times)
            partial = [p for p, ts in by_part.items() if len(ts) < 0.9 * len(alltimes)]
            if partial:
                desc = []
                for p, ts in sorted(by_part.items(), key=lambda kv: min(kv[1])):
                    desc.append(f"{p} ({_fmt_t(min(ts))}-{_fmt_t(max(ts))})")
                out.append((ERR, "La partita cambia durante il ciclo: " + ", ".join(desc) + "."))

        # 3. buchi nei dati
        if len(times) > 2:
            secs = [(t - times[0]).total_seconds() for t in times]
            for a, b in find_gaps(secs):
                ta = times[secs.index(a)]; tb = times[secs.index(b)]
                out.append((ERR, f"Mancano i dati dalle {_fmt_t(ta)} alle {_fmt_t(tb)} "
                                 f"({_fmt_dur(b - a)})."))

            # 4. durata registrata rispetto a quella attesa per lo stampo
            exp = _expected_seconds(pr)
            dur = secs[-1]
            if exp and dur < 0.85 * exp:
                out.append((WARN, f"Registrazione piu' corta del solito: {_fmt_dur(dur)} "
                                  f"invece di circa {_fmt_dur(exp)}. Il ciclo potrebbe essere incompleto."))
            elif exp and dur > 1.25 * exp:
                out.append((WARN, f"Registrazione piu' lunga del solito: {_fmt_dur(dur)} "
                                  f"invece di circa {_fmt_dur(exp)}."))

        # 5. numero ciclo nel file diverso dal nome del file
        # (lo sfalsamento di 1 e' un difetto noto dei CSV Persico: non lo
        #  segnaliamo ogni volta, solo differenze diverse)
        n_file = file_cycle_number(csv_path)
        known_shift = n_file and n_file.isdigit() and all(
            c.isdigit() and int(c) == int(n_file) - 1 for c in cicli)
        if n_file and cicli and n_file not in cicli and not known_shift:
            out.append((WARN, f"Il nome del file indica il ciclo {n_file}, ma dentro c'e' scritto "
                              f"ciclo {', '.join(cicli)}."))

    # 6. vuoto: rilascio finale e livello. Si usa il CSV (piu' fitto: i file
    #    nativi possono finire pochi secondi prima del rilascio), altrimenti
    #    i dati caricati. Serie sempre a ~0 = vuoto non usato sullo stampo.
    vac = {}
    for r in rows:
        if r.get("Parametro") in ("VI1", "VI2", "VI3", "VI4") and r["_ts"]:
            try:
                vac.setdefault(r["Parametro"], {})[r["_ts"]] = float(r.get("Valore", "").replace(",", "."))
            except ValueError:
                pass
    vac = {k: [v for _, v in sorted(d.items())] for k, d in vac.items()}
    for k in ("VI1", "VI2", "VI3", "VI4"):
        if k not in vac and data.get(k):
            vac[k] = [p[1] for p in sorted(data[k]) if isinstance(p[1], (int, float))]
    vac_all = {k: ys for k, ys in vac.items() if ys}
    # Persico in mbar, Cannon/Krauss in bar: soglia "vuoto tirato"
    deep = -100.0 if pr.get("persico") else -0.3
    vac = {k: ys for k, ys in vac.items() if ys and min(ys) < deep}   # solo vuoto realmente usato
    vac_keys = sorted(vac)
    for k in vac_keys:
        ys = vac[k]
        if len(ys) >= 5 and ys[-1] < 0.7 * min(ys):
            out.append((WARN, f"{k}: il vuoto non viene rilasciato a fine registrazione. "
                              f"Il ciclo potrebbe essersi interrotto prima della fine."))
            break
    rng = pr.get("vuoto_range")
    if pr.get("persico"):
        lo, hi = rng if rng else (-1000, -200)
        for k in sorted(vac_all):
            ys = sorted(vac_all[k])
            if max(abs(y) for y in ys) < 20:   # vuoto non usato su questo stampo
                continue
            med = ys[len(ys) // 2]
            if med > hi:
                out.append((WARN, f"{k}: vuoto insufficiente per gran parte del ciclo "
                                  f"(circa {med:.0f} mbar, atteso sotto {hi:.0f})."))

    # 6b. forza fuori dai limiti (Set +/- tolleranza) per buona parte del ciclo
    fw = force_out_of_limits(data, pr)
    if fw:
        out.append((WARN, fw))

    # 7. file nativi
    if native_paths:
        bad = [os.path.basename(p) for p in native_paths.values() if is_unreadable(p)]
        for b in bad:
            out.append((ERR, f"Il file {b} e' illeggibile (caratteri incomprensibili): "
                             f"i suoi dati non vengono usati."))
        nums = {file_cycle_number(p) for p in native_paths.values()} - {None}
        if len(nums) > 1:
            out.append((ERR, f"I file nativi appartengono a cicli diversi: {', '.join(sorted(nums))}."))
        n_csv = file_cycle_number(csv_path) if csv_path else None
        if n_csv and nums and n_csv not in nums:
            out.append((ERR, f"I file nativi sono del ciclo {', '.join(sorted(nums))}, "
                             f"ma il CSV e' del ciclo {n_csv}."))
        t0 = native_meta.get("tsstart"); t1 = native_meta.get("tsend")
        if rows and t0 and t1:
            times = [r["_ts"] for r in rows if r["_ts"]]
            if times and (max(times) < t0 or min(times) > t1):
                out.append((ERR, "Gli orari dei file nativi non corrispondono a quelli del CSV."))

    return out


def out_of_scale(data, groups, pr):
    """Parametri con valori fuori dalla scala fissa del grafico (non visibili
    nel PDF). groups: [(chiave_ylim_profilo, [param])]."""
    out = []
    # nei report Persico l'asse parte dal primo tick (es. 44 s): i campioni
    # prima non si vedono comunque e non vanno segnalati
    x_min = 0.0
    if pr.get("persico"):
        x_min = float((pr.get("x_ticks_tv") or [44])[0])
    for ykey, params in groups:
        lim = pr.get(ykey)
        if not lim:
            continue
        lo, hi = lim
        for p in params:
            ys = [v[1] for v in data.get(p, []) if isinstance(v[1], (int, float)) and v[0] >= x_min]
            if not ys or all(abs(y) < 1e-6 for y in ys):
                continue
            n = sum(1 for y in ys if y < lo or y > hi)
            if n:
                pct = 100.0 * n / len(ys)
                out.append((WARN, f"{p}: {pct:.0f}% dei valori fuori dalla scala del grafico "
                                  f"({lo:g}..{hi:g}), quella parte non si vede nel PDF."))
    return out
