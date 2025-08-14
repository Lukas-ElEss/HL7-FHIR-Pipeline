import React, { useEffect, useState } from "react";
import axios from "axios";
import logo from './logo.svg';
import './App.css';

const API_BASE = "http://localhost:5000/api";
const POLL_INTERVAL = 3000; // 3 Sekunden für Live-Updates

function App() {
  const [logs, setLogs] = useState([]);
  const [filterStep, setFilterStep] = useState("");
  const [filterTrace, setFilterTrace] = useState("");
  const [selectedTrace, setSelectedTrace] = useState(null);
  const [detailLogs, setDetailLogs] = useState([]);
  const [loading, setLoading] = useState(false);
  const [lastUpdateTime, setLastUpdateTime] = useState(null);
  const [newLogsCount, setNewLogsCount] = useState(0);

  // Smart polling - only fetch new logs
  useEffect(() => {
    let interval = setInterval(() => {
      fetchNewLogs();
    }, POLL_INTERVAL);
    fetchLogs(); // Initial fetch
    return () => clearInterval(interval);
    // eslint-disable-next-line
  }, [filterStep, filterTrace]);

  const fetchLogs = async () => {
    setLoading(true);
    try {
      let url = `${API_BASE}/logs`;
      if (filterTrace) url += `?trace_id=${filterTrace}`;
      const res = await axios.get(url);
      let data = res.data;
      if (filterStep) {
        data = data.filter((l) => l.step === filterStep);
      }
      setLogs(data);
      // Set last update time to the most recent log timestamp
      if (data.length > 0) {
        const latestTimestamp = new Date(Math.max(...data.map(log => new Date(log.timestamp))));
        setLastUpdateTime(latestTimestamp);
      }
    } catch (e) {
      setLogs([]);
    }
    setLoading(false);
  };

  const fetchNewLogs = async () => {
    if (!lastUpdateTime) return; // Skip if no initial data yet
    
    try {
      let url = `${API_BASE}/logs`;
      if (filterTrace) url += `?trace_id=${filterTrace}`;
      const res = await axios.get(url);
      let allData = res.data;
      
      if (filterStep) {
        allData = allData.filter((l) => l.step === filterStep);
      }
      
      // Filter only logs newer than lastUpdateTime
      const newLogs = allData.filter(log => new Date(log.timestamp) > lastUpdateTime);
      
      if (newLogs.length > 0) {
        setNewLogsCount(newLogs.length);
        // Update logs with new data
        setLogs(prevLogs => {
          const updatedLogs = [...prevLogs, ...newLogs];
          // Sort by timestamp to maintain order
          return updatedLogs.sort((a, b) => new Date(b.timestamp) - new Date(a.timestamp));
        });
        
        // Update last update time
        const latestTimestamp = new Date(Math.max(...allData.map(log => new Date(log.timestamp))));
        setLastUpdateTime(latestTimestamp);
        
        // Clear new logs count after 2 seconds
        setTimeout(() => setNewLogsCount(0), 2000);
      }
    } catch (e) {
      // Silent fail for polling - don't show errors for background updates
    }
  };

  const fetchDetail = async (traceId) => {
    setSelectedTrace(traceId);
    setLoading(true);
    try {
      const res = await axios.get(`${API_BASE}/logs/${traceId}`);
      setDetailLogs(res.data);
    } catch (e) {
      setDetailLogs([]);
    }
    setLoading(false);
  };

  const uniqueSteps = Array.from(new Set(logs.map((l) => l.step)));

  return (
    <div style={{ maxWidth: 1200, margin: "auto", padding: 24, fontFamily: "sans-serif" }}>
      <h1>HL7-FHIR-Pipeline Logs</h1>
      {newLogsCount > 0 && (
        <div style={{ 
          background: "#e8f5e8", 
          padding: "8px 16px", 
          marginBottom: "16px", 
          borderRadius: "4px",
          border: "1px solid #4caf50"
        }}>
          ✅ {newLogsCount} new log(s) received
        </div>
      )}
      <div style={{ marginBottom: 16 }}>
        <label>Filter Step: </label>
        <select value={filterStep} onChange={e => setFilterStep(e.target.value)}>
          <option value="">Alle</option>
          {uniqueSteps.map((step) => (
            <option key={step} value={step}>{step}</option>
          ))}
        </select>
        <label style={{ marginLeft: 16 }}>Filter Trace-ID: </label>
        <input value={filterTrace} onChange={e => setFilterTrace(e.target.value)} placeholder="Trace-ID" style={{ width: 300 }} />
        <button onClick={fetchLogs} style={{ marginLeft: 8 }}>Suchen</button>
        <span style={{ marginLeft: 16, fontSize: "12px", color: "#666" }}>
          Smart polling: {lastUpdateTime ? `Last update: ${lastUpdateTime.toLocaleTimeString()}` : "Initializing..."}
        </span>
      </div>
      {loading && <div>Lade...</div>}
      <table border={1} cellPadding={6} cellSpacing={0} style={{ width: "100%", background: "#fff" }}>
        <thead style={{ background: "#eee" }}>
          <tr>
            <th>ID</th>
            <th>Trace-ID</th>
            <th>Timestamp</th>
            <th>Step</th>
            <th>Data Preview</th>
            <th>Details</th>
          </tr>
        </thead>
        <tbody>
          {logs.map((log) => (
            <tr key={log.id}>
              <td>{log.id}</td>
              <td>{log.trace_id}</td>
              <td>{log.timestamp.replace("T", " ").slice(0, 19)}</td>
              <td>{log.step}</td>
              <td style={{ maxWidth: 250, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>{log.data.slice(0, 80)}...</td>
              <td>
                <button onClick={() => fetchDetail(log.trace_id)}>Details</button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {selectedTrace && (
        <div style={{ marginTop: 32, padding: 16, background: "#f9f9f9", border: "1px solid #ccc" }}>
          <h2>Details für Trace-ID: {selectedTrace}</h2>
          <button onClick={() => setSelectedTrace(null)} style={{ float: "right" }}>Schließen</button>
          {detailLogs.map((log) => (
            <div key={log.id} style={{ marginBottom: 16, borderBottom: "1px solid #ddd", paddingBottom: 8 }}>
              <b>Step:</b> {log.step} <b>({log.timestamp.replace("T", " ").slice(0, 19)})</b>
              <pre style={{ background: "#eee", padding: 8, marginTop: 4, whiteSpace: "pre-wrap" }}>{log.data}</pre>
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export default App;
