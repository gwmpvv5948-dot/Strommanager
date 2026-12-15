## 0.1.139

- Jahresvergleich wie im Mockup: Netzbezug, gesamte Erzeugung und Einspeisung als Säulen; Verbrauch als gestrichelte Bilanzlinie. Umschaltung auf Verbrauchsbalken über „Bilanz“.
- Jahrestabelle mit Autarkie und Eigenverbrauch; echte historische Zähleranteile aus HA-Statistiken. Teiljahre sind schraffiert, fehlende Werte bleiben unbekannt.

## 0.1.138

- Kleines Jahres-Balkendiagramm direkt unten in der Stromverbrauchs-Kachel.
- Frühere Jahre werden aus HA-Langzeitstatistiken rekonstruiert. Vollständige Kalenderjahre, schraffierte Teiljahre mit Startdatum und das laufende Jahr bis heute sind getrennt beschriftet. Fehlende Monate werden nicht hochgerechnet.
- Archivabruf einmal täglich im Hintergrund; bestehende Jahresbilanz und Zählerwechsel bleiben berücksichtigt.

## 0.1.137

- Neue Jahresverbrauchs-Kachel: Netzbezug + Dach/Garage/Schuppen-Erzeugung − Einspeisung, jeweils ab dem 1. Januar in der HA-Zeitzone.
- Zählerwechsel mit getrennten alten/neuen Bezugs- und Einspeisezählern; voreingestellt auf den 12.10.2026. Physische Anfangsstände der neuen Zähler sind unter Jahresbilanz einstellbar (Voreinstellung 0 kWh). Erst später erfasste HA-Messwerte werden nicht als Einbaustände abgezogen.
- Verwendet resetbereinigte HA-Langzeitstatistiken und ergänzt aktuelle Messwerte genau einmal. Stündlicher Hintergrundabruf; fehlende Jahresanfangsstände bleiben unbekannt.
- Aufklappbare Aufschlüsselung je Zähler und PV-Anlage, zusätzlich HA-Sensor „Stromverbrauch Jahr“. Automatischer Jahreswechsel; Folgejahre verwenden nur die neuen Netz-Zähler.

## 0.1.136

- PV-Prognose mit umschaltbarer lokaler Verschattung, Solcast-Vergleich und Details je Halbstunde.

## 0.1.134

- Energie-Fahrplan und Energie jetzt zeigen Netzstrom in Blau und den Hausspeicher in Grün.

## 0.1.133

- Stromkosten mit Monatssumme und monatlichem Grundpreis, verteilt auf die Kalendertage.

## 0.1.132

- Die PV-Vorteil-Karte wechselt vollständig zwischen Vorteil und Stromkosten. Optionaler Tagesgrundpreis in den Einstellungen.

## 0.1.131

- Tageskosten aus Netzbezug und Arbeitspreis als umschaltbares Wochendiagramm in Dein PV-Vorteil.

## 0.1.130

- Beim Pausieren gibt der Strommanager die Hausspeicherentladung auf 2.500 W frei.

## 0.1.129

- HiGHS plant nur Haus und Hausspeicher. Tesla-Ladebefehle und Aufwecken sind auf den Modus Tesla-Sofortladen beschränkt.

## 0.1.128

- HiGHS minimiert nach dem Tesla-Ladeziel die Zahl der Ladestarts, damit die Ladung in möglichst wenigen zusammenhängenden Blöcken erfolgt.

## 0.1.127

- Bei eingeschalteter Wallbox hat das Tesla-Ladeziel im HiGHS-Fahrplan Vorrang. Netzfreigaben und feste Speichergrenzen gelten weiterhin.

## 0.1.126

- Energie jetzt zeigt den aktiven Tesla-Ladevorgang mit Autosymbol, Blitz und Wattwert unter dem Haus.

## 0.1.125

- Tesla-Mindestladestrom pro Phase einstellbar, standardmäßig 12 A. Gilt im Energie-Fahrplan und in der Ladesteuerung.

# Änderungen

## 0.1.124

- Verbrauch-Kachel in „Haus Verbrauch · Prognose“ umbenannt.


## 0.1.123

