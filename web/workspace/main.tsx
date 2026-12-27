import React from "react";
import ReactDOM from "react-dom/client";
import { RouterProvider } from "../src/router";
import { WorkspacePage } from "../src/WorkspacePage";
import { applyTheme, initializeThemeSync, preferredTheme } from "../src/theme";
import "../src/styles.css";
import "../src/tokens.css";
import "../src/product.css";

applyTheme(preferredTheme());
initializeThemeSync();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <RouterProvider>
      <WorkspacePage />
    </RouterProvider>
  </React.StrictMode>
);
