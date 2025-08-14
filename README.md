# HL7-FHIR-Pipeline

Eine vollständige Pipeline zur Verarbeitung von HL7-Nachrichten und deren Konvertierung in FHIR-Ressourcen.

## 📋 Übersicht

Diese Anwendung verarbeitet HL7 v2.5 Nachrichten (insbesondere OMG^O19 - Surgical Orders) und konvertiert sie in FHIR R4B Ressourcen. Die Pipeline umfasst:

- **HL7-Simulator**: Generiert Test-HL7-Nachrichten
- **HL7-Parser**: Validiert und parst HL7-Nachrichten
- **FHIR-Mapper**: Konvertiert HL7-Segmente in FHIR-Ressourcen
- **FHIR-Client**: Sendet Ressourcen an einen FHIR-Server
- **Web-Interface**: React-Frontend für die Interaktion
- **Logging-System**: Vollständige Protokollierung aller Verarbeitungsschritte

## 🏗️ Architektur

```
HL7-FHIR-Pipeline/
│
├── backend/                    # Flask API Backend
│   ├── app/                   # Flask-Anwendung
│   │   ├── main.py           # Anwendungseinstiegspunkt
│   │   ├── routes.py         # API-Endpunkte
│   │   ├── pipeline.py       # HL7-Verarbeitungspipeline
│   │   └── logging.py        # Logging-System
│   ├── parser/               # HL7-Parser
│   │   └── hl7_parser.py    # HL7-Nachrichtenvalidierung
│   ├── mapper/               # FHIR-Mapper
│   │   ├── fhir_mapper.py   # HL7→FHIR-Konvertierung
│   │   └── mapping_tables/  # CSV-Mapping-Dateien
│   ├── client/               # FHIR-Client
│   │   └── fhir_client.py   # FHIR-Server-Kommunikation
│   ├── hl7_sim/             # HL7-Simulator
│   │   └── simulator.py     # Test-Nachrichtengenerator
│   ├── testapp.py           # Test-Anwendung
│   ├── requirements.txt      # Python-Abhängigkeiten
│   └── venv/                # Python Virtual Environment
│
├── frontend/                 # React Frontend
│   ├── src/                 # React-Quellcode
│   ├── public/              # Statische Dateien
│   ├── package.json         # Node.js-Abhängigkeiten
│   └── build/               # Produktions-Build
│
├── fhir-server/             # FHIR-Server (Firely Spark)
│   └── docker-compose.yml   # Docker-Konfiguration
│
└── README.md
```

## 🚀 Installation & Setup

### Voraussetzungen

- **Python 3.8+**
- **Node.js 16+**
- **Docker & Docker Compose**
- **Git**

### 1. Repository klonen

```bash
git clone <repository-url>
cd HL7-FHIR-Pipeline
```

### 2. Backend Setup (Flask API)

```bash
cd backend

# Virtual Environment erstellen
python3 -m venv venv

# Virtual Environment aktivieren
source venv/bin/activate  # Linux/macOS
# oder
venv\Scripts\activate     # Windows

# Abhängigkeiten installieren
pip install -r requirements.txt

# Anwendung starten
python -m app.main
```

Die Flask-API läuft dann auf `http://localhost:5000`

### 3. Frontend Setup (React)

```bash
cd frontend

# Abhängigkeiten installieren
npm install

# Entwicklungsserver starten
npm start
```

Die React-Anwendung läuft dann auf `http://localhost:3000`

### 4. FHIR-Server Setup (Firely Spark)

```bash
cd fhir-server

# Docker-Container starten
docker-compose up -d

# Status prüfen
docker-compose ps
```

Der FHIR-Server läuft dann auf `http://localhost:5555/fhir`

## 🔄 HL7-Nachrichtenverarbeitung

### Verarbeitungsfluss

1. **HL7-Nachricht empfangen** (`POST /api/hl7`)
2. **Validierung & Parsing** (HL7-Parser)
3. **Segment-zu-Ressource-Mapping** (FHIR-Mapper)
4. **FHIR-Bundle erstellen** (mit lokalen Referenzen)
5. **An FHIR-Server senden** (mit Duplikatbehandlung)
6. **Ergebnis protokollieren**

