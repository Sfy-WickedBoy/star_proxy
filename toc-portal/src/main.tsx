import React from "react";
import ReactDOM from "react-dom/client";

import App from "./App";
import "./styles.css";
import "./studio.css";

const root = document.getElementById("root")!;
const app = <React.StrictMode><App /></React.StrictMode>;
const canonical = document.querySelector<HTMLLinkElement>('link[rel="canonical"]');
if (!document.documentElement.hasAttribute("data-local-lab") && canonical?.href === window.location.origin + window.location.pathname && !window.location.search && root.hasChildNodes()) {
  ReactDOM.hydrateRoot(root, app);
} else {
  ReactDOM.createRoot(root).render(app);
}
