import sqlite3
from datetime import datetime
import os
import uuid

DB_PATH = os.path.join(os.path.dirname(__file__), '../pipeline_logs.db')

def init_db(db_path=DB_PATH):
    """
    Initialisiert die Datenbank und erstellt die Logs-Tabelle.
    
    Args:
        db_path (str): Pfad zur Datenbankdatei
    """
    conn = sqlite3.connect(db_path)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS logs (
            id TEXT PRIMARY KEY,
            trace_id TEXT NOT NULL,
            timestamp TEXT NOT NULL,
            step TEXT NOT NULL,
            data TEXT
        )
    """)
    conn.commit()
    conn.close()

def log_to_db(step, data, trace_id, db_path=DB_PATH):
    """
    Schreibt einen Log-Eintrag in die Datenbank.
    
    Args:
        step (str): Name des Pipeline-Schritts
        data (str): Zu loggende Daten
        trace_id (str): Trace-ID für die Verfolgung
        db_path (str): Pfad zur Datenbankdatei
        
    Returns:
        str: Generierte Log-ID oder None bei Fehler
    """
    try:
        conn = sqlite3.connect(db_path, timeout=20.0)
        c = conn.cursor()
        now = datetime.now()
        id_base = now.strftime("%d%m%Y%H%M")
        c.execute("SELECT COUNT(*) FROM logs WHERE id LIKE ?", (id_base + "%",))
        count = c.fetchone()[0]
        log_id = f"{id_base}{count}"
        timestamp = now.isoformat()
        c.execute(
            "INSERT INTO logs (id, trace_id, timestamp, step, data) VALUES (?, ?, ?, ?, ?)",
            (log_id, trace_id, timestamp, step, data)
        )
        conn.commit()
    except Exception as e:
        print(f"Database logging error: {e}")
        return None
    finally:
        conn.close()
    return log_id

def get_logs(trace_id=None, db_path=DB_PATH):
    """
    Ruft Logs aus der Datenbank ab, optional gefiltert nach Trace-ID.
    
    Args:
        trace_id (str, optional): Trace-ID für die Filterung
        db_path (str): Pfad zur Datenbankdatei
        
    Returns:
        list: Liste der Log-Einträge
    """
    try:
        conn = sqlite3.connect(db_path, timeout=20.0)
        c = conn.cursor()
        if trace_id:
            c.execute("SELECT id, trace_id, timestamp, step, data FROM logs WHERE trace_id = ? ORDER BY timestamp DESC", (trace_id,))
        else:
            c.execute("SELECT id, trace_id, timestamp, step, data FROM logs ORDER BY timestamp DESC")
        logs = c.fetchall()
    except Exception as e:
        print(f"Database read error: {e}")
        return []
    finally:
        conn.close()
    return logs

def get_log_by_id(log_id, db_path=DB_PATH):
    """
    Ruft einen spezifischen Log-Eintrag nach ID ab.
    
    Args:
        log_id (str): ID des Log-Eintrags
        db_path (str): Pfad zur Datenbankdatei
        
    Returns:
        tuple: Log-Eintrag oder None bei Fehler
    """
    try:
        conn = sqlite3.connect(db_path, timeout=20.0)
        c = conn.cursor()
        c.execute("SELECT id, trace_id, timestamp, step, data FROM logs WHERE id = ?", (log_id,))
        log = c.fetchone()
    except Exception as e:
        print(f"Database read error: {e}")
        return None
    finally:
        conn.close()
    return log

if __name__ == "__main__":
    init_db()
    test_trace_id = str(uuid.uuid4())
    test_id = log_to_db("test_step", "Testdaten", test_trace_id)
    print("Test-Log-ID:", test_id)
    print("Alle Logs:", get_logs())
    print("Logs zu Trace-ID:", get_logs(test_trace_id))
    print("Einzelnes Log:", get_log_by_id(test_id)) 