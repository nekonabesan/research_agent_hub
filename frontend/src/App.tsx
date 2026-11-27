// src/App.tsx

import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { MainLayout } from "./layouts/MainLayout";
import { ChatPage } from "./pages/ChatPage";

function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route element={<MainLayout />}>
          <Route
            path="/"
            element={<Navigate to="/chat" replace />}
          />

          <Route
            path="/chat"
            element={
              <div className="p-6 text-slate-500">
                チャットを選択してください
              </div>
            }
          />

          <Route
            path="/chat/:chatId"
            element={<ChatPage />}
          />
        </Route>
      </Routes>
    </BrowserRouter>
  );
}

export default App;