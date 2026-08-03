import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Layout } from "./components/Layout";
import { AskAIPage } from "./pages/AskAI";
import { CompensationPage } from "./pages/Compensation";
import { OrganizationPage } from "./pages/Organization";
import { OverviewPage } from "./pages/Overview";
import { PayrollPage } from "./pages/Payroll";
import { ReviewsPage } from "./pages/Reviews";
import { TalentPage } from "./pages/Talent";
import { TimePage } from "./pages/Time";
import { WorkforcePage } from "./pages/Workforce";
import { ThemeProvider } from "./theme/ThemeContext";

export default function App() {
  return (
    <ThemeProvider>
      <BrowserRouter>
        <Routes>
          <Route element={<Layout />}>
            <Route index element={<OverviewPage />} />
            <Route path="workforce" element={<WorkforcePage />} />
            <Route path="organization" element={<OrganizationPage />} />
            <Route path="compensation" element={<CompensationPage />} />
            <Route path="payroll" element={<PayrollPage />} />
            <Route path="time" element={<TimePage />} />
            <Route path="talent" element={<TalentPage />} />
            <Route path="ask" element={<AskAIPage />} />
            <Route path="reviews" element={<ReviewsPage />} />
            <Route path="*" element={<Navigate to="/" replace />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </ThemeProvider>
  );
}
