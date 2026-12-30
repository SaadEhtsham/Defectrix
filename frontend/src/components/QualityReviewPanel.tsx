import { useEffect, useRef, useState } from "react";
import type { FormEvent } from "react";
import { createQualityReview, fetchLatestQualityReview, fetchQualityReviewStatus, getApiErrorMessage } from "../services/api";
import type { QualityReviewMode, QualityReviewReport, QualityReviewStatus } from "../types/prediction";
import { buildReviewPdfHtml } from "../utils/reviewReport";
import { answerReviewQuestion } from "../utils/reviewAnswers";
import type { ReviewAnswer } from "../utils/reviewAnswers";
import FullQualityReview from "./FullQualityReview";
import ReviewAnswerView, { ReviewPriorities } from "./ReviewAnswerView";
import Icon from "./Icon";

interface Turn { id: number; question: string; answer: ReviewAnswer }
const modeNames = { mock: "Mock review", local: "Local review", groq: "Groq review", local_fallback: "Local fallback" };

export default function QualityReviewPanel({ historyId }: { historyId?: string }) {
  const [mode, setMode] = useState<QualityReviewMode>("mock");
  const [status, setStatus] = useState<QualityReviewStatus | null>(null);
  const [report, setReport] = useState<QualityReviewReport | null>(null);
  const [busy, setBusy] = useState(false);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const [actionMessage, setActionMessage] = useState("");
  const [draft, setDraft] = useState("");
  const [turns, setTurns] = useState<Turn[]>([]);
  const generationStarted = useRef(false);
  const nextTurn = useRef(0);
  const trigger = useRef<HTMLButtonElement>(null);
  const panel = useRef<HTMLElement>(null);
  const latestTurn = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!historyId) return;
    let active = true;
    Promise.all([fetchQualityReviewStatus(), fetchLatestQualityReview(historyId)]).then(([configuration, saved]) => {
      if (active) { setStatus(configuration); if (!generationStarted.current) setReport(saved.review); }
    }).catch(() => {
      if (active && !generationStarted.current) setError("Saved review unavailable. You can still generate a mock review.");
    });
    return () => { active = false; };
  }, [historyId]);

  useEffect(() => {
    if (!open) return;
    panel.current?.focus();
    const escape = (event: KeyboardEvent) => {
      if (event.key === "Escape") { setOpen(false); trigger.current?.focus(); }
    };
    document.addEventListener("keydown", escape);
    return () => document.removeEventListener("keydown", escape);
  }, [open]);
  useEffect(() => {
    if (open && turns.length) latestTurn.current?.scrollIntoView?.({ block: "start", behavior: "smooth" });
  }, [open, turns.length]);

  const close = () => { setOpen(false); trigger.current?.focus(); };
  const generate = async () => {
    if (!historyId || busy) return;
    setOpen(true); generationStarted.current = true;
    setBusy(true); setError(""); setActionMessage("");
    try { setReport(await createQualityReview(historyId, mode)); setTurns([]); setDraft(""); }
    catch (cause) { setError(getApiErrorMessage(cause, "Review could not be generated. Predictions remain available. Please try again.")); }
    finally { setBusy(false); }
  };
  const ask = (question: string) => {
    const cleaned = question.trim().slice(0, 500);
    if (!report || busy || !cleaned) return;
    setTurns((previous) => [...previous, { id: nextTurn.current++, question: cleaned, answer: answerReviewQuestion(report, cleaned) }]);
    setDraft(""); setActionMessage("");
  };
  const submit = (event: FormEvent) => { event.preventDefault(); ask(draft); };
  const copy = async () => {
    if (!report) return;
    try { await navigator.clipboard.writeText(report.report_text); setActionMessage("Review copied."); }
    catch { setActionMessage("Clipboard unavailable. Copy text from the full report."); }
  };
  const pdf = () => {
    if (!report) return;
    const preview = window.open("", "_blank", "width=960,height=820");
    if (!preview) { setActionMessage("Allow the report window to open, then try Export as PDF again."); return; }
    preview.opener = null;
    preview.document.open(); preview.document.write(buildReviewPdfHtml(report)); preview.document.close(); preview.focus();
    setActionMessage("Choose Print / Save as PDF in the report window.");
  };
  const json = () => {
    if (!report) return;
    const url = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], { type: "application/json" }));
    const anchor = document.createElement("a"); anchor.href = url; anchor.download = `quality-review-${report.review_id}.json`; anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  };

  return <>
    <section className="assistant-launcher" aria-label="Software Quality Review Agent">
      <Icon name="message" size={22} /><h2>Review assistant</h2>
      <button ref={trigger} className="primary-button" aria-expanded={open} aria-controls="quality-assistant" onClick={() => report || busy ? setOpen(true) : void generate()} disabled={!historyId}>
        {busy ? "View review in progress" : report ? "Open quality review" : "Generate quality review"}<Icon name="arrow" size={17} />
      </button>
      {!historyId && <p>Open this scan from Prediction History to generate a review.</p>}
    </section>
    {open && <aside ref={panel} tabIndex={-1} id="quality-assistant" className="assistant-drawer" role="dialog" aria-modal="false" aria-labelledby="assistant-title">
      <header className="assistant-header"><h2 id="assistant-title">Review assistant</h2><button className="icon-button" aria-label="Close assistant" onClick={close}><Icon name="close" /></button></header>
      <div className="assistant-toolbar"><label htmlFor="review-mode">Review mode</label><select id="review-mode" aria-label="Review mode" value={mode} disabled={busy} onChange={(event) => setMode(event.target.value as QualityReviewMode)}><option value="mock">Mock</option><option value="local">Local</option><option value="groq" disabled={!status?.groq_ready}>Groq free tier</option></select>
        {report && <div className="assistant-tools"><button className="icon-button" aria-label="Copy Review" title="Copy review" onClick={copy}><Icon name="copy" size={18} /></button><button className="icon-button" aria-label="Export as PDF" title="Export PDF" onClick={pdf}><Icon name="download" size={18} /></button><button className="icon-button" aria-label="Regenerate Review" title="Regenerate review" onClick={() => void generate()} disabled={busy}><Icon name="refresh" size={18} /></button></div>}
      </div>
      <div className="assistant-content" aria-busy={busy}>
        {error && <div className="error-box" role="alert">{error}</div>}
        {busy && <div className="chat-pending" role="status"><span className="spinner" />Review request in progress…</div>}
        {!busy && !report && <div className="assistant-empty"><Icon name="message" size={32} /><h3>Review this scan</h3><p>Generate a review to see priorities and ask about the findings.</p><button className="primary-button" disabled={!historyId} onClick={() => void generate()}>Generate quality review</button></div>}
        {!busy && report && <>
          <div className="chat-speaker"><span className="chat-avatar"><Icon name="cpu" size={17} /></span><strong>Defectrix</strong><span className="review-status-line" title={report.mode === "mock" ? "LLM responses are simulated. Predictions and numerical SHAP are real." : report.mode === "local" ? "Rule-based review using saved evidence." : "Review generation mode"}>{modeNames[report.mode]}</span></div>
          <article className="chat-response" aria-label="Review summary"><h3>Scan summary</h3><p>{report.summary}</p>
            {report.mode === "local_fallback" && <p className="warning-box" role="status">The LLM was unavailable ({report.fallback_reason}); this is a local evidence report.</p>}
            {(report.scan_coverage?.complete === false || report.prediction_coverage?.complete === false) && <p className="coverage-warning">Partial coverage. Unscored files may have higher risk.</p>}
            {!!report.top_files.length && <><h4>Review first</h4><ReviewPriorities files={report.top_files} onExplain={ask} /></>}
            <FullQualityReview report={report} onJson={json} />
          </article>
          {turns.map((turn, index) => <div className="chat-turn" ref={index === turns.length - 1 ? latestTurn : undefined} key={turn.id}><div className="chat-user"><span>You</span><p>{turn.question}</p></div><div className="chat-speaker"><span className="chat-avatar"><Icon name="cpu" size={17} /></span><strong>Defectrix</strong><span>Saved evidence</span></div><article className="chat-response" aria-label="Assistant answer"><ReviewAnswerView answer={turn.answer} /></article></div>)}
          <div className="assistant-suggestions" aria-label="Suggested questions"><button onClick={() => ask("Explain the highest-risk file")}>Explain top file</button><button onClick={() => ask("What tests should I add?")}>Suggest tests</button><button onClick={() => ask("What are the model limitations?")}>Model limits</button></div>
        </>}
        {actionMessage && <p className="action-message" role="status">{actionMessage}</p>}
      </div>
      <footer className="assistant-footer"><form className="assistant-composer" onSubmit={submit}><textarea aria-label="Ask about this scan" placeholder="Ask about this scan…" rows={2} maxLength={500} value={draft} disabled={!report || busy} onChange={(event) => setDraft(event.target.value)} onKeyDown={(event) => { if (event.key === "Enter" && !event.shiftKey && !event.nativeEvent.isComposing) { event.preventDefault(); ask(draft); } }} /><button type="submit" className="icon-button" aria-label="Send question" title="Send question" disabled={!report || busy || !draft.trim()}><Icon name="arrow" size={19} /></button></form><small>Follow-ups use saved evidence. No additional LLM calls.</small></footer>
    </aside>}
  </>;
}
