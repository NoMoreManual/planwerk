# Planwerk · NoMoreManual

Automatische Wochenpläne für Kurse und Therapien, z. B. für eine Reha-Klinik.
Beispiel: erfundene Demo-Daten der „Klinik Dr. Becker am Möhnesee“ (64 Patient:innen, 13 Fachkräfte, 15 Räume, 13 Kurse).

## Seiten
| Seite | Inhalt |
|---|---|
| Dashboard | KPIs, Tagesverlauf, Therapiemix, Qualitäts-Radar, Auslastung Personal, Raum-Heatmap, Abdeckung je Kurs, offene Bedarfe, Score-Verlauf |
| Plan erstellen | Kapazitäts-Check, Strategien, Gewichtung, mehrere Varianten mit Score, interaktive Vorschau, Speichern |
| Wochenplan | Tages- und Wochenansicht je Raum, Fachkraft, Patient:in oder Kurs, Suche, Details, Export (PDF, Excel, CSV) |
| Historie | Score-Verlauf, Freigeben, Archivieren, Löschen, Vergleich zweier Pläne |
| Stammdaten | Patient:innen, Verordnungen, Kurse, Personal, Räume (bearbeitbar), Demo laden, JSON-Import/Export |
| Einstellungen | Planungstage, Kernzeit, Mittagspause, Raster, Puffer |

## Regeln, die jeder Plan einhält (automatisch geprüft)
Keine Doppelbuchung von Personal, Räumen oder Patient:innen · Qualifikation passt · Raummerkmal passt ·
Kapazität · Arbeitszeiten und Wochenstunden · Anwesenheitstage · Mittagspause · Puffer · Zeitfenster je Kurs ·
max. Termine je Kurs und Tag · Tageslimit je Patient:in.

## Start
```bash
python -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/streamlit run app.py --server.port 8530 --server.baseUrlPath planwerk
```
Daten liegen in `data/` (`master.json`, `index.json`, `plans/*.json`). Login optional: siehe `.streamlit/secrets.toml.example`.

## Test
```bash
python tests/smoke_test.py
```
