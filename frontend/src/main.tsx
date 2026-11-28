import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import "./index.css";
import CidadaoChat from "./pages/CidadaoChat";
import Home from "./pages/Home";
import PainelGestor from "./pages/PainelGestor";
import { auth } from "./services/api";

function Protegida({ children }: { children: JSX.Element }) {
  return auth.logado() ? children : <Navigate to="/denunciar?login=1" replace />;
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route path="/denunciar" element={<CidadaoChat />} />
        <Route path="/painel" element={<Protegida><PainelGestor /></Protegida>} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  </StrictMode>,
);
