import React from "react";
import ReactDOM from "react-dom/client";
import { RouterProvider } from "../src/router";
import { WorkspacePage } from "../src/WorkspacePage";
import "../src/styles.css";

document.documentElement.dataset.theme = localStorage.getItem("coresome-theme") === "light" ? "light" : "dark";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <RouterProvider>
      <WorkspacePage />
    </RouterProvider>
  </React.StrictMode>
);
