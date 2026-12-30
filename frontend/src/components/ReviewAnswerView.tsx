import type { ReviewAnswer, ReviewFile } from "../utils/reviewAnswers";
import NumericalShap from "./NumericalShap";
import Icon from "./Icon";

export function ReviewPriorities({ files, onExplain }: { files: ReviewFile[]; onExplain?: (question: string) => void }) {
  return <ol className="chat-priorities">{files.map((file) => <li key={file.file_id}>
    <span className="chat-rank">{file.risk_rank}</span><div><strong title={file.file_path}>{file.file_path.split("/").pop()}</strong><div className="chat-score-track"><i style={{ width: `${file.risk_score * 100}%` }} /></div></div>
    <span className="chat-file-score">{(file.risk_score * 100).toFixed(1)}%</span>
    {onExplain && <button className="icon-button" aria-label={`Explain ${file.file_path}`} title="Explain score" onClick={() => onExplain(`Explain ${file.file_path}`)}><Icon name="chevron" size={16} /></button>}
  </li>)}</ol>;
}

function Recommendations({ answer }: { answer: ReviewAnswer }) {
  const grouped = new Map<string, string[]>();
  answer.files.forEach((file) => {
    const items = answer.kind === "testing" ? file.testing_recommendations : file.review_recommendations;
    new Set(items).forEach((text) => grouped.set(text, [...(grouped.get(text) || []), file.file_path]));
  });
  const items = [...grouped];
  const common = items.length > 0 && items.every(([, paths]) => paths.length === answer.files.length);
  const render = (rows: typeof items) => <ul className="chat-recommendations">{rows.map(([text, paths]) => <li key={text}><p>{text}</p>{!common && <small title={paths.join(", ")}>{paths.map((path) => path.split("/").pop()).join(", ")}</small>}</li>)}</ul>;
  return <>{items.length ? render(items.slice(0, 3)) : <p>No recommendations were recorded.</p>}
    {items.length > 3 && <details className="technical-details"><summary>{items.length - 3} more recommendations</summary>{render(items.slice(3))}</details>}
    {common && answer.files.length > 1 && <p className="chat-scope">Applies to all {answer.files.length} priority files.</p>}
  </>;
}

export default function ReviewAnswerView({ answer }: { answer: ReviewAnswer }) {
  return <><h3>{answer.title}</h3><p>{answer.text}</p>
    {answer.kind === "priorities" && <ReviewPriorities files={answer.files} />}
    {answer.kind === "shap" && answer.files.map((file) => <section className="chat-file-evidence" key={file.file_id}><h4 title={file.file_path}>{file.file_path.split("/").pop()} <span>{(file.risk_score * 100).toFixed(1)}%</span></h4><NumericalShap explanation={file.shap_explanation} /><details className="technical-details"><summary>Recorded observations</summary><ul>{file.observations.map((text) => <li key={text}>{text}</li>)}</ul></details></section>)}
    {(answer.kind === "testing" || answer.kind === "actions") && <Recommendations answer={answer} />}
    {answer.notes && <><ul className="chat-recommendations">{answer.notes.slice(0, 3).map((text) => <li key={text}>{text}</li>)}</ul>{answer.notes.length > 3 && <details className="technical-details"><summary>{answer.notes.length - 3} more limitations</summary><ul>{answer.notes.slice(3).map((text) => <li key={text}>{text}</li>)}</ul></details>}</>}
  </>;
}
