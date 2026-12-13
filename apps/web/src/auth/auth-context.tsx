import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { client, setUnauthorizedListener, unwrapEnvelope } from "../api/client";
import type { components } from "../api/schema";
import { rememberAccount } from "./known-accounts";
import { getAuthToken, setAuthToken } from "./token";

export type User = components["schemas"]["User"];
export type Role = components["schemas"]["Role"];

interface AuthContextValue {
  token: string | null;
  user: User | null;
  isLoading: boolean;
  setSession: (token: string, user: User) => void;
  logout: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [token, setTokenState] = useState<string | null>(() => getAuthToken());
  const [cachedUser, setCachedUser] = useState<User | null>(null);

  const logout = useCallback(() => {
    setAuthToken(null);
    setTokenState(null);
    setCachedUser(null);
    queryClient.clear();
  }, [queryClient]);

  useEffect(() => {
    setUnauthorizedListener(logout);
    return () => setUnauthorizedListener(null);
  }, [logout]);

  const meQuery = useQuery({
    queryKey: ["me", token],
    enabled: Boolean(token),
    retry: false,
    queryFn: async () => {
      const res = await client.GET("/api/v1/me");
      return unwrapEnvelope(res);
    },
  });

  const setSession = useCallback(
    (newToken: string, newUser: User) => {
      // Everything cached belongs to the previous person: never show it to the next one.
      queryClient.clear();
      setAuthToken(newToken);
      setTokenState(newToken);
      setCachedUser(newUser);
      queryClient.setQueryData(["me", newToken], newUser);
      rememberAccount(newUser);
    },
    [queryClient],
  );

  const user = token ? (meQuery.data ?? cachedUser) : null;
  const isLoading = Boolean(token) && !user && meQuery.isPending;

  const value = useMemo<AuthContextValue>(
    () => ({ token, user, isLoading, setSession, logout }),
    [token, user, isLoading, setSession, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useCurrentUser(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useCurrentUser must be used within AuthProvider");
  }
  return ctx;
}
