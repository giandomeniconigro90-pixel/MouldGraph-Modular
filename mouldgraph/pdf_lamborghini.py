# -*- coding: utf-8 -*-
"""Report PDF Lamborghini / Persico v8 e pacchetti nativi."""
import matplotlib
matplotlib.use("Agg")
import csv
import os
import math
from datetime import datetime
from collections import defaultdict
import matplotlib.pyplot as plt
from matplotlib.backends.backend_pdf import PdfPages
import numpy as np
from .pdf_plant import _PC, _PROFILES
from .cycle_check import extend_ticks, data_xmax, setpoint_of, is_unreadable

# Cartella dell'app (quella del launcher), dove il monolite cercava il logo.
_APP_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


# -- PDF GENERATION HELPERS ----------------------------------

def _pdf_parse_csv(filepath):
    raw = None
    for enc in ["utf-8-sig", "utf-8", "latin-1", "cp1252", "iso-8859-1"]:
        try:
            with open(filepath, encoding=enc) as f:
                raw = f.read()
            break
        except (UnicodeDecodeError, LookupError):
            continue
    if raw is None:
        raise ValueError("Impossibile leggere il file con gli encoding supportati.")
    lines = [l for l in raw.splitlines() if l.strip()]
    start = 1 if lines and lines[0].upper().startswith("REPORT GENERATED") else 0
    hdr = lines[start]
    data_sep = ";" if (start+1 < len(lines) and ";" in lines[start+1]) else ","
    if data_sep == ";":
        headers = [h.strip() for h in hdr.split(",")]
        rows = []
        for l in lines[start+1:]:
            parts = l.split(";")
            rows.append({h: parts[i].strip().replace(",", ".") if i < len(parts) else ""
                         for i, h in enumerate(headers)})
    else:
        import io as _io
        rows = list(csv.DictReader(_io.StringIO("\n".join(lines[start:]))))
    TSFMTS = ["%Y-%m-%dT%H:%M:%S", "%d/%m/%Y %H:%M:%S", "%Y-%m-%d %H:%M:%S",
              "%d_%m_%Y_%H_%M_%S", "%d/%m/%Y_%H_%M_%S", "%Y-%m-%dT%H:%M:%S.%f"]
    def pt(s):
        s = s.strip().rstrip("Z")
        for fmt in TSFMTS:
            try: return datetime.strptime(s, fmt)
            except Exception: pass
        return None
    data = defaultdict(list); tslist = []
    # Tempo zero = primo istante registrato (anche se non e' la prima riga:
    # nei CSV Cannon le temperature partono un secondo prima delle altre).
    _all = [pt(r.get("Timestamp", "")) for r in rows]
    _all = [t for t in _all if t is not None]
    t0 = min(_all) if _all else None
    for r in rows:
        ts = pt(r.get("Timestamp", ""))
        if ts is None: continue
        tslist.append(ts); sec = (ts - t0).total_seconds()
        try: val = float(r.get("Valore", "").replace(",", "."))
        except Exception: continue
        try: ss = r.get("Setpoint", "").strip().replace(",", "."); sp = float(ss) if ss else None
        except Exception: sp = None
        try: step = int(r.get("Step", 0))
        except Exception: step = 0
        data[r.get("Parametro", "").strip()].append((sec, val, step, sp))
    tss = tslist[0] if tslist else None; tse = tslist[-1] if tslist else None
    dur = int((tse - tss).total_seconds()) if tss and tse else 0
    _po = []
    for r in rows:
        k = (r.get("Partita", ""), r.get("Materiale", ""))
        if k[0] and k not in _po: _po.append(k)
    meta = {"partite_ord": [a for a, _ in _po], "materiali_ord": [b for _, b in _po],
            "idciclo": rows[0].get("IdCiclo", "") if rows else "",
            "partite": ", ".join(sorted(set(r.get("Partita", "") for r in rows))),
            "operatore": rows[0].get("Operatore", "") if rows else "",
            "materiale": ", ".join(sorted(set(r.get("Materiale", "") for r in rows))),
            "tsraw": rows[0].get("Timestamp", "") if rows else "",
            "tsstart": tss, "tsend": tse, "dursec": dur}
    return data, meta


_LK = dict(fontsize=7.0, framealpha=0.9, edgecolor="#ccc", handlelength=1.8,
           handleheight=0.9, borderpad=0.6, labelspacing=0.3)


def _pdf_fmt_date(ts):
    try: return datetime.strptime(ts.rstrip("Z"), "%Y-%m-%dT%H:%M:%S").strftime("%d/%m/%Y %H:%M:%S")
    except Exception: return ts


def _pdf_fmt_ts(ts):
    if ts is None: return ""
    try: return ts.strftime("%d/%m/%Y %H:%M:%S")
    except Exception: return ""


def _pdf_setup_ax(ax, title, ylabel, ylim, yticks, xticks, xmax, draw_bg=True, bg_xmax=None, bg_ymax=None):
    if draw_bg:
        yr = ylim[1] - ylim[0]
        y_top = bg_ymax if bg_ymax is not None else ylim[0] + yr * 206.36/309.54
        if bg_xmax is not None:
            ax.fill_between([0, bg_xmax], ylim[0], y_top, color=_PC["bg"], zorder=0, linewidth=0)
        else:
            ax.axhspan(ylim[0], y_top, color=_PC["bg"], zorder=0)
    ax.set_facecolor("white"); ax.set_xlim(0, xmax); ax.set_ylim(ylim[0], ylim[1])
    ax.set_yticks(yticks)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v,f: f"{v:.1f}" if v!=int(v) else f"{int(v)}"))
    ax.set_xticks(xticks); ax.tick_params(axis="both", labelsize=7, length=3, color="#404040")
    ax.set_xlabel("sec", fontsize=7, labelpad=1); ax.set_ylabel(ylabel, fontsize=7, labelpad=2)
    ax.set_title(title, fontsize=9, fontweight="bold", pad=4, color="#111")
    ax.grid(True, linestyle="-", linewidth=0.3, color=_PC["grid"], alpha=1.0, zorder=1)
    for sp in ax.spines.values(): sp.set_edgecolor("#888"); sp.set_linewidth(0.5)


def _pdf_temp(ax, data, params, setval, title, pr):
    _pdf_setup_ax(ax, title, "", pr["temp_y"], pr["temp_yticks"], pr["x_ticks"], pr["x_max"])

    # 1. Plot Set per primo
    ax.axhline(setval, color=_PC["set_temp"], lw=0.8, zorder=4, label="SET")

    # 2. Plot Sonde
    for i, p in enumerate(params):
        if p in data:
            pts = sorted(data[p]); ys = [d[1] for d in pts]
            if not all(abs(v) < 0.01 for v in ys):
                ax.plot(*([d[0] for d in pts], ys), color=_PC[i+1], lw=0.7, zorder=3, label=p)
                continue
        # Dummy plot
        ax.plot([], [], color=_PC[i+1], lw=0.7, label=p)

    h, l = ax.get_legend_handles_labels()
    ax.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=1+len(params), **_LK)


