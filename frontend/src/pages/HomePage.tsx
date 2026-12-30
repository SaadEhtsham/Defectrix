import { Link } from "react-router-dom";
import Icon from "../components/Icon";
import RecentScans from "../components/RecentScans";

export default function HomePage() {
  return <div className="page home-page">
    <header className="page-heading"><h1>Overview</h1></header>
    <section className="home-start">
      <div><h2>Analyze a GitHub repository</h2><p>Find high-risk files and see which code metrics influenced their scores.</p>
        <Link to="/repository-input" className="primary-button"><Icon name="scan" size={19} />Scan a repository<Icon name="arrow" size={17} /></Link>
      </div>
      <div className="home-languages"><span>Supported languages</span><div><b><i className="language-dot python" />Python</b><b><i className="language-dot java" />Java</b><b><i className="language-dot cpp" />C++</b></div></div>
    </section>
    <RecentScans />
    <section className="home-tools" aria-label="Analysis tools">
      <Link to="/how-it-works"><Icon name="chart" size={21} /><div><h3>File risk scores</h3><p>Compare files by review priority.</p></div><Icon name="chevron" size={17} /></Link>
      <Link to="/how-it-works"><Icon name="code" size={21} /><div><h3>SHAP explanations</h3><p>See what raised or lowered a score.</p></div><Icon name="chevron" size={17} /></Link>
      <Link to="/prediction-history"><Icon name="message" size={21} /><div><h3>Review assistant</h3><p>Review findings from a saved scan.</p></div><Icon name="chevron" size={17} /></Link>
    </section>
  </div>;
}
