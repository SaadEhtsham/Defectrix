import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { fetchPredictionHistory, fetchPredictionHistoryDetail } from "../services/api";
import type { PredictionHistorySummary } from "../types/prediction";
import Icon from "./Icon";

export default function RecentScans() {
  const [scans, setScans] = useState<PredictionHistorySummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [opening, setOpening] = useState("");
  const navigate = useNavigate();
  useEffect(() => {
    let active = true;
    fetchPredictionHistory().then((data) => { if (active) setScans(data.history.slice(0, 3)); })
      .catch(() => { if (active) setError("Recent scans unavailable. Check the backend connection."); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);
  const open = async (id: string) => {
    setOpening(id); setError("");
    try { navigate("/prediction-result", { state: { predictionResponse: await fetchPredictionHistoryDetail(id) } }); }
    catch { setError("This scan could not be opened. Try Prediction History."); }
    finally { setOpening(""); }
  };
  return <section className="recent-scans" aria-labelledby="recent-scans-title">
    <header><h2 id="recent-scans-title">Recent scans</h2><Link to="/prediction-history">View all<Icon name="arrow" size={15} /></Link></header>
    {loading ? <p className="recent-empty" role="status">Loading scans…</p> : error ? <p className="recent-empty" role="status">{error}</p>
      : !scans.length ? <div className="recent-empty"><Icon name="history" size={25} /><p>No scans yet.</p><Link to="/repository-input">Scan your first repository</Link></div>
      : <div className="recent-list">{scans.map((scan) => <button className="recent-scan" key={scan.id} disabled={!!opening} onClick={() => void open(scan.id)}>
        <Icon name="code" size={20} /><div><strong>{scan.repo_url.replace(/^https?:\/\/github.com\//, "").replace(/\.git$/, "")}</strong><small>{scan.commit_sha.slice(0, 8)} · {scan.total_files_scanned} files</small></div>
        <time dateTime={scan.scanned_at}>{new Date(scan.scanned_at).toLocaleDateString()}</time><span>{opening === scan.id ? "Opening…" : "View scan"}<Icon name="arrow" size={16} /></span>
      </button>)}</div>}
  </section>;
}