def _pdf_posiz(ax, data, params, pr):
    _pdf_setup_ax(ax, "POSIZIONE [mm]", "mm", pr["posiz_y"], pr["posiz_yticks"], pr["x_ticks"], pr["x_max"], draw_bg=False)

    # Nessun set qui, solo Sonde / Posizioni
    for i, p in enumerate(params):
        if p in data:
            pts = sorted(data[p])
            if pts:
                ax.plot(*([d[0] for d in pts], [d[1] for d in pts]), color=_PC[i+1], lw=0.7, zorder=3, label=p)
                continue
        ax.plot([], [], color=_PC[i+1], lw=0.7, label=p)

    ax.axhline(0, color="#999", lw=0.4, linestyle="--", zorder=2)
    h, l = ax.get_legend_handles_labels()
    ax.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=len(params), **_LK)


def _pdf_forza(ax, data, params, pr):
    _pdf_setup_ax(ax, "FORZA [kN]", "kN", pr["forza_y"], pr["forza_yticks"], pr["x_ticks"], pr["x_max"], draw_bg=False)

    # Determiniamo se abbiamo dei SET da plottare e li mettiamo prima
    ref = next((p for p in params if p in data), None)
    has_set = False
    if ref:
        pts = sorted(data[ref])
        xs = np.array([d[0] for d in pts if d[3] is not None])
        sps = np.array([d[3] for d in pts if d[3] is not None])
        if len(xs):
            has_set = True
            ax.plot(xs, sps, color=_PC["set_forza"], lw=0.8, zorder=5, label="Set")
            ax.plot(xs, sps + pr["forza_delta"], color=_PC["lmax"], lw=1.0, zorder=5, label="LMax")
            ax.plot(xs, sps - pr["forza_delta"], color=_PC["lmin"], lw=1.0, zorder=5, label="LMin")

    if not has_set:
        # Dummy per garantire che Set appaiano in legenda
        ax.plot([], [], color=_PC["set_forza"], lw=0.8, label="Set")
        ax.plot([], [], color=_PC["lmax"], lw=1.0, label="LMax")
        ax.plot([], [], color=_PC["lmin"], lw=1.0, label="LMin")

    for i, p in enumerate(params):
        lbl = f"Forza{i+1}"
        if p in data:
            pts = sorted(data[p])
            if pts:
                ax.plot(*([d[0] for d in pts], [d[1] for d in pts]), color=_PC[i+1], lw=0.7, zorder=3, label=lbl)
                continue
        ax.plot([], [], color=_PC[i+1], lw=0.7, label=lbl)

    h, l = ax.get_legend_handles_labels()
    ax.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=3+len(params), **_LK)


def _pdf_forza_ff(ax, data, pr):
    _pdf_setup_ax(ax, "FORZA [kN]", "kN", pr["forza_y"], pr["forza_yticks"], pr["x_ticks"], pr["x_max"], draw_bg=False)
    spc = pr.get("forza_spc", 6500.0); d = pr["forza_delta"]
    ax.axhline(spc, color=_PC["set_forza"], lw=0.8, zorder=5, label="SPC")
    ax.axhline(spc+d, color=_PC["lmax"], lw=1.0, zorder=5, label="LMax")
    ax.axhline(spc-d, color=_PC["lmin"], lw=1.0, zorder=5, label="LMin")
    if "F1" in data:
        pts = sorted(data["F1"])
        ax.plot([p[0] for p in pts], [p[1] for p in pts], color=_PC[1], lw=0.7, zorder=3, label="FC")
    h, l = ax.get_legend_handles_labels(); ax.legend(h, l, loc=pr.get("forza_legend_loc","lower right"), ncol=4, **_LK)


def _pdf_vuoto(ax, data, params, setvals, title, labels, pr, ylabel="bar", bg_xmax=None, bg_ymax=None, draw_bg=True):
    if bg_xmax is None and bg_ymax is None:
        bg_xmax = pr.get("vuoto_bg_xmax", None)
        bg_ymax = pr.get("vuoto_bg_ymax", None)
    _pdf_setup_ax(ax, title, ylabel, pr["vuoto_y"], pr["vuoto_yticks"], pr["x_ticks"], pr["x_max"], bg_xmax=bg_xmax, bg_ymax=bg_ymax, draw_bg=draw_bg)
    sc = ["black","#555","#888","#aaa"]

    # 1. Disegna linee (reali se ci sono dati, altrimenti fuori dal grafico per la legenda)
    for j, sv in enumerate(setvals):
        ax.axhline(sv, color=sc[j%4], lw=0.7, linestyle="--", zorder=4, label=f"Set {j+1}")

    for i, p in enumerate(params):
        lbl = labels[i] if i < len(labels) else p
        if p in data:
            pts = sorted(data[p]); ys = [d[1] for d in pts]
            if not all(abs(v) < 0.001 for v in ys):
                ax.plot(*([d[0] for d in pts], ys), color=_PC[i+1], lw=0.7, zorder=3, label=lbl)
                continue
        # Dummy plot per la legenda se mancano i dati
        ax.plot([], [], color=_PC[i+1], lw=0.7, label=lbl)

    h, l = ax.get_legend_handles_labels()
    ax.legend(h, l, loc="upper center", bbox_to_anchor=(0.5, -0.08), ncol=len(setvals)+len(params), **_LK)


def _logo_ax(fig, logo_path):
    ax = fig.add_axes([0.03, 0.912, 0.042, 0.045])
    try:
        import matplotlib.image as mpi
        lp = logo_path or os.path.join(_APP_DIR, "lamborghini_logo.png")
        if lp and os.path.exists(lp):
            ax.imshow(mpi.imread(lp), aspect="auto"); ax.axis("off"); return
    except Exception: pass
    ax.set_facecolor("#e0e0e0")
    ax.text(0.5,0.5,"LOGO",ha="center",va="center",fontsize=6,color="#888",transform=ax.transAxes)
    ax.axis("off")


def _pdf_hdr_p1(fig, meta, pr, n, logo_path=None):
    fig.add_artist(plt.Line2D([0.03,0.97],[0.997,0.997],transform=fig.transFigure,color="#555",lw=0.8))
    _logo_ax(fig, logo_path)
    fig.text(0.08,0.966,"Automobili Lamborghini",fontsize=9,fontweight="bold",va="top",color="#111")
    fig.text(0.08,0.952,"Via Modena, 12",fontsize=7.5,va="top",color="#333")
    fig.text(0.08,0.939,"140019 - Sant'Agata Bolognese (BO)",fontsize=7.5,va="top",color="#333")
    fig.text(0.08,0.926,"Tel.: +39 051 959.7611",fontsize=7.5,va="top",color="#333")
    fig.text(0.50,0.985,"CAMPIONAMENTO PARAMETRI OPERATIVI",fontsize=11,fontweight="bold",ha="center",va="top",color="#111")
    fig.add_artist(plt.Line2D([0.03,0.97],[0.913,0.913],transform=fig.transFigure,color="#aaa",lw=0.5))
    fields=[("ID Ciclo",meta["idciclo"]),("Codice Partita",meta["partite"]),
            ("Nome Ricetta",pr["ricetta"]),("Nome Operatore",meta.get("operatore","")),
            ("Codice Materiale",meta["materiale"]),("Data",_pdf_fmt_date(meta["tsraw"]))]
    if meta.get("note"): fields.append(("Note", meta["note"]))
    y0=0.908; rh=0.022
    for i,(lbl,val) in enumerate(fields):
        y=y0-i*rh
        fig.text(0.03,y,lbl,fontsize=7.5,fontweight="bold",va="top",color="#111")
        fig.text(0.22,y,val,fontsize=7.5,va="top",color="#222")
        fig.add_artist(plt.Line2D([0.03,0.97],[y-0.016,y-0.016],transform=fig.transFigure,color="#ccc",lw=0.5))
    fig.text(0.97,0.01,str(n),fontsize=8,ha="right",va="bottom",color="#666")


