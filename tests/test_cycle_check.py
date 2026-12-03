# -*- coding: utf-8 -*-
"""Test dei controlli di affidabilita' del ciclo (dati sintetici)."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from mouldgraph.cycle_check import (force_out_of_limits, find_gaps, extend_ticks, setpoint_of, check_cycle,
                                    file_cycle_number, is_unreadable, out_of_scale, ERR, WARN)
from mouldgraph.pdf_plant import _PROFILES


def _write_persico_csv(path, rows):
    """rows: [(partita, idciclo, param, 'dd_mm_YYYY_HH_MM_SS', valore)]"""
    with open(path, "w", encoding="utf-8") as f:
        f.write("REPORT GENERATED ON: 19/11/2026 06:00:00\n")
        f.write("Partita,Materiale,IdCiclo,Parametro,Timestamp,Valore,Step,Setpoint\n")
        for p, c, par, ts, v in rows:
            f.write(f"{p};47B801570;{c};{par};{ts};{str(v).replace('.', ',')};Step;Setpoint;;;\n")


def _ts(sec):
    h, r = divmod(6 * 3600 + sec, 3600)
    m, s = divmod(r, 60)
    return f"19_11_2026_{h:02d}_{m:02d}_{s:02d}"


class GraphUtilsTests(unittest.TestCase):
    def test_find_gaps_only_on_gap(self):
        xs = [0, 6, 12, 18, 24, 2000, 2006, 2012]
        self.assertEqual(find_gaps(xs), [(24, 2000)])

    def test_find_gaps_variable_sampling_cannon(self):
        # 1 s in chiusura, 30 s a regime: nessun buco
        xs = list(range(0, 50)) + list(range(80, 1700, 30))
        self.assertEqual(find_gaps(xs), [])

    def test_extend_ticks(self):
        self.assertEqual(extend_ticks([44, 88, 132], 200)[-1], 220)
        self.assertEqual(extend_ticks([44, 88, 132], 100), [44, 88, 132])

    def test_setpoint_from_file_or_default(self):
        data = {"TS1": [(44, 130.0, 0, 132.0), (58, 131.0, 0, 132.0)]}
        self.assertEqual(setpoint_of(data, ["TS1"], 130.0), 132.0)
        self.assertEqual(setpoint_of({"TS1": [(0, 1.0, 0, None)]}, ["TS1"], 130.0), 130.0)


class CycleCheckTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.pr = _PROFILES["Front Firewall"]

    def tearDown(self):
        self.tmp.cleanup()

    def _path(self, name):
        return os.path.join(self.tmp.name, name)

    def test_regular_cycle_has_no_warnings(self):
        path = self._path("CN016-C01_100_19_11_2026.csv")
        rows = [("26RF000001", "99", "VI1", _ts(t), -480.0 if t < 1490 else -10.0)
                for t in range(0, 1500, 6)]
        _write_persico_csv(path, rows)
        data = {"VI1": [(t, -480.0 if t < 1490 else -10.0, 0, None) for t in range(0, 1500, 6)]}
        self.assertEqual(check_cycle(path, data, {}, self.pr), [])

    def test_gap_partita_change_and_truncation(self):
        path = self._path("CN016-C01_101_19_11_2026.csv")
        rows = [("26RF000001", "100", "VI1", _ts(0), -20.0)]
        rows += [("26RF000002", "100", "VI1", _ts(t), -490.0) for t in range(1900, 2500, 6)]
        _write_persico_csv(path, rows)
        data = {"VI1": [(0, -20.0, 0, None)] + [(t - 0, -490.0, 0, None) for t in range(1900, 2500, 6)]}
        texts = " | ".join(t for _, t in check_cycle(path, data, {}, self.pr))
        self.assertIn("partita cambia", texts)
        self.assertIn("Mancano i dati", texts)
        self.assertIn("non viene rilasciato", texts)

    def test_known_persico_id_shift_not_reported(self):
        path = self._path("CN016-C01_200_19_11_2026.csv")
        _write_persico_csv(path, [("26RF000001", "199", "TS1", _ts(t), 130) for t in range(0, 1500, 6)])
        texts = " ".join(t for _, t in check_cycle(path, {}, {}, self.pr))
        self.assertNotIn("nome del file", texts)

    def test_native_files_of_other_cycle_and_unreadable(self):
        csv = self._path("CN016-C01_300_19_11_2026.csv")
        _write_persico_csv(csv, [("26RF000001", "299", "TS1", _ts(t), 130) for t in range(0, 1500, 6)])
        good = self._path("FORZA_301.CSV")
        with open(good, "w") as f:
            f.write("REPORT GENERATED ON: x\nTime;F1\n44,9;160\n")
        bad = self._path("VUOTO_INF_301.CSV")
        with open(bad, "wb") as f:
            f.write(bytes(range(256)) * 8)
        self.assertTrue(is_unreadable(bad))
        self.assertFalse(is_unreadable(good))
        w = check_cycle(csv, {}, {}, self.pr, {"FORZA": good, "VUOTO_INF": bad})
        texts = " | ".join(t for _, t in w)
        self.assertIn("illeggibile", texts)
        self.assertIn("ciclo 301", texts)
        self.assertTrue(all(lv == ERR for lv, _ in w))

    def test_file_cycle_number(self):
        self.assertEqual(file_cycle_number("CN016-C01_26184_30_11_2026.csv"), "26184")
        self.assertEqual(file_cycle_number("CN017-C01_19001_20261126_115635.csv"), "19001")
        self.assertEqual(file_cycle_number("DATI_GENERALI_26184.CSV"), "26184")
        self.assertIsNone(file_cycle_number("altro.csv"))

    def test_force_out_of_limits(self):
        # chiusura rapida (1 s) poi mantenimento: forza vicina al set -> nessun avviso
        ok = {"F1": [(t, 2500.0, 2, 2500.0) for t in range(0, 30)] +
                    [(t, 12100.0, 4, 12500.0) for t in range(30, 1700, 60)]}
        self.assertIsNone(force_out_of_limits(ok, {"forza_delta": 1000}))
        # mantenimento saltato: setpoint 700 ma la forza scende piano da 12000
        bad = {"F1": [(t, 2500.0, 2, 2500.0) for t in range(0, 30)] +
                     [(t, 12000.0 - 6.5 * (t - 30), 5, 700.0) for t in range(30, 1700, 60)]}
        msg = force_out_of_limits(bad, {"forza_delta": 1000})
        self.assertIsNotNone(msg)
        self.assertIn("setpoint 700", msg)

    def test_out_of_scale(self):
        data = {"TS4": [(t, 45.0, 0, None) for t in range(44, 1500, 14)],
                "TS1": [(t, 135.0, 0, None) for t in range(44, 1500, 14)]}
        w = out_of_scale(data, [("temp_y", ["TS1", "TS4"])], self.pr)
        self.assertEqual(len(w), 1)
        self.assertIn("TS4", w[0][1])
        self.assertEqual(w[0][0], WARN)


if __name__ == "__main__":
    unittest.main()
