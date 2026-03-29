"use client";

import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { api } from "@/lib/api";

type Role = "seeker" | "recruiter";

interface User {
  user_id: string;
  role: Role;
  email: string;
}

interface AuthContextType {
  user: User | null;
  loading: boolean;
  login: (email: string, password: string) => Promise<void>;
  signup: (email: string, password: string, role: string, name: string) => Promise<void>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    try {
      const stored = localStorage.getItem("th_user");
      if (stored) setUser(JSON.parse(stored));
    } catch {
      localStorage.removeItem("th_user");
      localStorage.removeItem("th_token");
    } finally {
      setLoading(false);
    }
  }, []);

  const login = async (email: string, password: string) => {
    const res = await api.login(email, password);
    localStorage.setItem("th_token", res.token);
    const nextUser = { user_id: res.user_id, role: res.role as Role, email };
    localStorage.setItem("th_user", JSON.stringify(nextUser));
    setUser(nextUser);
  };

  const signup = async (email: string, password: string, role: string, name: string) => {
    const res = await api.signup(email, password, role, name);
    localStorage.setItem("th_token", res.token);
    const nextUser = { user_id: res.user_id, role: res.role as Role, email };
    localStorage.setItem("th_user", JSON.stringify(nextUser));
    setUser(nextUser);
  };

  const logout = async () => {
    try {
      await api.logout();
    } catch {
      // Intentionally ignore API logout errors; local cleanup still proceeds.
    }
    localStorage.removeItem("th_token");
    localStorage.removeItem("th_user");
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, loading, login, signup, logout }}>
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be inside AuthProvider");
  return ctx;
}
