import { useEffect, useState } from "react";
import { LogOut } from "lucide-react";

import Login from "./pages/Login";
import Workspace from "./Workspace";
import type { Session } from "./api";

import "./index.css";

function App() {
  const [session, setSession] = useState<Session | null>(null);

  useEffect(() => {
    if (!session) return;

    const remaining = Math.max(
      0,
      session.expiresAt - Date.now()
    );

    const timeout = window.setTimeout(() => {
      setSession(null);
    }, remaining);

    return () => window.clearTimeout(timeout);
  }, [session]);

  if (!session) {
    return <Login onLogin={setSession} />;
  }

  return (
    <>
      <div className="session-bar">
        <span>
          Authenticated as <strong>{session.user.role}</strong>
        </span>

        <button
          className="logout-button"
          onClick={() => setSession(null)}
        >
          <LogOut size={16} />
          Sign out
        </button>
      </div>

      <Workspace />
    </>
  );
}

export default App;