import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter, Route, Routes, useLocation } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import RecentScans from "./RecentScans";
import { fetchPredictionHistory, fetchPredictionHistoryDetail } from "../services/api";

vi.mock("../services/api", () => ({ fetchPredictionHistory: vi.fn(), fetchPredictionHistoryDetail: vi.fn() }));
const renderRecent = () => render(<MemoryRouter><RecentScans /></MemoryRouter>);

describe("RecentScans", () => {
  beforeEach(() => vi.resetAllMocks());
  it("shows an honest empty state", async () => {
    vi.mocked(fetchPredictionHistory).mockResolvedValue({ history: [] });
    renderRecent();
    expect(await screen.findByText("No scans yet.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Scan your first repository" })).toHaveAttribute("href", "/repository-input");
  });
  it("handles an unavailable backend", async () => {
    vi.mocked(fetchPredictionHistory).mockRejectedValue(new Error("offline fixture"));
    renderRecent();
    expect(await screen.findByRole("status")).toBeInTheDocument();
    expect(await screen.findByText(/Recent scans unavailable/)).toBeInTheDocument();
  });
  it("opens saved results through the existing API", async () => {
    const scan = { id: "scan-1", repo_url: "https://github.com/local/fixture", commit_sha: "abcd1234", scanned_at: "2026-12-30T00:00:00Z", total_files_scanned: 2, high_risk_count: 0, medium_risk_count: 0, low_risk_count: 2, defective_count: 0, average_risk_probability: .1 };
    vi.mocked(fetchPredictionHistory).mockResolvedValue({ history: [scan] });
    vi.mocked(fetchPredictionHistoryDetail).mockResolvedValue({ ...scan, history_id: scan.id, results: [] });
    function Result() { const location = useLocation(); return <p>Opened {location.state.predictionResponse.history_id}</p>; }
    render(<MemoryRouter><Routes><Route path="/" element={<RecentScans />} /><Route path="/prediction-result" element={<Result />} /></Routes></MemoryRouter>);
    fireEvent.click(await screen.findByRole("button", { name: /local\/fixture/ }));
    expect(await screen.findByText("Opened scan-1")).toBeInTheDocument();
    expect(fetchPredictionHistoryDetail).toHaveBeenCalledWith(scan.id);
  });
});
