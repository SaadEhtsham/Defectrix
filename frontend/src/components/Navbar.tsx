import { useEffect, useState } from "react";
import { NavLink, useLocation } from "react-router-dom";
import Icon from "./Icon";
import type { IconName } from "./Icon";

const links: Array<{ to: string; label: string; icon: IconName }> = [
  { to: "/", label: "Home", icon: "grid" },
  { to: "/repository-input", label: "Scan a Repository", icon: "scan" },
  { to: "/prediction-history", label: "Prediction History", icon: "history" },
  { to: "/how-it-works", label: "How It Works", icon: "book" },
  { to: "/feedback", label: "Feedback", icon: "message" },
];

export default function Navbar() {
  const [open, setOpen] = useState(false);
  const location = useLocation();
  useEffect(() => {
    if (!open) return;
    const close = (event: KeyboardEvent) => { if (event.key === "Escape") setOpen(false); };
    document.addEventListener("keydown", close);
    return () => document.removeEventListener("keydown", close);
  }, [open]);
  const title = location.pathname === "/prediction-result" ? "Prediction results"
    : links.find((item) => item.to === location.pathname)?.label || "Defectrix";
  return <>
    <a className="skip-link" href="#main-content">Skip to content</a>
    {open && <button className="nav-scrim" aria-label="Close navigation" onClick={() => setOpen(false)} />}
    <aside className={`app-sidebar ${open ? "is-open" : ""}`} aria-label="Main navigation">
      <NavLink to="/" className="brand" onClick={() => setOpen(false)}>
        <span className="brand-mark"><Icon name="scan" size={24} /></span>
        <strong>Defectrix</strong>
      </NavLink>
      <nav>{links.map((item) => <NavLink key={item.to} to={item.to} end={item.to === "/"}
        className={({ isActive }) => `nav-link ${isActive || (item.to === "/repository-input" && location.pathname === "/prediction-result") ? "active" : ""}`}
        onClick={() => setOpen(false)}><Icon name={item.icon} /><span>{item.label}</span>
      </NavLink>)}</nav>
      <div className="sidebar-bottom"><Icon name="code" size={16} /><span>GitHub defect prediction</span></div>
    </aside>
    <header className="app-topbar"><div className="topbar-breadcrumb">
      <button className="icon-button mobile-nav-toggle" aria-label="Open navigation" aria-expanded={open} onClick={() => setOpen(!open)}><Icon name="menu" /></button>
      <strong>{title}</strong>
    </div><span className="topbar-local">Local</span></header>
  </>;
}
