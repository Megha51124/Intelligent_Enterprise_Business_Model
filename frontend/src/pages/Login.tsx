import { useState } from "react";
import type { FormEvent } from "react";
import { Layers, LockKeyhole, Mail } from "lucide-react";

import { login } from "../api";
import type { Session } from "../api";

interface Props {
  onLogin: (session: Session) => void;
}

export default function Login({ onLogin }: Props) {
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  async function handleLogin(event: FormEvent) {
    event.preventDefault();

    setLoading(true);
    setError("");

    try {
      const session = await login(email.trim(), password);
      setPassword("");
      onLogin(session);
    } catch {
      setError(
        "Unable to sign in. Check your credentials, membership and backend connection."
      );
    } finally {
      setLoading(false);
    }
  }

  return (
    <div className="login-screen">
      <div className="login-card">
        <div className="login-logo">
          <Layers size={30} />
        </div>

        <h1>Enterprise Intelligence</h1>
        <p>Sign in to your company workspace.</p>

        <form className="project-form" onSubmit={handleLogin}>
          <label>
            <span className="login-label">
              <Mail size={16} />
              Email address
            </span>

            <input
              type="email"
              autoComplete="username"
              placeholder="name@company.com"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              required
            />
          </label>

          <label>
            <span className="login-label">
              <LockKeyhole size={16} />
              Password
            </span>

            <input
              type="password"
              autoComplete="current-password"
              placeholder="Enter your password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              required
            />
          </label>

          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}

          <button
            className="primary-button"
            type="submit"
            disabled={loading}
          >
            {loading ? "Signing in..." : "Sign in"}
          </button>
        </form>
      </div>
    </div>
  );
}