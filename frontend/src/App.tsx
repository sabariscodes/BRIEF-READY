import React from 'react';
import { BrowserRouter, Route, Routes } from 'react-router-dom';
import { ProjectProvider } from './context/ProjectContext';
import { AppShell } from './components/AppShell';
import { DashboardPage } from './pages/DashboardPage';
import { IntakePage } from './pages/IntakePage';
import { AnalysisPage } from './pages/AnalysisPage';
import { ReadingsPage } from './pages/ReadingsPage';
import { DecisionSupportPage } from './pages/DecisionSupportPage';
import { UpdatesPage } from './pages/UpdatesPage';
import { ConflictsPage } from './pages/ConflictsPage';
import { ScopeDiffPage } from './pages/ScopeDiffPage';
import { ReplayPage } from './pages/ReplayPage';
import { BriefPage } from './pages/BriefPage';
import { SettingsPage } from './pages/SettingsPage';
import { TutorialPage } from './pages/TutorialPage';

export const AppRoutes: React.FC = () => (
  <AppShell>
    <Routes>
      <Route path="/" element={<DashboardPage />} />
      <Route path="/intake" element={<IntakePage />} />
      <Route path="/analysis" element={<AnalysisPage />} />
      <Route path="/readings" element={<ReadingsPage />} />
      <Route path="/decisions" element={<DecisionSupportPage />} />
      <Route path="/updates" element={<UpdatesPage />} />
      <Route path="/conflicts" element={<ConflictsPage />} />
      <Route path="/diff" element={<ScopeDiffPage />} />
      <Route path="/replay" element={<ReplayPage />} />
      <Route path="/brief" element={<BriefPage />} />
      <Route path="/settings" element={<SettingsPage />} />
      <Route path="/tutorial" element={<TutorialPage />} />
    </Routes>
  </AppShell>
);

export const App: React.FC = () => (
  <ProjectProvider>
    <BrowserRouter>
      <AppRoutes />
    </BrowserRouter>
  </ProjectProvider>
);

export default App;