def _pdf_hdr_g(fig, n):
    fig.add_artist(plt.Line2D([0.03,0.97],[0.997,0.997],transform=fig.transFigure,color="#555",lw=0.8))
    fig.add_artist(plt.Line2D([0.03,0.97],[0.965,0.965],transform=fig.transFigure,color="#555",lw=0.8))
    fig.text(0.50,0.985,"CAMPIONAMENTO PARAMETRI OPERATIVI",fontsize=11,fontweight="bold",ha="center",va="top",color="#111")
    fig.text(0.97,0.01,str(n),fontsize=8,ha="right",va="bottom",color="#666")


def _pdf_hdr_p1ff(fig, meta, pr, n, logo_path=None):
    fig.add_artist(plt.Line2D([0.03,0.97],[0.997,0.997],transform=fig.transFigure,color="#555",lw=0.8))
    fig.add_artist(plt.Line2D([0.03,0.97],[0.730,0.730],transform=fig.transFigure,color="#555",lw=0.8))
    _logo_ax(fig, logo_path)
    fig.text(0.08,0.966,"Automobili Lamborghini",fontsize=9,fontweight="bold",va="top",color="#111")
    fig.text(0.08,0.952,"Via Modena, 12",fontsize=7.5,va="top",color="#333")
    fig.text(0.08,0.939,"140019 - Sant'Agata Bolognese (BO)",fontsize=7.5,va="top",color="#333")
    fig.text(0.97,0.966,"Report generato",fontsize=8,ha="right",va="top",color="#555")
    fig.text(0.97,0.952,datetime.now().strftime("%d/%m/%Y %H:%M"),fontsize=8,ha="right",va="top",color="#333")
    fig.text(0.50,0.910,"COMPRESSION MOULDING SYSTEM - CFK TECNOLOGY",fontsize=12,fontweight="bold",ha="center",va="top",color="#111")
    y=0.860; step=0.036
    def row(lbl,val):
        nonlocal y
        fig.text(0.08,y,lbl,fontsize=7.5,fontweight="bold",va="top",color="#111")
        fig.text(0.35,y,val,fontsize=7.5,va="top",color="#222")
        fig.add_artist(plt.Line2D([0.08,0.65],[y-0.016,y-0.016],transform=fig.transFigure,color="#ccc",lw=0.5))
        y-=step
    row("ID CICLO",str(meta.get("idciclo",""))); row("SERIAL NUMBER",meta.get("partite",""))
    row("RICETTA",str(pr.get("ricetta",""))); row("NOME OPERATORE",meta.get("operatore",""))
    row("CODICE MATERIALE",meta.get("materiale","")); row("DATA",meta.get("tsraw","").replace("T"," "))
    row("Inizio ciclo",_pdf_fmt_ts(meta.get("tsstart"))); row("Fine ciclo",_pdf_fmt_ts(meta.get("tsend")))
    row("Teorico Sec",str(pr.get("teorico_sec","-"))); row("Durata Sec",str(meta.get("dursec","-")))
    fig.text(0.50,0.72,"Copyright 2023 Automobili Lamborghini S.p.A., societa ad azionista unico parte del Gruppo Audi.",
             fontsize=6,ha="center",va="top",color="#888")
    fig.text(0.50,0.710,"Tutti i diritti riservati. P.IVA n. 00591801204",fontsize=6,ha="center",va="top",color="#888")
    fig.text(0.97,0.01,str(n),fontsize=8,ha="right",va="bottom",color="#666")


def _pdf_hdr_g_ff(fig, n, meta):
    fig.add_artist(plt.Line2D([0.03,0.97],[0.997,0.997],transform=fig.transFigure,color="#555",lw=0.8))
    fig.add_artist(plt.Line2D([0.03,0.97],[0.965,0.965],transform=fig.transFigure,color="#555",lw=0.8))
    fig.text(0.50,0.985,"COMPRESSION MOULDING SYSTEM - CFK TECNOLOGY",fontsize=10,fontweight="bold",ha="center",va="top",color="#111")
    fig.text(0.03,0.975,f"Report: {datetime.now().strftime('%d/%m/%Y %H:%M')}",fontsize=7,va="top",color="#555")
    fig.text(0.03,0.968,
             f"Inizio: {_pdf_fmt_ts(meta.get('tsstart'))}  Fine: {_pdf_fmt_ts(meta.get('tsend'))}  "
             f"Durata: {meta.get('dursec','-')} sec  Teorico: {meta.get('teorico_sec',meta.get('teorico','-'))} sec",
             fontsize=6.5,va="top",color="#444")
    fig.text(0.97,0.01,str(n),fontsize=8,ha="right",va="bottom",color="#666")


# -- PERSICO V8 PDF -------------------------------------------------------------

def _ricetta_label(meta, pr):
    """'1 - Central Cofango': numero ricetta da DATI_GENERALI + nome stampo.
    Senza file nativi il numero non e' disponibile: solo il nome."""
    nome = pr.get("_nome") or pr.get("ricetta", "")
    num = str(meta.get("ricetta_num", "")).strip()
    return f"{num} - {nome}" if num else nome


def _iso_ms(ts):
    """2026-11-30T14:44:22.125Z come nel report originale Persico."""
    if not ts: return ""
    try: return ts.strftime("%Y-%m-%dT%H:%M:%S.") + f"{ts.microsecond // 1000:03d}Z"
    except Exception: return ""


