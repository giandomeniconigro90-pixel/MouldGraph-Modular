# -*- coding: utf-8 -*-
"""Report PDF Cannon, impaginato come quello generato dalla pressa.

Le misure (in punti tipografici, pagina A4 595 x 842) sono prese dai PDF
originali Cannon: posizione dei grafici, colori, spessori, scale fisse,
bande azzurre e legende a quadratini. I dati sono quelli del CSV.
"""
import os
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle
from matplotlib.lines import Line2D

PW, PH = 595.276, 841.89            # pagina A4 in punti
AX_L, AX_R = 51.0, 566.9            # bordo sinistro/destro dei grafici
AX_H = 309.5                        # altezza di un grafico
TOPS = (45.4, 423.0)                # bordo alto dei due grafici della pagina
BAND = (0.8, 1.0, 1.0)              # azzurro delle bande
GRID = (0.8, 0.8, 0.8)
PAL = [(0.957, 0.263, 0.133), (0.247, 0.318, 0.71), (0.161, 0.714, 0.965),
       (0.4, 0.733, 0.416), (0.49, 0.035, 0.063), (0.376, 0.49, 0.545),
       (0.612, 0.153, 0.69), (1.0, 0.596, 0.0), (0.475, 0.333, 0.282)]
def _pick_font():
    """Primo carattere disponibile simile all'Helvetica dell'originale."""
    from matplotlib import font_manager as fm
    have = {f.name for f in fm.fontManager.ttflist}
    for n in ("Helvetica", "Arial", "Liberation Sans", "Nimbus Sans", "DejaVu Sans"):
        if n in have:
            return n
    return "sans-serif"


FONT = _pick_font()
LW = 0.4 * 1.0                      # spessore linee dati (pt)
VAC_BAND_END = 1074.0               # fine banda vuoto [s], uguale in tutti gli originali


def _fx(x):  # punti -> frazione di figura
    return x / PW


def _fy(y):  # y dall'alto in punti -> frazione di figura
    return 1.0 - y / PH


def _text(fig, x, y, s, size, bold=False, ha="left", va="baseline", color="black"):
    """y = linea di base del testo, in punti dall'alto (come nel PDF originale)."""
    fig.text(_fx(x), _fy(y), s, fontsize=size, ha=ha, va=va, color=color,
             fontweight="bold" if bold else "normal", family=FONT)


def _series(data, key):
    """Punti (t, valore, setpoint) senza doppioni sullo stesso istante
    (nei CSV Cannon ogni riga e' ripetuta per ogni partita)."""
    seen = {}
    for p in data.get(key, []):
        if isinstance(p[1], (int, float)) and p[0] not in seen:
            seen[p[0]] = p
    pts = sorted(seen.values())
    return ([p[0] for p in pts], [p[1] for p in pts],
            [p[3] if len(p) > 3 else None for p in pts])


def _new_page(n):
    fig = plt.figure(figsize=(PW / 72.0, PH / 72.0), facecolor="white")
    _text(fig, 538.58, 813.54, str(n), 11)
    return fig


def _chart(fig, top, title, ylim, yticks, T, band=None):
    """Assi con griglia, tacche e scritte come nell'originale Cannon."""
    ax = fig.add_axes([_fx(AX_L), _fy(top + AX_H), _fx(AX_R - AX_L), AX_H / PH])
    ax.set_xlim(0, T); ax.set_ylim(*ylim)
    ax.set_facecolor("white")
    for sp in ax.spines.values():
        sp.set_visible(False)
    ax.set_xticks([]); ax.set_yticks([])
    if band:
        (x0, x1), (y0, y1) = band
        ax.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, facecolor=BAND,
                               edgecolor="none", zorder=0))
    bottom = top + AX_H
    xs = [T * k / 10.0 for k in range(11)]
    # griglia verticale + tacche sotto l'asse
    for k, xv in enumerate(xs):
        px = AX_L + (AX_R - AX_L) * k / 10.0
        fig.add_artist(Line2D([_fx(px)] * 2, [_fy(top), _fy(bottom)], color=GRID, lw=0.5))
        fig.add_artist(Line2D([_fx(px)] * 2, [_fy(bottom), _fy(bottom + 2.8)], color="black", lw=0.5))
        # "0" parte dall'asse, le altre etichette sono centrate sulla tacca (come l'originale)
        _text(fig, px, bottom + 14.17, str(int(xv)), 10, ha="left" if k == 0 else "center")
    # griglia orizzontale + tacche a sinistra
    for yv in yticks:
        py = bottom - AX_H * (yv - ylim[0]) / (ylim[1] - ylim[0])
        fig.add_artist(Line2D([_fx(AX_L), _fx(AX_R)], [_fy(py)] * 2, color=GRID, lw=0.5))
        fig.add_artist(Line2D([_fx(AX_L - 2.8), _fx(AX_L)], [_fy(py)] * 2, color="black", lw=0.5))
        # l'etichetta in fondo e' alzata per non finire sull'asse, come nell'originale
        base = bottom - 2.03 if abs(py - bottom) < 0.5 else py + 3.63
        _text(fig, AX_L - 4.2, base, f"{yv:.1f}", 10, ha="right")
    # asse sinistro grigio (scende un po' sotto) e asse x nero (parte prima)
    fig.add_artist(Line2D([_fx(AX_L)] * 2, [_fy(top), _fy(bottom + 5.7)], color=GRID, lw=0.5))
    fig.add_artist(Line2D([_fx(AX_L - 5.6), _fx(AX_R)], [_fy(bottom)] * 2, color="black", lw=0.5))
    _text(fig, 29.79, bottom + 12.85, "sec", 10)
    _text(fig, PW / 2.0, top - 5.51, title, 12, bold=True, ha="center")
    return ax


