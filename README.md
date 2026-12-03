# MouldGraph (versione modulare)

App desktop per l'analisi dei dati delle presse industriali e il monitoraggio live
(Cannon, Persico, Krauss Maffei). Python, CustomTkinter, Matplotlib.

Questa è la versione **divisa in moduli** di [MouldGraph](https://github.com/giandomeniconigro90-pixel/MouldGraph).
Il codice viene dal monolite `log_analyzer_desktop_live.py` (commit `a5d62b3` di MouldGraph).
Ogni funzione, classe e metodo è stato copiato senza modifiche, e il confronto
dell'albero sintattico pezzo per pezzo lo ha confermato. Il monolite originale resta
intatto nel repository MouldGraph.

## Avvio

```
pip install -r requirements.txt
python avvia_mouldgraph.py
```

## Exe (PyInstaller)

Automatico su GitHub (`.github/workflows/build-exe.yml`):

- pubblicando una **release** (es. `v2.0`) l'exe `MouldGraph.exe` viene costruito su
  Windows e allegato alla release dopo qualche minuto;
- caricando un tag `v...` (es. `v2.0-beta1`) anche da un branch: release di prova con l'exe;
- in alternativa: tab **Actions** -> **Build exe** -> **Run workflow**; l'exe si scarica
  dalla pagina dell'esecuzione, sezione *Artifacts*.

A mano, su un PC Windows:

```
pip install -r requirements.txt pyinstaller
pyinstaller --noconfirm MouldGraph.spec
```
L'exe finisce in `dist/`.

## Struttura

| File | Contenuto |
|---|---|
| `avvia_mouldgraph.py` | Punto di ingresso |
| `mouldgraph/app.py` | `LogAnalyzerApp`: finestra principale, `__init__`, `_build_ui`; compone i mixin dei tab |
| `mouldgraph/tabs/tab_analisi.py` | Tab Analisi log: apertura, filtri, statistiche, timeline, AI, export JSON/CSV |
| `mouldgraph/tabs/tab_siemens.py` | Tab Siemens |
| `mouldgraph/tabs/tab_grafici.py` | Tab Grafici: anteprima, schermo intero, note, generazione PDF |
| `mouldgraph/tabs/tab_csv.py` | Tab CSV: grafico interattivo, confronto, range, anomalie, export |
| `mouldgraph/tabs/tab_live.py` | Tab Live Data: seriale/simulazione, allarmi, multi-grafico, export |
| `mouldgraph/tabs/tab_help.py` | Tab Guida |
| `mouldgraph/plot_canvas.py` | `InteractivePlotCanvas` (grafico interattivo matplotlib) |
| `mouldgraph/widgets.py` | `TimelineCanvas`, `LineChart`, `PumpCanvas` |
| `mouldgraph/csv_parsers.py` | Parser CSV universale e ciclo lungo, serie, interpolazione |
| `mouldgraph/log_analysis.py` | Parsing log testuali, timeline, analisi AI, anomalie, CSV Siemens |
| `mouldgraph/csv_validation.py` | Validazione CSV e riconoscimento profilo |
| `mouldgraph/pdf_plant.py` | Report PDF plant (profili presse/stampi) |
| `mouldgraph/pdf_lamborghini.py` | Report PDF Lamborghini / Persico v8, pacchetti nativi |
| `mouldgraph/pdf_cannon.py` | Report PDF Cannon, impaginato come gli originali del fornitore |
| `mouldgraph/pdf_front_firewall.py` | Report PDF Front Firewall e riconoscimento tipo CSV |
| `mouldgraph/constants.py` | Colori e costanti condivise |
| `mouldgraph/serial_support.py` | Supporto opzionale pyserial |
| `mouldgraph/ui_utils.py` | `_isolate_scroll` |

I metodi di un tab si modificano nel file del tab. Tutti finiscono comunque in
`LogAnalyzerApp`, quindi `self.` funziona tra un tab e l'altro.

## Test

```
python -m unittest discover -s tests
```

Prove manuali: `PROVA_GRAFICO.md` e `PROVA_LIVE.md` (avvio rapido con i file `AVVIA_PROVA_*.cmd`).

## Controllo dati (tab Grafici)

Quando si carica un CSV (ed eventualmente i file nativi) l'app controlla il ciclo
e mostra gli avvisi nel pannello a sinistra, prima di generare il PDF
(`mouldgraph/cycle_check.py`):

- buchi nei dati, ciclo piu' corto/lungo del solito, vuoto non rilasciato a fine ciclo;
- partita che cambia durante il ciclo, piu' cicli nello stesso file;
- vuoto insufficiente (Persico);
- forza fuori dai limiti (Set +/- tolleranza) per gran parte del ciclo;
- file nativi illeggibili o di un ciclo diverso dal CSV;
- valori fuori dalla scala del grafico (quindi non visibili nel PDF).

In rosso i problemi che rendono il grafico non affidabile: in quel caso l'app chiede
conferma prima di generare il PDF. Accanto a ogni sonda c'e' la media sul ciclo; a ogni
apertura di un CSV tutte le sonde partono spuntate e si tolgono a mano quelle da escludere.
Le note per ciclo sono salvate in `~/.mouldgraph/note_cicli.json`.

## Problemi noti

- `tests/test_fullscreen_hover.py::test_toolbar_and_resize` fallisce con le versioni
  recenti di matplotlib (dimensione del canvas raddoppiata), anche senza modifiche.
