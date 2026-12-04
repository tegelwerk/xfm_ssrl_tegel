import { NavLink, Route, Routes } from "react-router";
import { FinchHeader } from "@blueskyproject/finch";
import InspectionPage from "./InspectionPage";
import SetupPage from "./SetupPage";

export default function App() {
  return (
    <div>
      <FinchHeader
        title="XFM"
        rightSlot={
          <nav style={{ display: "flex", gap: "1rem" }}>
            <NavLink to="/">Setup</NavLink>
            <NavLink to="/inspect">Inspection</NavLink>
          </nav>
        }
      />
      <main style={{ padding: "1.5rem" }}>
        <Routes>
          <Route path="/" element={<SetupPage />} />
          <Route path="/inspect" element={<InspectionPage />} />
        </Routes>
      </main>
    </div>
  );
}
