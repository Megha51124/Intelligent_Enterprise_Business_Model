import axios from "axios";

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
}

export interface CurrentUser {
  user_id: string;
  organization_id: string;
  employee_id?: string | null;
  role: "admin" | "manager" | "employee";
}

export interface Session {
  token: string;
  expiresAt: number;
  user: CurrentUser;
}

export const api = axios.create({
  baseURL: "/api/v1",
  timeout: 30000,
});

export function authHeaders(token: string) {
  return {
    Authorization: `Bearer ${token}`,
  };
}

export async function login(
  email: string,
  password: string
): Promise<Session> {
  const response = await api.post<TokenResponse>("/auth/login", {
    email,
    password,
  });

  const token = response.data.access_token;
  const expiresAt = Date.now() + response.data.expires_in * 1000;

  const identity = await api.get<CurrentUser>("/auth/me", {
    headers: authHeaders(token),
  });

  return {
    token,
    expiresAt,
    user: identity.data,
  };
}