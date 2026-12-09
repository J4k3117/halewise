// SPDX-License-Identifier: AGPL-3.0-only

import "./index.css";

import { StrictMode } from "react";
import { createRoot } from "react-dom/client";

import { App } from "./app/App";

const container = document.getElementById("root");
if (container === null) {
  throw new Error("Halewise: element #root is missing in index.html.");
}

createRoot(container).render(
  <StrictMode>
    <App />
  </StrictMode>,
);