- Scrollposition bei regelmäßiger Aktualisierung an der aktuell sichtbaren Kachel festhalten. Automatisches Browser-Scroll-Anchoring im Panel deaktiviert, um doppelte Positionskorrekturen zu verhindern.


## 0.1.122

- Verbrauch-Kachel: Hausspeicher-SoC und PV-Verlauf als glatte, begrenzte Kurven statt sichtbarer Treppen und harter Knicke. Rein visuelle Interpolation; Messwerte, Energiebilanzen und Datenlücken bleiben erhalten.


## 0.1.121

- Tesla-Hinweise im Fahrplan gekürzt: kompakt „Tesla · Wallbox aus“. Weckbestätigung nur noch in den eingeklappten Berechnungsdetails; laufendes Wecken kurz anzeigen.


## 0.1.120

- Frühere Tesla-Steuerfehler bei ausdrücklich ausgeschalteter Wallbox nicht mehr als aktuellen Steuerfehler anzeigen; Verlauf und Wiederholungsbegrenzung bleiben erhalten.
- Befehlsplanung sperrt Tesla-Befehle bei ausgeschalteter Wallbox unabhängig von einer älteren Ladeentscheidung.


## 0.1.119

- Hausversorgung vor normaler Tesla-Ladung optimieren: kein nächtliches Zurückhalten des Hausspeichers allein zugunsten des Tesla-Ladeziels.
- Nur ausgelöste Tesla-Mindestladung hat bis zum Mindestziel Vorrang. Anschluss und aktuelle Fahrzeugdaten bleiben Voraussetzung für die Ausführung. Ein älterer letzter SoC unter der Startschwelle darf die Mindestladung vormerken und das geplante Wecken anstoßen.


## 0.1.118

- Berechnungshinweis bei automatischer Aktualisierung eines sichtbaren Fahrplans ausgeblendet. Er erscheint ohne vorhandenes Diagramm während der Berechnung sowie bei manueller Neuberechnung.
- Jetzt neu berechnen fordert tatsächlich eine neue Optimierung an und umgeht die normale Wartezeit.


## 0.1.117

- Energie jetzt: Einspeisung heute direkt neben Bezug heute, aus dem konfigurierbaren Tageszähler sensor.tagesexport. Drei kompakte Tageswerte nebeneinander.


## 0.1.116

- Tesla-Planung über Wallbox an/aus, unabhängig vom Schlafzustand. Letzter bekannter SoC bis 24 Stunden wird ausdrücklich als vorläufig angezeigt.
- Vor geplantem Ladestart Tesla über seine eindeutig zugeordnete Aufwecken-Taste wecken; aktuelle Fahrzeugdaten, Standort und Anschluss bestätigen. Kein Laden mit bloßen Schätzwerten. Maximal drei Weckversuche pro 24 Stunden mit mindestens 15 Minuten Abstand.


## 0.1.96

- Festtarifplanung: Börsenpreis beeinflusst weder HiGHS-Ziel noch Tesla-Netzfreigabe oder laufende Steuerung. Preis bleibt reine Anzeige.
- EE-Modellgewicht auf 25 % des bisherigen Gewichts reduziert; EE-Freigabeschwelle für flexible Tesla-Netzladung bleibt erhalten.
- Preisgrenzen-Einstellungen und irreführende Ladegründe entfernt.

## 0.1.95

- Schnellbedienung „Tesla-Sofortladen“ mit maximal zulässigem Strom bis 16 A und gesperrter Hausspeicherentladung. Preis-/PV-Planung wird übergangen, technische Schutzprüfung bleibt erhalten.
- Nach Fahrzeuglimit oder Beenden: Rückkehr zum vorherigen Modus nach bestätigtem Ladestopp; Zustand bleibt über Neustarts erhalten.
- Eingestellten Ladestrom in der Tesla-Kachel anzeigen.

## 0.1.94

- Zusammenhängende Tesla-Ladeblöcke durch höheres Startgewicht (0,05 € Modellgewicht/Start) bevorzugt; keine zusätzliche Netzfreigabe bei Wolken.

