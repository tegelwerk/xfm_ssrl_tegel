import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router";
import { FinchConfigProvider } from "@blueskyproject/finch";
import "@blueskyproject/finch/style.css";
import "./fields.css";
import App from "./App";

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <FinchConfigProvider config={{}}>
        <App />
      </FinchConfigProvider>
    </BrowserRouter>
  </StrictMode>,
);