def _legend(fig, top, items, per_row=None):
    """Quadratini colorati sotto il grafico, distribuiti su tutta la larghezza."""
    per_row = per_row or len(items)
    pitch = (AX_R - 28.3) / per_row
    for i, (lbl, col) in enumerate(items):
        r, c = divmod(i, per_row)
        x = 28.3 + c * pitch
        y = top + AX_H + 22.7 + r * 17.01
        fig.add_artist(Rectangle((_fx(x), _fy(y + 11.3)), _fx(11.3), 11.3 / PH,
                                 facecolor=col, edgecolor="none", transform=fig.transFigure))
        _text(fig, x + 17.05, y + 9.59, lbl, 11)


def _plot(ax, xs, ys, col):
    if xs:
        ax.plot(xs, ys, color=col, lw=LW, solid_joinstyle="miter", zorder=3)


def _cover(fig, meta, pr, logo_path):
    try:
        import matplotlib.image as mpi
        if logo_path and os.path.exists(logo_path):
            axl = fig.add_axes([_fx(28.3), _fy(73.7), _fx(77.1 - 28.3), (73.7 - 22.7) / PH])
            axl.imshow(mpi.imread(logo_path), aspect="auto"); axl.axis("off")
    except Exception:
        pass
    for i, (s, b) in enumerate([("Automobili Lamborghini", True), ("Via Modena, 12", False),
                                ("140019 - Sant'Agata Bolognese (BO)", False),
                                ("Tel.: +39 051 959.7611", False)]):
        _text(fig, 226.77, 34.45 + 11.775 * i, s, 8.5, bold=b)
    _text(fig, 28.35, 121.24, "CAMPIONAMENTO PARAMETRI OPERATIVI", 12, bold=True)
    part = " ".join(meta.get("partite_ord") or []) or meta.get("partite", "")
    mat = " ".join(meta.get("materiali_ord") or []) or meta.get("materiale", "")
    data = ""
    if meta.get("tsstart"):
        try: data = meta["tsstart"].strftime("%d/%m/%Y %H:%M:%S")
        except Exception: pass
    rows = [("ID Ciclo", str(meta.get("idciclo", ""))), ("Codice Partita", part),
            ("Nome Ricetta", pr.get("ricetta", "")), ("Nome Operatore", meta.get("operatore", "")),
            ("Codice Materiale", mat), ("Data", data)]
    if meta.get("note"):
        rows.append(("Note", meta["note"]))
    for i, (lbl, val) in enumerate(rows):
        y = 167.82 + 17.01 * i
        _text(fig, 28.35, y, lbl, 11)
        _text(fig, 141.73, y, val, 11)
        ly = 172.37 + 17.01 * i
        fig.add_artist(Line2D([_fx(28.3), _fx(425.2)], [_fy(ly)] * 2, color=(0.25, 0.25, 0.25), lw=0.5))