def _persico_v8_hdr(fig, meta, pr, logo_path=None):
    import numpy as _np
    from PIL import Image as _PIL
    try:
        lp = logo_path or os.path.join(_APP_DIR, "lamborghini_logo.png")
        if not os.path.exists(lp): lp = lp.replace(".png", ".jpg")
        if lp and os.path.exists(lp):
            ax_l = fig.add_axes([0.18, 0.87, 0.08, 0.06], frameon=False)
            ax_l.imshow(_np.array(_PIL.open(lp).convert("RGBA"))); ax_l.axis("off")
    except Exception: pass
    fig.text(0.50,0.915,"automobili",fontsize=15,ha="center",va="center",style="italic",family="serif")
    fig.text(0.50,0.890,"Lamborghini",fontsize=24,ha="center",va="center",style="italic",family="serif",fontweight="bold")
    fig.text(0.50,0.870,"COMPRESSION MOULDING SYSTEM - CFK TECNOLOGY",fontsize=8,fontweight="bold",ha="center",va="top")
    axp=fig.add_axes([0.72,0.875,0.09,0.05],frameon=False); axp.set_xlim(0,1); axp.set_ylim(0,1); axp.axis("off")
    axp.add_patch(plt.Polygon([[0.05,0.1],[0.95,0.1],[0.5,0.9]],fill=True,color="#888"))
    t0s=meta.get("tsstart"); tNs=meta.get("tsend")
    fig.text(0.18,0.84,"Report generato:",fontsize=7,fontweight="bold")
    fig.text(0.31,0.84,meta.get("report_generato") or meta.get("tsraw","")[:16],fontsize=7,fontweight="bold")
    fig.text(0.44,0.84,"Inizio ciclo",fontsize=7)
    fig.text(0.51,0.84,_iso_ms(t0s),fontsize=7,fontweight="bold")
    fig.text(0.44,0.825,"Fine ciclo",fontsize=7)
    fig.text(0.51,0.825,_iso_ms(tNs),fontsize=7,fontweight="bold")
    fig.text(0.72,0.84,"Teorico [Sec]",fontsize=7); fig.text(0.80,0.84,str(pr.get("teorico_sec","-")),fontsize=7)
    fig.text(0.72,0.825,"Durata [Sec]",fontsize=7); fig.text(0.80,0.825,str(meta.get("dursec","-")),fontsize=7)
    fig.text(0.50,0.04,
        "Copyright \u00a9 2023 Automobili Lamborghini S.p.A., societa' ad azionista unico parte del Gruppo Audi.\n"
        "Tutti i diritti riservati. P.IVA n. 00591801204",
        fontsize=7.5,ha="center",va="bottom",color="#111",linespacing=1.6,fontweight="bold")


def _persico_v8_setup_ax(ax, title, unit, ylim, yticks, xticks, bg_type="none", bg_range=None):
    BG="#e5f0db"
    ax.set_facecolor("white"); ax.set_xlim(xticks[0], xticks[-1]); ax.set_ylim(ylim[0],ylim[1])
    ax.autoscale(False)
    if bg_range:
        ax.axhspan(bg_range[0], bg_range[1], color=BG, zorder=0)
    else:
        if bg_type=="temp":  ax.axhspan(130,150,color=BG,zorder=0)
        elif bg_type=="forza": ax.axhspan(6250,6750,color=BG,zorder=0)
        elif bg_type=="vuoto": ax.axhspan(-1000,-200,color=BG,zorder=0)
    for sp in ax.spines.values(): sp.set_visible(True); sp.set_color("#666"); sp.set_linewidth(0.8)
    ax.set_yticks(yticks)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(
        lambda v,_: f"{v:.2f}".replace(".",",") if "mm" in title else f"{int(v)}"))
    ax.set_xticks(xticks); ax.tick_params(axis="both",labelsize=7,length=3,color="#666",pad=2,labelcolor="#222")
    plt.setp(ax.get_xticklabels(),rotation=90,fontsize=6)
    ax.grid(True,axis="y",color="#eaeaea",lw=0.6,linestyle="-",zorder=1); ax.grid(False,axis="x")
    ax.set_title(title,fontsize=9.5,pad=6,loc="center",color="#444")
    ax.text(-0.01,1.06,unit,transform=ax.transAxes,fontsize=7.5,ha="center",va="bottom",color="#444",clip_on=False)
    ax.text(0.995,0.04,"[Sec]",transform=ax.transAxes,fontsize=7.5,ha="right",va="bottom",color="#444")