- Tesla-Fahrplan plant nur Aus oder 10–16 A. Ein kleines Ladezeit-Modellgewicht bevorzugt höhere Ströme bei vergleichbaren Bedingungen. Schutz- und Geräteobergrenzen bleiben verbindlich.
- Tesla-Zielübersicht und Preisprognose-Status unten bei der Fahrplan-Erklärung.

## 0.1.93

- Tesla-Optimierung: 60 Sekunden je Solve-Stufe statt 15 Sekunden; ein Thread und bestehende Lösungsprüfungen bleiben erhalten.
- Fehlermeldung nennt die betroffene Stufe, Laufzeit und Suchknoten. HA-Protokoll ergänzt Zielwert, Schranke, Lücke und Modellgröße. Erfolgreiche Pläne enthalten Stufendiagnosen.
- Ladestart-Variablen exakt an den Wechsel von Aus nach Ein gekoppelt; unnötige ganzzahlige Mehrdeutigkeiten entfernt.

## 0.1.92

- Tesla-Optimierung: Zeitlimit je Solve-Stufe von 5 auf 15 Sekunden erhöht. Prüfungen und Fallback bleiben erhalten.
- „Schorschi Ladegerät-Leistung“ aus der Verbraucheranzeige ausgeschlossen.

## 0.1.91

- Akku- und Tesla-Angaben aus „Energie jetzt“ entfernt.
- Hausspeicher und Tesla als eigene Kacheln direkt unter dem Energie-Fahrplan.

## 0.1.90

- Akku-Grenzwerte rechts neben dem Akku statt als Fußlegende; große Ladestandsanzeige darüber.
- Tesla mit überarbeiteter Fahrzeug-Silhouette und Anordnung näher am Mockup: Fahrzeug, Prozent, Energieinhalt, Ladebalken, Status und Ziel-Felder.

## 0.1.89

- Separate Kachel „Dein Fahrzeug“ entfernt; die Fahrzeugdarstellung steht zentral im Energie-Fahrplan.

- Hausspeicher als gefüllter Akku mit Grenzmarkierungen und Tesla als Fahrzeugvisualisierung im Energie-Fahrplan.
- Ladezustand, Leistung, Ziele und modellierter Energieinhalt aus bestehenden HA-Daten; keine Mockup-Beispielwerte im Betrieb.

## 0.1.88

- PV-Tagesverteilung übernimmt zukünftige PV-Flüsse aus dem Energie-Fahrplan bis Mitternacht; historische Bilanz bleibt erhalten.
- Netz- und Akkuenergie werden nicht als PV gezählt. Ohne gültigen vollständigen Fahrplan bleiben Zukunftswerte offen.

## 0.1.87

- Animiertes Zahnrad mit „Wird berechnet …“ während der Fahrplanberechnung, auch bei Neuberechnung eines vorhandenen Plans.
- Konkrete Fehler bleiben nach Ende der Berechnung sichtbar; reduzierte Bewegung des Betriebssystems wird berücksichtigt.

## 0.1.86

- Einfarbige Sonne-Haus-Blitz-Variante als eigenes Icon in der HA-Seitenleiste. Verwendet die vom HA-Theme vorgegebene Iconfarbe.
- Icon wird global geladen, damit es auch vor dem Öffnen des Strommanager-Panels verfügbar ist.

## 0.1.85

- Eigenes Strommanager-Icon im Panel, in der HACS-Beschreibung und als lokale Home-Assistant-Markenbilder (256/512 Pixel).
- Das Listen-Icon hängt von der Unterstützung lokaler Markenbilder in der verwendeten HACS-Version ab.

## 0.1.84

- „Dein PV-Vorteil“ zeigt nach dem Neuladen die aktuelle Kalenderwoche. Frühere Wochen bleiben per Pfeil wählbar.
- Börsenpreisdiagramm zusammen mit dem EE-Anteil im gemeinsamen Bereich „EE-Anteil & Börsenpreis“ ein- und ausklappbar.

## 0.1.83

- HACS-Metadaten für Installation und Updates als benutzerdefiniertes Integrations-Repository.
- Dokumentierte Übernahme bestehender Installationen mit Sicherung und Datenprüfung.
- Domain, Config-Entry-ID, Lern-Datenbank und Speicherschlüssel bleiben unverändert; keine Änderung der Regelung.
