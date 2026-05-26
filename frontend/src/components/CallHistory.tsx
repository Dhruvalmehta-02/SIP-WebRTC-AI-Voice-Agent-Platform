import { useEffect, useState } from "react";
import { apiClient } from "../services/apiClient";

interface CallRecord {
  id: string;
  caller_id: string;
  status: string;
  started_at: string;
  duration_s: number | null;
}

export function CallHistory() {
  const [calls, setCalls] = useState<CallRecord[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    apiClient
      .listCalls()
      .then(setCalls)
      .catch(() => {})
      .finally(() => setLoading(false));
  }, []);

  return (
    <div className="call-history">
      <h3>Call History</h3>
      {loading ? (
        <p style={{ color: "#64748b" }}>Loading…</p>
      ) : calls.length === 0 ? (
        <p style={{ color: "#64748b" }}>No calls yet.</p>
      ) : (
        <table className="history-table">
          <thead>
            <tr>
              <th>Session</th>
              <th>Caller</th>
              <th>Status</th>
              <th>Started</th>
              <th>Duration</th>
            </tr>
          </thead>
          <tbody>
            {calls.map((c) => (
              <tr key={c.id}>
                <td>{c.id.slice(0, 8)}…</td>
                <td>{c.caller_id}</td>
                <td>{c.status}</td>
                <td>{new Date(c.started_at).toLocaleString()}</td>
                <td>{c.duration_s != null ? `${c.duration_s}s` : "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