def _persico_fit_x(ax, x_start=None):
    """Asse del tempo stretto sui dati, come nei report originali Persico:
    la linea parte dal bordo sinistro e finisce su quello destro, senza spazi
    vuoti. Le tacche mantengono il passo originale (es. 44 s) e partono dal
    primo punto visibile."""
    ticks = list(ax.get_xticks())
    x0, _x1 = ax.get_xlim()
    if x_start is not None:
        x0 = x_start - 0.5
    xs = []
    for ln in ax.get_lines():
        xd = ln.get_xdata()
        if len(xd) > 2:  # le linee orizzontali (setpoint) hanno 2 punti
            xs.extend(float(x) for x in xd if x == x and x >= x0)
    if not xs or len(ticks) < 2:
        return
    left, right = min(xs), max(xs)
    if right <= left:
        return
    step = ticks[1] - ticks[0]
    if ticks[0] < left - 0.5:
        n = int((right - left) // step) + 1
        ticks = [int(round(left + i * step)) for i in range(n)]
    else:
        ticks = [t for t in ticks if t <= right + 0.5]
    ax.set_xlim(left, right)
    ax.set_xticks(ticks)
    plt.setp(ax.get_xticklabels(), rotation=90, fontsize=6)


def _persico_xlabels(ax, labels):
    """Scrive sulle tacche le etichette del report Persico (vedi sopra)."""
    if not labels:
        return
    ticks = list(ax.get_xticks())
    ax.set_xticks(ticks)
    ax.set_xticklabels([labels.get(t, str(int(t + 0.5))) for t in ticks])
    plt.setp(ax.get_xticklabels(), rotation=90, fontsize=6)


def _persico_v8_cleg(ax, handles, labels, badge_ok=False):
    """Leggenda sotto il grafico in coordinate assolute di figura."""
    import matplotlib.patches as _mp
    if not handles: return
    if badge_ok:
        handles.insert(0, _mp.Patch(color="#e5f0db", label="RANGE OK"))
        labels.insert(0, "RANGE OK")
    box = ax.get_position()
    new_bottom = box.y0 + 0.075
    new_height  = box.height - 0.055
    ax.set_position([box.x0, new_bottom, box.width, new_height])
    leg_y_fig = new_bottom - 0.055
    ax.legend(handles, labels,
              loc="upper center",
              bbox_to_anchor=(box.x0 + box.width / 2, leg_y_fig),
              bbox_transform=ax.figure.transFigure,
              frameon=True, facecolor="white", edgecolor="#bbb",
              fontsize=8, handlelength=2.5, handletextpad=0.5,
              columnspacing=1.5, ncol=len(labels))


def _posiz_y_auto(data, x_min=None):
    """Scala Y della posizione calcolata come l'asse automatico di Excel
    usato nei report originali Persico: parte da 0, passo "tondo" (1-2-5)
    con al massimo 10 intervalli, massimo = primo multiplo del passo sopra
    il valore piu' alto + 5%. Es. dati fino a 0,60 -> 0..0,7 passo 0,1;
    fino a 0,45 -> 0..0,5 passo 0,05; fino a 0,145 -> 0..0,16 passo 0,02."""
    vals = [v for col in ["P1","P2","P3","P4"]
            for _sec,v,_st,_sp in data.get(col,[])
            if isinstance(v,(int,float)) and (x_min is None or _sec >= x_min)]
    if not vals:
        vals = [0.0, 0.5]
    mn, mx = min(vals), max(vals)
    if mx == mn:
        mx = mn + 0.01
    # Minimo: 0 come in Excel, a meno che i dati vadano sotto zero
    # o siano tutti in una fascia stretta lontana dallo zero.
    if mn >= 0 and (mx - mn) / mx > 1 / 6:
        lo = 0.0
    else:
        lo = mn - 0.05 * (mx - mn)
    hi = mx + 0.05 * (mx - lo) if mx > 0 else 0.0
    if mx <= 0:
        hi = 0.0
    rng = (hi - lo) or 0.01
    step = None
    exp = math.floor(math.log10(rng / 10)) if rng > 0 else -2
    for e in (exp, exp + 1, exp + 2):
        for m in (1, 2, 5):
            st = m * 10 ** e
            if rng / st <= 10 + 1e-9:
                step = st; break
        if step: break
    step = round(step, 10)
    y0 = math.floor(lo / step + 1e-9) * step
    y1 = math.ceil(hi / step - 1e-9) * step
    if y1 <= y0: y1 = y0 + step
    n = int(round((y1 - y0) / step))
    ticks = [round(y0 + i * step, 10) for i in range(n + 1)]
    dec = max(1, -int(math.floor(math.log10(step))))
    return (y0, y1), ticks, dec


def _excel_num(v, dec):
    """Numero come nel formato 'Generale' di Excel: virgola, niente zeri
    finali inutili ma almeno un decimale (0,0 - 0,1 - 0,15 - 1,0)."""
    s = f"{v:.{dec}f}".rstrip("0")
    if s.endswith("."): s += "0"
    if s in ("-0.0",): s = "0.0"
    return s.replace(".", ",")


def persico_x_start(group, pr, meta):
    """Secondo da cui parte il grafico nel PDF Persico (None per gli altri
    impianti). Usato anche dall'anteprima, cosi' mostra la stessa cosa del PDF
    (ad es. senza il picco di posizione a t=0 che il PDF non disegna)."""
    if not pr.get("persico"):
        return None
    nt = (meta or {}).get("_native_times") or []
    skip = pr.get("skip_seconds", 0)
    if len(nt) > 3:
        base = int(round(min(nt)))
    elif pr.get("native_t0"):
        return float(pr["native_t0"])
    elif group == "posiz":
        base = pr.get("x_ticks_pos", [11])[0]
    elif str(group).startswith("forza"):
        base = pr.get("x_ticks_forza", [44])[0]
    else:
        base = pr.get("x_ticks_tv", [44])[0]
    if group == "posiz" or str(group).startswith("forza"):
        base = max(base, skip)
    return base


def _native_grid(data, meta, pr):
    """Tempi dei campioni come nei file nativi Persico (uno ogni
    native_step secondi a partire da native_t0, es. 44,5 / 58,5 / 72,5 ...
    per il Front Firewall). Se i nativi non sono caricati, ricampiona i dati
    del CSV su questi tempi, cosi' il PDF viene come quello di Persico.
    Restituisce (data, tempi)."""
    nt = (meta or {}).get("_native_times") or []
    if len(nt) > 3:
        # nativi caricati: le serie che vengono dal CSV (es. T2..T4) si
        # portano sugli stessi tempi dei nativi
        grid = sorted(nt)
    else:
        t0, step = pr.get("native_t0"), pr.get("native_step")
        xmax = data_xmax(data)
        if not t0 or not step or xmax is None or xmax <= t0:
            return data, []
        grid = []
        t = float(t0)
        while t <= xmax + 1e-6:
            grid.append(round(t, 3)); t += step
    import bisect
    out = {}
    for k, pts in data.items():
        pts = sorted(p for p in pts if isinstance(p[1], (int, float)))
        if len(pts) < 2:
            out[k] = pts; continue
        xs = [p[0] for p in pts]
        res = []
        for g in grid:
            if g < xs[0] or g > xs[-1]:
                continue
            i = bisect.bisect_left(xs, g)
            if i < len(xs) and xs[i] == g:
                a = b = pts[i]
            else:
                a, b = pts[i - 1], pts[i]
            if b[0] == a[0]:
                v = a[1]
            else:
                v = a[1] + (b[1] - a[1]) * (g - a[0]) / (b[0] - a[0])
            near = a if abs(g - a[0]) <= abs(b[0] - g) else b
            res.append((g, v) + tuple(near[2:]))
        out[k] = res or pts
    return out, grid


def _persico_v8_pages(pdf, data, meta, pr, logo_path=None):
    import matplotlib.patches as _mp
    CT1,CT2,CT3,CT4 = "#e5672c","#828282","#407da5","#e7b73b"
    CSP = "#659346"
    TV   = pr.get("x_ticks_tv", list(range(44, 1452+1, 44)))
    POS  = pr.get("x_ticks_pos", list(range(11, 1463+1, 44)))
    FORZ = pr.get("x_ticks_forza", list(range(44, 1496+1, 44)))
    VAC_SUP = pr.get("x_ticks_vac_sup", TV)
    VAC_INF = pr.get("x_ticks_vac_inf", TV)
    # Asse del tempo adattato ai dati: niente dati tagliati fuori dal grafico.
    # Con i file nativi le tacche seguono i tempi reali dei campioni
    # (uno ogni tre), come nel report originale Persico.
    data, _nt = _native_grid(data, meta, pr)
    _xmax = data_xmax(data)
    _lbl_a = _lbl_b = None
    if len(_nt) > 3:
        # Come nel report Persico: un'etichetta ogni 3 campioni. Nei grafici
        # di posizione e vuoto superiore si parte dal 1o campione, in
        # temperature, forza e vuoto inferiore dal 3o (Excel li sfalsa).
        # Tacche su un campione ogni 3. In temperature, forza e vuoto
        # inferiore il report Persico (Excel) scrive "Time" sulla prima e
        # sulle altre il tempo del campione precedente: lo riproduciamo.
        # La posizione nel report Persico non mostra
        # l'ultimo campione (Excel prende una riga in meno).
        _idx = list(range(0, len(_nt), 3))
        _idx_a = list(range(0, len(_nt) - 1, 3))
        TV = FORZ = VAC_INF = VAC_SUP = [_nt[i] for i in _idx]
        POS = [_nt[i] for i in _idx_a]
        _lbl_a = {_nt[i]: str(int(_nt[i] + 0.5)) for i in _idx}
        _lbl_b = {_nt[i]: ("Time" if i == 0 else str(int(_nt[i - 1] + 0.5))) for i in _idx}
        _cut = _nt[-2]
        data = {k: ([q for q in v if q[0] <= _cut + 1e-6]
                    if k[:1] == "P" and k[1:].isdigit() else v)
                for k, v in data.items()}
    else:
        TV, POS, FORZ = extend_ticks(TV, _xmax), extend_ticks(POS, _xmax), extend_ticks(FORZ, _xmax)
        VAC_SUP, VAC_INF = extend_ticks(VAC_SUP, _xmax), extend_ticks(VAC_INF, _xmax)

    _cc_t_max = 0
    PS = dict(
        temp_y      = pr.get("temp_y",   (100,160)),
        temp_yticks = pr.get("temp_yticks",[100,110,120,130,140,150,160]),
        temp_range  = pr.get("temp_range", (130, 150)),
        # Setpoint letto dai file (colonna SP dei nativi), altrimenti dal profilo
        tss         = setpoint_of(data, ["TS1","TS2","TS3","TS4","TS5"], pr.get("temp_set_sup", 130.0)),
        tsi         = setpoint_of(data, ["TI1","TI2","TI3","TI4","TI5"], pr.get("temp_set_inf", 128.0)),
        forza_y     = pr.get("forza_y",  (6000,6800)),
        forza_yticks= pr.get("forza_yticks",[6000,6100,6200,6300,6400,6500,6600,6700,6800]),
        forza_range = pr.get("forza_range", (6250, 6750)),
        spc         = setpoint_of(data, ["FC"], pr.get("forza_spc", 6500.0)),
        vuoto_y     = pr.get("vuoto_y",  (-1000,0)),
        vuoto_yticks= pr.get("vuoto_yticks",[-1000,-900,-800,-700,-600,-500,-400,-300,-200,-100,0]),
        vuoto_range = pr.get("vuoto_range", (-1000, -200)))
    def gs(p):
        if p not in data: return [],[]
        pts=sorted(data[p]); return ([x[0] for x in pts],[x[1] for x in pts])
    _skip_s = pr.get("skip_seconds", 0)
    def gs_skip(p):
        if p not in data: return [],[]
        pts=[x for x in sorted(data[p]) if x[0] >= _skip_s]
        if not pts: return [],[]
        return ([x[0] for x in pts],[x[1] for x in pts])
    FW,FH = 8.27,11.69; L,W = 0.18,0.64

    # -- Pag.1: copertina + temperatura sup + inf ------------------------------
    fig = plt.figure(figsize=(FW,FH), facecolor="white")
    _persico_v8_hdr(fig, meta, pr, logo_path)
    rows_t=[("ID CICLO",str(meta.get("idciclo",""))),("SERIAL NUMBER",meta.get("partite","")),
            ("RICETTA",_ricetta_label(meta, pr)),("NOME OPERATORE",meta.get("operatore","NOME OPERATORE")),
            ("CODICE MATERIALE",meta.get("materiale","")),("DATA",meta.get("tsraw","").replace("T"," "))]
    if meta.get("note"): rows_t.append(("NOTE", meta["note"]))
    rh=0.015; ty=0.81
    for lbl,val in rows_t:
        fig.add_artist(_mp.Rectangle((0.18,ty-rh),0.64,rh,fill=False,edgecolor="#000",lw=0.7,
                                     transform=fig.transFigure,clip_on=False))
        fig.add_artist(plt.Line2D([0.33,0.33],[ty-rh,ty],transform=fig.transFigure,color="#000",lw=0.7))
        fig.text(0.185,ty-rh/2,lbl,fontsize=7.5,va="center",fontweight="bold")
        fig.text(0.335,ty-rh/2,str(val),fontsize=7.5,va="center",fontweight="bold"); ty-=rh
    ax_ts=fig.add_axes([L,0.42,W,0.23]); ax_ti=fig.add_axes([L,0.11,W,0.23])
    _persico_v8_setup_ax(ax_ts,"Temperatura semistampo superiore (°C) - Grafico",
                         "[°C]",PS["temp_y"],PS["temp_yticks"],TV,"temp", PS["temp_range"])
    ax_ts.plot([],[],color=CSP,label="SP",lw=1.2); ax_ts.axhline(PS["tss"],color=CSP,lw=0.8,zorder=3)
    for c,col in zip([CT1,CT3,CT2,CT4],["TS1","TS3","TS2","TS4"]):
        xs,ys=gs(col)
        if xs: ax_ts.plot(xs,ys,color=c,lw=1.2,label=col.replace("TS","T"),zorder=4)
    _persico_fit_x(ax_ts, _nt[0] if _nt else None)
    _persico_xlabels(ax_ts, _lbl_b)
    h,l=ax_ts.get_legend_handles_labels(); _persico_v8_cleg(ax_ts,h,l,True)
    
    _persico_v8_setup_ax(ax_ti,"Temperatura semistampo inferiore (°C) - Grafico",
                         "[°C]",PS["temp_y"],PS["temp_yticks"],TV,"temp", PS["temp_range"])
    ax_ti.plot([],[],color=CSP,label="SP",lw=1.2); ax_ti.axhline(PS["tsi"],color=CSP,lw=0.8,zorder=3)
    for c,col in zip([CT3,CT1,CT2,CT4],["TI3","TI1","TI2","TI4"]):
        xs,ys=gs(col)
        if xs: ax_ti.plot(xs,ys,color=c,lw=1.2,label=col.replace("TI","T"),zorder=4)
    _persico_fit_x(ax_ti, _nt[0] if _nt else None)
    _persico_xlabels(ax_ti, _lbl_b)
    h,l=ax_ti.get_legend_handles_labels(); _persico_v8_cleg(ax_ti,h,l,True)
    
    pdf.savefig(fig,bbox_inches="tight",dpi=150); plt.close(fig)

    # -- Pag.2: posizione (Y ADATTIVA) + forza ---------------------------------
    fig = plt.figure(figsize=(FW,FH), facecolor="white")
    _persico_v8_hdr(fig, meta, pr, logo_path)
    ax_p=fig.add_axes([L,0.48,W,0.28]); ax_f=fig.add_axes([L,0.11,W,0.28])
    # scala calcolata solo sulla parte visibile (dal primo tick in poi)
    _px0 = persico_x_start("posiz", pr, meta)
    _py,_pticks,_pdec = _posiz_y_auto(data, x_min=_px0 if _px0 is not None else max(POS[0], _skip_s))
    _persico_v8_setup_ax(ax_p,"Posizione piano (mm) - Grafico","[mm]",_py,_pticks,POS,"none")
    # Sovrascrive formatter con la precisione calcolata sul passo reale
    ax_p.yaxis.set_major_formatter(plt.FuncFormatter(
        lambda v,_,d=_pdec: _excel_num(v, d)))
    for c,col in zip([CT3,CT1,CT2,CT4],["P1","P2","P3","P4"]):
        xs,ys=gs_skip(col)
        if xs: ax_p.plot(xs,ys,color=c,lw=1.2,label=col,zorder=4)
    _persico_fit_x(ax_p, _nt[0] if _nt else None)
    _persico_xlabels(ax_p, _lbl_a)
    h,l=ax_p.get_legend_handles_labels(); _persico_v8_cleg(ax_p,h,l,False)
    _persico_v8_setup_ax(ax_f,"Forza (kN) - Grafico","[kn]",
                         PS["forza_y"],PS["forza_yticks"],FORZ,"forza", PS["forza_range"])
    ax_f.axhline(PS["spc"],color=CT1,lw=1.2,label="SPC",zorder=3)
    # Usa FC se disponibile (nativi caricati), altrimenti F1 come fallback (solo CSV)
    xs,ys=gs_skip("FC") if "FC" in data else gs_skip("F1")
    if xs: ax_f.plot(xs,ys,color=CSP,lw=1.2,label="FC",zorder=4)
    _persico_fit_x(ax_f, _nt[0] if _nt else None)
    _persico_xlabels(ax_f, _lbl_b)
    h,l=ax_f.get_legend_handles_labels(); _persico_v8_cleg(ax_f,h,l,True)
    
    pdf.savefig(fig,bbox_inches="tight",dpi=150); plt.close(fig)

    # -- Pag.3: vuoto superiore + inferiore ------------------------------------
    fig = plt.figure(figsize=(FW,FH), facecolor="white")
    _persico_v8_hdr(fig, meta, pr, logo_path)
    ax_vs=fig.add_axes([L,0.48,W,0.28]); ax_vi=fig.add_axes([L,0.11,W,0.28])
    _persico_v8_setup_ax(ax_vs,"Vuoto semistampo superiore (mbar) - Grafico","[mbar]",
                         PS["vuoto_y"],PS["vuoto_yticks"],VAC_SUP,"vuoto", PS["vuoto_range"])
    for c,col in zip([CT1,CT2],["VS1","VS2"]):
        xs,ys=gs(col)
        if xs: ax_vs.plot(xs,ys,color=c,lw=1.2,label=col.replace("VS","V"),zorder=4)
    _persico_fit_x(ax_vs, _nt[0] if _nt else None)
    _persico_xlabels(ax_vs, _lbl_a)
    h,l=ax_vs.get_legend_handles_labels(); _persico_v8_cleg(ax_vs,h,l,True)
    _persico_v8_setup_ax(ax_vi,"Vuoto semistampo inferiore (mbar) - Grafico","[mbar]",
                         PS["vuoto_y"],PS["vuoto_yticks"],VAC_INF,"vuoto", PS["vuoto_range"])
    for c,col in zip([CT3,CT1],["VI1","VI2"]):
        xs,ys=gs(col)
        if xs: ax_vi.plot(xs,ys,color=c,lw=1.2,label=col.replace("VI","V"),zorder=4)
    _persico_fit_x(ax_vi, _nt[0] if _nt else None)
    _persico_xlabels(ax_vi, _lbl_b)
    h,l=ax_vi.get_legend_handles_labels(); _persico_v8_cleg(ax_vi,h,l,True)
    
    pdf.savefig(fig,bbox_inches="tight",dpi=150); plt.close(fig)


def _parse_native_pack(native_paths, stampo_name=""):
    """Legge file nativi Persico 2500T. native_paths = dict {tipo: filepath}"""
    from datetime import datetime as _dt
    def _read_wide(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            lines = [l for l in f.readlines() if l.strip()]
        start = 1 if lines and lines[0].upper().startswith("REPORT") else 0
        hdr = [h.strip() for h in lines[start].split(";")]
        rows = []
        for l in lines[start+1:]:
            parts = l.strip().split(";")
            row = {hdr[i]: parts[i].strip().replace(",",".") for i in range(min(len(hdr),len(parts))) if hdr[i]}
            rows.append(row)
        return hdr, rows
    def _to_pts(rows, col, sp_col=None):
        pts = []
        for r in rows:
            try:
                t = float(r.get("Time",""))
                s = r.get(col,"").strip()
                if not s: continue
                val = float(s)
                sp = None
                if sp_col:
                    try: sp = float(r.get(sp_col,"").strip())
                    except Exception: pass
                pts.append((t, val, 0, sp))
            except Exception: continue
        return pts
    data = {}; meta_patch = {}
    # File rovinati (contenuto binario): non si usano, l'avviso lo da' check_cycle
    native_paths = {k: v for k, v in native_paths.items() if not is_unreadable(v)}
    if native_paths:
        meta_patch["_has_native"] = True
    if "DATI_GENERALI" in native_paths:
        with open(native_paths["DATI_GENERALI"], encoding="utf-8", errors="replace") as f:
            dg = [l.strip() for l in f.readlines()]
        keys = ["idciclo","partite","_stampo","operatore","materiale"]
        for i,k in enumerate(keys):
            if i < len(dg) and k != "_stampo": meta_patch[k] = dg[i]
        # Filtra partita in base al profilo
        if len(dg) >= 2:
            all_parts = [p.strip() for p in dg[1].split("/") if p.strip()]
            sn = stampo_name.upper()
            if "FRONT FIREWALL" in sn:
                filtered = [p for p in all_parts if "RF" in p.upper()]
            elif "CENTRAL COFANGO" in sn:
                filtered = [p for p in all_parts if "IC" in p.upper()]
            elif "SIDE COFANGO" in sn:
                # DX = SD, SX = SS - tienile entrambe
                filtered = [p for p in all_parts if "SD" in p.upper() or "SS" in p.upper()]
            else:
                filtered = all_parts
            if filtered:
                meta_patch["partite"] = "/".join(filtered)  # come nel report originale
        # Righe DATI_GENERALI: 7 = data fine ciclo (30_11_2026_15_09_49),
        # 8 = durata totale [s] (comprende le operazioni dell'operatore),
        # 9/10 = inizio/fine ciclo. Il report originale Persico usa questi valori.
        def _dg_iso(s):
            s = s.strip().rstrip("Z")
            for fmt in ("%Y-%m-%dT%H:%M:%S.%f", "%Y-%m-%dT%H:%M:%S"):
                try: return _dt.strptime(s, fmt)
                except Exception: pass
            return None
        # Riga 3: numero di ricetta impostato sulla pressa (1, 3, ...)
        if len(dg) >= 3 and dg[2].strip().isdigit():
            meta_patch["ricetta_num"] = dg[2].strip()
        if len(dg) >= 7 and dg[6]:
            meta_patch["tsraw"] = dg[6]
            try:
                meta_patch["report_generato"] = _dt.strptime(dg[6], "%d_%m_%Y_%H_%M_%S").strftime("%d/%m/%Y %H:%M")
            except Exception: pass
        if len(dg) >= 8:
            try: meta_patch["dursec"] = int(round(float(dg[7].replace(",", "."))))
            except Exception: pass
        if len(dg) >= 10:
            t0 = _dg_iso(dg[8]); t1 = _dg_iso(dg[9])
            if t0: meta_patch["tsstart"] = t0
            if t1: meta_patch["tsend"] = t1
    for _k in ("FORZA", "POSIZIONE", "TEMPS_SUP", "TEMPS_INF", "VUOTO_SUP", "VUOTO_INF"):
        if _k in native_paths:
            try:
                _, _r = _read_wide(native_paths[_k])
                _tt = []
                for _row in _r:
                    try: _tt.append(float(_row.get("Time", "")))
                    except Exception: pass
                if _tt:
                    meta_patch["_native_times"] = _tt
                    break
            except Exception:
                pass
    if "FORZA" in native_paths:
        _, rows = _read_wide(native_paths["FORZA"])
        # Legge F1÷F4 (sensori singoli) e FC (forza combinata con setpoint SPC)
        for _c in ["F1","F2","F3","F4"]:
            pts = _to_pts(rows, _c)
            if pts: data[_c] = pts
        pts = _to_pts(rows, "FC", "SPC")
        if pts: data["FC"] = pts
    if "POSIZIONE" in native_paths:
        _, rows = _read_wide(native_paths["POSIZIONE"])
        for c in ["P1","P2","P3","P4"]:
            pts = _to_pts(rows, c)
            if pts: data[c] = pts
    if "TEMPS_SUP" in native_paths:
        _, rows = _read_wide(native_paths["TEMPS_SUP"])
        for i,c in enumerate(["T1","T2","T3","T4","T5"],1):
            pts = _to_pts(rows, c, "SP")
            if pts: data[f"TS{i}"] = pts
    if "TEMPS_INF" in native_paths:
        _, rows = _read_wide(native_paths["TEMPS_INF"])
        for i,c in enumerate(["T1","T2","T3","T4","T5"],1):
            pts = _to_pts(rows, c, "SP")
            if pts: data[f"TI{i}"] = pts
    if "VUOTO_SUP" in native_paths:
        _, rows = _read_wide(native_paths["VUOTO_SUP"])
        for i,c in enumerate(["V1","V2"],1):
            pts = _to_pts(rows, c, "SET -")
            if pts: data[f"VS{i}"] = pts
    if "VUOTO_INF" in native_paths:
        _, rows = _read_wide(native_paths["VUOTO_INF"])
        for i,c in enumerate(["V1","V2"],1):
            pts = _to_pts(rows, c, "SET -")
            if pts: data[f"VI{i}"] = pts
    return data, meta_patch


def _merge_native_data(base_data, base_meta, native_data, meta_patch):
    merged = dict(base_data); merged.update(native_data)
    meta = dict(base_meta); meta.update(meta_patch)
    return merged, meta


def _filter_partite(partite_str, stampo_name):
    """Filtra la stringa partite in base al profilo stampo."""
    if not partite_str: return partite_str
    parts = [p.strip() for p in partite_str.replace("/",",").split(",") if p.strip()]
    sn = stampo_name.upper()
    if "FRONT FIREWALL" in sn:
        filtered = [p for p in parts if "RF" in p.upper()]
    elif "CENTRAL COFANGO" in sn:
        filtered = [p for p in parts if "IC" in p.upper()]
    elif "SIDE COFANGO" in sn:
        filtered = [p for p in parts if "SD" in p.upper() or "SS" in p.upper()]
    else:
        return partite_str
    return "/".join(filtered) if filtered else partite_str


def generate_lamborghini_pdf(csv_path, stampo_name, output_path, logo_path=None, filter_params=None, t_start=None, t_end=None, preloaded_data=None, preloaded_meta=None):
    if logo_path is None:
        here=os.path.dirname(os.path.abspath(csv_path))
        candidate=os.path.join(here,"lamborghini_logo.png")
        if os.path.exists(candidate): logo_path=candidate
    pr=dict(_PROFILES[stampo_name]); pr["_nome"]=stampo_name
    if preloaded_data is not None and preloaded_meta is not None:
        data, meta = preloaded_data, preloaded_meta
    else:
        data, meta = _pdf_parse_csv(csv_path)
    if filter_params is not None:
        data={k:v for k,v in data.items() if k in filter_params}
    if t_start is not None or t_end is not None:
        _ts0=t_start or 0; _ts1=t_end or float("inf")
        data={k:[(s,v,st,sp) for s,v,st,sp in pts if _ts0<=s<=_ts1] for k,pts in data.items()}
        data={k:v for k,v in data.items() if v}
    FW,FH=8.27,11.69; L,W,MID,BOT,H=0.10,0.87,0.490,0.055,0.375
    if not pr.get("persico"):
        # Asse del tempo allungato se il ciclo dura piu' del previsto
        _xm = data_xmax(data)
        if _xm and pr.get("x_ticks") and _xm > pr["x_max"]:
            pr["x_ticks"] = extend_ticks(pr["x_ticks"], _xm); pr["x_max"] = pr["x_ticks"][-1]
        # Setpoint temperature dalla colonna Setpoint del CSV, se presente
        pr["temp_set_sup"] = setpoint_of(data, [f"TS{i}" for i in range(1,9)], pr["temp_set_sup"])
        pr["temp_set_inf"] = setpoint_of(data, [f"TI{i}" for i in range(1,9)], pr["temp_set_inf"])
    with PdfPages(output_path) as pdf:
        if pr.get("persico"):
            _persico_v8_pages(pdf, data, meta, pr, logo_path=logo_path)
        elif "Cannon" in pr.get("pressa", ""):
            from .pdf_cannon import cannon_pages
            _lp = logo_path or os.path.join(_APP_DIR, "lamborghini_logo.png")
            cannon_pages(pdf, data, meta, pr, logo_path=_lp)
        else:
            fig=plt.figure(figsize=(FW,FH),facecolor="white")
            _pdf_hdr_p1(fig,meta,pr,1,logo_path=logo_path); pdf.savefig(fig,bbox_inches="tight",dpi=150); plt.close(fig)
            fig=plt.figure(figsize=(FW,FH),facecolor="white"); _pdf_hdr_g(fig,2)
            _pdf_temp(fig.add_axes([L,MID+0.01,W,H]),data,[f"TS{i}" for i in range(1,9)],pr["temp_set_sup"],"TEMPERATURA SUPERIORE (°C)",pr)
            _pdf_temp(fig.add_axes([L,BOT,W,H]),data,[f"TI{i}" for i in range(1,9)],pr["temp_set_inf"],"TEMPERATURA INFERIORE (°C)",pr)
            pdf.savefig(fig,bbox_inches="tight",dpi=150); plt.close(fig)
            fig=plt.figure(figsize=(FW,FH),facecolor="white"); _pdf_hdr_g(fig,3)
            _skip = pr.get("skip_seconds", 0)
            _data_pf = {k:[(s,v,st,sp) for s,v,st,sp in pts if s >= _skip] for k,pts in data.items()} if _skip else data
            _pdf_posiz(fig.add_axes([L,MID+0.01,W,H]),_data_pf,[f"Z{i}" for i in range(1,5)],pr)
            _pdf_forza(fig.add_axes([L,BOT,W,H]),_data_pf,[f"F{i}" for i in range(1,5)],pr)
            pdf.savefig(fig,bbox_inches="tight",dpi=150); plt.close(fig)
            fig=plt.figure(figsize=(FW,FH),facecolor="white"); _pdf_hdr_g(fig,4)
            _vuoto_sup_bg_xmax = pr.get("vuoto_bg_xmax_sup", pr.get("vuoto_bg_xmax"))
            _vuoto_sup_bg_ymax = pr.get("vuoto_bg_ymax_sup", pr.get("vuoto_bg_ymax"))
            _vuoto_inf_bg_xmax = pr.get("vuoto_bg_xmax_inf", pr.get("vuoto_bg_xmax"))
            _vuoto_inf_bg_ymax = pr.get("vuoto_bg_ymax_inf", pr.get("vuoto_bg_ymax"))
            _sup_draw_bg = not pr.get("vuoto_no_bg_sup", False)
            _inf_draw_bg = not pr.get("vuoto_no_bg_inf", False)
            _pdf_vuoto(fig.add_axes([L,MID+0.01,W,H]),data,["VS1","VS2"],[0.0,0.0],"VUOTO SUPERIORE [bar]",["V1 Sup","V2 Sup"],pr, bg_xmax=_vuoto_sup_bg_xmax, bg_ymax=_vuoto_sup_bg_ymax, draw_bg=_sup_draw_bg)
            _pdf_vuoto(fig.add_axes([L,BOT,W,H]),data,["VI1","VI2","VI3","VI4"],[0.0,0.0,0.0,0.0],"VUOTO INFERIORE [bar]",["V1 Inf","V2 Inf","V3 Inf","V4 Inf"],pr, bg_xmax=_vuoto_inf_bg_xmax, bg_ymax=_vuoto_inf_bg_ymax, draw_bg=_inf_draw_bg)
            pdf.savefig(fig,bbox_inches="tight",dpi=150); plt.close(fig)
