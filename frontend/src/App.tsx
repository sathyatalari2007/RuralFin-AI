import React from "react";
import { AppProvider, useApp } from "./context/AppContext";
import { Layout } from "./components/Layout";
import { LoginPage } from "./pages/LoginPage";
import { OverviewPage } from "./pages/OverviewPage";
import { BorrowersPage } from "./pages/BorrowersPage";
import { RegisterBorrowerPage } from "./pages/RegisterBorrowerPage";
import { UploadPage } from "./pages/UploadPage";
import { OcrPage } from "./pages/OcrPage";
import { MultilingualPage } from "./pages/MultilingualPage";
import { ClassificationPage } from "./pages/ClassificationPage";
import { ReconciliationPage } from "./pages/ReconciliationPage";
import { CashFlowPage } from "./pages/CashFlowPage";
import { SeasonalityPage } from "./pages/SeasonalityPage";
import { ProfilePage } from "./pages/ProfilePage";
import { GapsPage } from "./pages/GapsPage";
import { QueriesPage } from "./pages/QueriesPage";
import { AgentsPage } from "./pages/AgentsPage";
import { KnowledgePage } from "./pages/KnowledgePage";
import { ScenariosPage } from "./pages/ScenariosPage";
import { ReportsPage } from "./pages/ReportsPage";
import { AuditPage } from "./pages/AuditPage";
import { EvalPage } from "./pages/EvalPage";
import { SettingsPage } from "./pages/SettingsPage";

const PageRouter: React.FC = () => {
  const { activePage } = useApp();
  switch (activePage) {
    case "overview": return <OverviewPage />;
    case "borrowers": return <BorrowersPage />;
    case "register": return <RegisterBorrowerPage />;
    case "upload": return <UploadPage />;
    case "ocr": return <OcrPage />;
    case "multilingual": return <MultilingualPage />;
    case "classification": return <ClassificationPage />;
    case "reconciliation": return <ReconciliationPage />;
    case "cashflow": return <CashFlowPage />;
    case "seasonality": return <SeasonalityPage />;
    case "profile": return <ProfilePage />;
    case "gaps": return <GapsPage />;
    case "queries": return <QueriesPage />;
    case "agents": return <AgentsPage />;
    case "knowledge": return <KnowledgePage />;
    case "scenarios": return <ScenariosPage />;
    case "reports": return <ReportsPage />;
    case "audit": return <AuditPage />;
    case "eval": return <EvalPage />;
    case "settings": return <SettingsPage />;
    default: return <OverviewPage />;
  }
};

const AuthGate: React.FC = () => {
  const { member, authChecked } = useApp();
  if (!authChecked) {
    return (
      <div className="min-h-screen bg-[#F6F7F9] flex items-center justify-center text-xs text-[#5B6472]">
        Verifying session…
      </div>
    );
  }
  if (!member) {
    return <LoginPage />;
  }
  return (
    <Layout>
      <PageRouter />
    </Layout>
  );
};

export const App: React.FC = () => (
  <AppProvider>
    <AuthGate />
  </AppProvider>
);

export default App;
