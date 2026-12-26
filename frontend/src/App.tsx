import { Navigate, Route, Routes } from "react-router-dom";

import { Layout } from "@/components/Layout";
import ApprovalsPage from "@/features/ApprovalsPage";
import BenchmarksPage from "@/features/BenchmarksPage";
import DashboardPage from "@/features/DashboardPage";
import DataPage from "@/features/DataPage";
import { DocumentDetailPage, DocumentsPage } from "@/features/DocumentsPage";
import GraphPage from "@/features/GraphPage";
import HowItWorksPage from "@/features/HowItWorksPage";
import { IncidentDetailPage, IncidentsPage } from "@/features/IncidentsPage";
import InvestigatePage from "@/features/InvestigatePage";
import JudgmentLabPage from "@/features/JudgmentLabPage";
import LoginPage from "@/features/LoginPage";
import MemoryPage from "@/features/MemoryPage";
import PoliciesPage from "@/features/PoliciesPage";
import { RunDetailPage, RunsPage } from "@/features/RunsPage";
import SearchLabPage from "@/features/SearchLabPage";
import SettingsPage from "@/features/SettingsPage";
import TicketsPage from "@/features/TicketsPage";
import TracesPage from "@/features/TracesPage";
import { auth } from "@/lib/api";

function Protected({ children }: { children: JSX.Element }) {
  return auth.token ? children : <Navigate to="/login" replace />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route element={<Protected><Layout /></Protected>}>
        <Route index element={<DashboardPage />} />
        <Route path="investigate" element={<InvestigatePage />} />
        <Route path="runs" element={<RunsPage />} />
        <Route path="runs/:id" element={<RunDetailPage />} />
        <Route path="incidents" element={<IncidentsPage />} />
        <Route path="incidents/:key" element={<IncidentDetailPage />} />
        <Route path="tickets" element={<TicketsPage />} />
        <Route path="approvals" element={<ApprovalsPage />} />
        <Route path="documents" element={<DocumentsPage />} />
        <Route path="documents/:id" element={<DocumentDetailPage />} />
        <Route path="search" element={<SearchLabPage />} />
        <Route path="graph" element={<GraphPage />} />
        <Route path="memory" element={<MemoryPage />} />
        <Route path="judgments" element={<JudgmentLabPage />} />
        <Route path="policies" element={<PoliciesPage />} />
        <Route path="traces" element={<TracesPage />} />
        <Route path="traces/:id" element={<TracesPage />} />
        <Route path="benchmarks" element={<BenchmarksPage />} />
        <Route path="data" element={<DataPage />} />
        <Route path="settings" element={<SettingsPage />} />
        <Route path="how-it-works" element={<HowItWorksPage />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
