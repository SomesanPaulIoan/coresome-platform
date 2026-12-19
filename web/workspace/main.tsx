import React from "react";
import ReactDOM from "react-dom/client";
import { RouterProvider } from "../src/router";
import { WorkspacePage } from "../src/WorkspacePage";
import { applyTheme, preferredTheme } from "../src/theme";
import "../src/styles.css";

applyTheme(preferredTheme());

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <RouterProvider>
      <WorkspacePage />
    </RouterProvider>
  </React.StrictMode>
);