def cannon_pages(pdf, data, meta, pr, logo_path=None):
    """Scrive le 4 pagine del report Cannon nel PdfPages 'pdf'."""
    T = max((p[0] for pts in data.values() for p in pts), default=0) or pr.get("x_max", 1500)
    T = float(T)
    # Negli originali con piu' partite nello stesso file l'asse finisce 1 s prima
    # (verificato su tutti i report Cannon disponibili).
    if len(meta.get("partite_ord") or []) > 1 and T > 1:
        T -= 1.0
    save = dict(dpi=150)

    # 1. copertina
    fig = _new_page(1); _cover(fig, meta, pr, logo_path); pdf.savefig(fig, **save); plt.close(fig)

    # 2. temperature: banda 120-140, SET = setpoint delle sonde
    fig = _new_page(2)
    for top, pre, title in ((TOPS[0], "TS", "TEMPERATURA SUPERIORE (°C)"),
                            (TOPS[1], "TI", "TEMPERATURA INFERIORE (°C)")):
        ax = _chart(fig, top, title, pr["temp_y"], pr["temp_yticks"], T,
                    band=((0, T), (pr["temp_y"][0], pr.get("temp_band_top", 140.0))))
        sp = None
        for i in range(8):
            xs, ys, sps = _series(data, f"{pre}{i+1}")
            _plot(ax, xs, ys, PAL[i])
            if sp is None and xs and any(v is not None for v in sps):
                sp = [(x, v) for x, v in zip(xs, sps) if v is not None]
        if sp:
            _plot(ax, [a for a, _ in sp], [b for _, b in sp], PAL[8])
        else:
            key = "temp_set_sup" if pre == "TS" else "temp_set_inf"
            if pr.get(key) is not None:
                _plot(ax, [0, T], [pr[key]] * 2, PAL[8])
        _legend(fig, top, [(f"{pre}{i+1}", PAL[i]) for i in range(8)] + [("SET", PAL[8])])
    pdf.savefig(fig, **save); plt.close(fig)

    # 3. posizione + forza (Set, LMax/LMin = Set +/- tolleranza)
    fig = _new_page(3)
    ax = _chart(fig, TOPS[0], "POSIZIONE (mm)", pr["posiz_y"], pr["posiz_yticks"], T)
    for i in range(4):
        xs, ys, _ = _series(data, f"Z{i+1}")
        _plot(ax, xs, ys, PAL[i])
    _legend(fig, TOPS[0], [(f"Z{i+1}", PAL[i]) for i in range(4)])
    ax = _chart(fig, TOPS[1], "FORZA (KN)", pr["forza_y"], pr["forza_yticks"], T)
    sp = None
    for i in range(4):
        xs, ys, sps = _series(data, f"F{i+1}")
        _plot(ax, xs, ys, PAL[i])
        if sp is None and xs and any(v is not None for v in sps):
            sp = [(x, v) for x, v in zip(xs, sps) if v is not None]
    d = pr.get("forza_delta", 1000)
    if sp:
        sx = [a for a, _ in sp]; sv = [b for _, b in sp]
        _plot(ax, sx, sv, PAL[4])
        _plot(ax, sx, [v + d for v in sv], PAL[5])
        _plot(ax, sx, [v - d for v in sv], PAL[6])
    _legend(fig, TOPS[1], [(f"Forza{i+1}", PAL[i]) for i in range(4)] +
            [("Set", PAL[4]), ("LMax", PAL[5]), ("LMin", PAL[6])])
    pdf.savefig(fig, **save); plt.close(fig)

    # 4. vuoto: banda da -1 a -0,2 bar fino a 1074 s sul lato usato dallo stampo
    fig = _new_page(4)
    vb = ((0, min(VAC_BAND_END, T)), (pr["vuoto_y"][0], -0.2))
    band_inf = pr.get("vuoto_band") == "inf"
    for top, pre, n, title, lbl, band in (
            (TOPS[0], "VS", 2, "VUOTO SUPERIORE (bar)", "Sup", None if band_inf else vb),
            (TOPS[1], "VI", 4, "VUOTO INFERIORE (bar)", "Inf", vb if band_inf else None)):
        ax = _chart(fig, top, title, pr["vuoto_y"], pr["vuoto_yticks"], T, band=band)
        sets = []
        for i in range(n):
            xs, ys, sps = _series(data, f"{pre}{i+1}")
            _plot(ax, xs, ys, PAL[i])
            sets.append([(x, v) for x, v in zip(xs, sps) if v is not None])
        for j, sp in enumerate(sets):
            if sp:
                _plot(ax, [a for a, _ in sp], [b for _, b in sp], PAL[n + j])
        items = [(f"V{i+1} {lbl}", PAL[i]) for i in range(n)] + \
                [(f"Set {j+1}", PAL[n + j]) for j in range(n)]
        _legend(fig, top, items, per_row=4)
    pdf.savefig(fig, **save); plt.close(fig)
