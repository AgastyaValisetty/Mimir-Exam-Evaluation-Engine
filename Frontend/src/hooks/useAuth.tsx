import {
  createContext,
  useContext,
  useState,
  useEffect,
  useCallback,
  type ReactNode,
} from "react";
import { useNavigate } from "@tanstack/react-router";
import { login as apiLogin, getMe, resetPassword as apiResetPassword, type UserProfile } from "@/api/auth";

interface AuthContextType {
  user: UserProfile | null;
  token: string | null;
  isLoading: boolean;
  isAuthenticated: boolean;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  resetPassword: (newPassword: string) => Promise<void>;
  refreshUser: () => Promise<void>;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [token, setToken] = useState<string | null>(() =>
    typeof window !== "undefined" ? localStorage.getItem("mimir-token") : null,
  );
  const [isLoading, setIsLoading] = useState(true);

  // On mount: validate existing token via /auth/me
  useEffect(() => {
    if (!token) {
      setIsLoading(false);
      return;
    }
    getMe()
      .then(setUser)
      .catch(() => {
        // Token invalid or expired — clear
        localStorage.removeItem("mimir-token");
        setToken(null);
        setUser(null);
      })
      .finally(() => setIsLoading(false));
  }, []); // eslint-disable-line react-hooks/exhaustive-deps

  const login = useCallback(async (username: string, password: string) => {
    const res = await apiLogin(username, password);
    localStorage.setItem("mimir-token", res.token);
    setToken(res.token);

    // Fetch full profile
    const profile = await getMe();
    setUser(profile);

    if (res.force_reset) {
      throw new Error("FORCE_RESET");
    }
  }, []);

  const logout = useCallback(() => {
    localStorage.removeItem("mimir-token");
    setToken(null);
    setUser(null);
  }, []);

  const resetPassword = useCallback(
    async (newPassword: string) => {
      const res = await apiResetPassword(newPassword);
      localStorage.setItem("mimir-token", res.token);
      setToken(res.token);
      // Re-fetch profile after password reset
      const profile = await getMe();
      setUser(profile);
    },
    [],
  );

  const refreshUser = useCallback(async () => {
    if (!token) return;
    try {
      const profile = await getMe();
      setUser(profile);
    } catch {
      // Ignored
    }
  }, [token]);

  return (
    <AuthContext.Provider
      value={{
        user,
        token,
        isLoading,
        isAuthenticated: !!token && !!user,
        login,
        logout,
        resetPassword,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used within AuthProvider");
  return ctx;
}