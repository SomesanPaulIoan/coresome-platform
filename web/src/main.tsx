import React from "react";
import ReactDOM from "react-dom/client";
import { App } from "./App";
import { applyTheme, initializeThemeSync, preferredTheme } from "./theme";
import "./styles.css";
import "./tokens.css";
import "./product.css";
import "./home/home.css";
import "./home/discovery.css";

applyTheme(preferredTheme());
initializeThemeSync();

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <App />
  </React.StrictMode>
);