### Detaillierter Ablauf

```
HL7-Nachricht → Parser → Mapper → FHIR-Client → FHIR-Server
     ↓           ↓        ↓          ↓            ↓
  Validierung  Segmente  Ressourcen  Bundle    Speicherung
     ↓           ↓        ↓          ↓            ↓
  Logging    Logging   Logging    Logging     Logging
```

### Unterstützte HL7-Segmente

- **MSH** → MessageHeader
- **PID** → Patient
- **PV1** → Encounter
- **ORC** → ServiceRequest
- **OBR** → ServiceRequest (Erweiterung)
- **TQ1** → ServiceRequest (Zeitplanung)
- **DG1** → Condition

### FHIR-Ressourcen

- **Patient**: Demographische Daten
- **Encounter**: Krankenhausaufenthalt
- **ServiceRequest**: Chirurgische Anordnungen
- **Condition**: Diagnosen
- **MessageHeader**: Nachrichten-Metadaten

## 🔗 FHIR-Compliant Local References

Die Pipeline implementiert jetzt vollständig FHIR-konforme lokale Referenzen innerhalb von Request-Bundles gemäß der [FHIR-Spezifikation](https://linuxforhealth.github.io/FHIR/guides/FHIRServerUsersGuide#48-using-local-references-within-request-bundles).

### Funktionalitäten

- **Lokale Identifikatoren**: Jede Ressource erhält eine eindeutige `urn:uuid:` Referenz
- **Referenzauflösung**: Automatische Auflösung von Platzhalter- und relativen Referenzen
- **Zirkuläre Referenzen**: Unterstützung für gegenseitig referenzierende Ressourcen
- **FHIR-Konformität**: Einhaltung der offiziellen FHIR-Verarbeitungsregeln

### Verarbeitungsregeln

1. **POST vor PUT**: Erstellungsanfragen werden vor Update-Anfragen verarbeitet
2. **Keine Reihenfolgeabhängigkeit**: Referenzierende Ressourcen können vor referenzierten Ressourcen definiert werden
3. **Server-Auflösung**: Der FHIR-Server löst lokale Referenzen automatisch während der Bundle-Verarbeitung auf

### Beispiel

```json
{
  "resourceType": "Bundle",
  "type": "transaction",
  "entry": [
    {
      "fullUrl": "urn:uuid:patient-123",
      "resource": {
        "resourceType": "Patient",
        "identifier": [{"system": "http://hospital.local", "value": "12345"}]
      },
      "request": {"method": "POST", "url": "Patient"}
    },
    {
      "resource": {
        "resourceType": "Encounter",
        "subject": {"reference": "urn:uuid:patient-123"}
      },
      "request": {"method": "POST", "url": "Encounter"}
    }
  ]
}
```

### Migration

Das bestehende Platzhalter-System (`placeholder-patient`, `placeholder-encounter`) funktioniert weiterhin und wird automatisch aufgelöst. Neue Implementierungen können direkt lokale Referenzen verwenden.

**Weitere Details**: Siehe [LOCAL_REFERENCES.md](backend/LOCAL_REFERENCES.md) für eine vollständige Dokumentation.

## 🛠️ API-Endpunkte

### HL7-Verarbeitung

```http
POST /api/hl7
Content-Type: text/plain

MSH|^~\&|OP_SYSTEM|HOSPITAL|PMS|HOSPITAL|20250723125942||OMG^O19|MSG000001|P|2.5|||||||
PID|1||5355598860^^^HOSPITAL||Koch^Agnes^^^^||19720723|M|||Lachmannweg 36^^Ludwigsburg^^45399^DE||07486500910|||||||||||||||||
PV1|1|I|OP^^^|||||8658^Gustav Neureuther|||||||||||||||||805868|||||||||||||||||||||||||20250723|
ORC|NW|OP-2025-46873||||||202507231259|||8658^Gustav Neureuther||+49(0)9586872909|
```

### Logs abrufen

```http
GET /api/logs
GET /api/logs?trace_id=<trace_id>
```

### Test-Patient abrufen

```http
GET /api/fhir/patient?lastname=Doe
```

## 🧪 Testing

### HL7-Simulator verwenden

```bash
cd backend
source venv/bin/activate
python testapp.py
```

### Local Reference Tests

Testen Sie die FHIR-konformen lokalen Referenzen:

```bash
cd backend
source venv/bin/activate
python test_local_references.py
```

Die Tests decken ab:
- ✅ Lokale Referenz-Erstellung
- ✅ Relative Referenz-Auflösung
- ✅ Zirkuläre Referenzen
- ✅ Bundle-Validierung
- ✅ FHIR-Spezifikations-Konformität

### Manuelle Tests

```bash
# Backend-Test
curl -X POST http://localhost:5000/api/hl7 \
  -H "Content-Type: text/plain" \
  -d "MSH|^~\&|OP_SYSTEM|HOSPITAL|PMS|HOSPITAL|20250723125942||OMG^O19|MSG000001|P|2.5|||||||"

# Logs abrufen
curl http://localhost:5000/api/logs
```

## 📊 Logging & Monitoring

### Log-Einträge

- `pipeline_started`: Pipeline-Start
- `raw_hl7_received`: Empfangene HL7-Nachricht
- `hl7_parsed`: Geparste HL7-Nachricht
- `mapping_started`: FHIR-Mapping gestartet
- `mapping_completed`: FHIR-Mapping abgeschlossen
- `fhir_client_started`: FHIR-Client-Kommunikation gestartet
- `fhir_connection_success`: Verbindung zum FHIR-Server erfolgreich
- `local_identifiers_generated`: Lokale Identifikatoren generiert
- `bundle_ordering`: Bundle-Einträge nach POST/PUT sortiert
- `fhir_bundle_created`: FHIR-konformes Bundle erstellt
- `bundle_created`: Bundle mit allen Einträgen erstellt
- `reference_resolved`: Referenz erfolgreich aufgelöst
- `reference_warning`: Referenz-Auflösung fehlgeschlagen
- `fhir_server_request`: FHIR-Server-Anfrage
- `fhir_server_response`: FHIR-Server-Antwort
- `fhir_transaction_success`: FHIR-Transaktion erfolgreich
- `fhir_resources_created`: FHIR-Ressourcen erfolgreich erstellt
- `pipeline_completed`: Pipeline erfolgreich abgeschlossen

### Log-Datenbank

Alle Logs werden in `backend/pipeline_logs.db` gespeichert und können über die API abgerufen werden.

## 🔧 Konfiguration

### Backend-Konfiguration

- **Flask-Port**: 5000 (Standard)
- **Debug-Modus**: Aktiviert für Entwicklung
- **CORS**: Aktiviert für Frontend-Kommunikation

### FHIR-Server-Konfiguration

- **URL**: `http://localhost:5555/fhir`
- **Content-Type**: `application/fhir+json`
- **Duplikatbehandlung**: Aktiviert

### Frontend-Konfiguration

- **React-Port**: 3000 (Standard)
- **API-Base-URL**: `http://localhost:5000`

## 🐛 Troubleshooting

### Häufige Probleme

1. **Port bereits belegt**
   ```bash
   # Port prüfen
   lsof -i :5000
   # Prozess beenden
   kill -9 <PID>
   ```

2. **Virtual Environment nicht aktiviert**
   ```bash
   source venv/bin/activate
   ```

3. **Node.js-Abhängigkeiten**
   ```bash
   cd frontend
   rm -rf node_modules package-lock.json
   npm install
   ```

4. **Docker-Container nicht erreichbar**
   ```bash
   cd fhir-server
   docker-compose down
   docker-compose up -d
   ```

### Logs prüfen

```bash
# Backend-Logs
tail -f backend/pipeline_logs.db

# Docker-Logs
docker-compose logs -f
```

## 📝 Entwicklung

### Code-Struktur

- **Backend**: Flask mit modularem Aufbau
- **Frontend**: React mit funktionalen Komponenten
- **Mapping**: CSV-basierte Konfiguration
- **Logging**: SQLite-basiertes Logging-System

### Erweiterungen

1. **Neue HL7-Segmente**: Mapping-Tabellen erweitern
2. **Neue FHIR-Ressourcen**: Handler-Klassen erstellen
3. **Frontend-Features**: React-Komponenten hinzufügen
