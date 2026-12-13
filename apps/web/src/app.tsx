import type { ReactNode } from "react";
import { Link, Navigate, Route, Routes } from "react-router";
import { AuthProvider, useCurrentUser, type Role } from "./auth/auth-context";
import { AppShell } from "./components/app-shell";
import { Loading, Screen } from "./components/ui";
import { VoiceProvider } from "./features/voice/voice-context";
import { REDIRECTS, ROUTES } from "./routes";
import { CreateOrganizationScreen } from "./screens/create-organization-screen";
import { SignInScreen } from "./screens/sign-in-screen";

/**
 * Two apps in one: signed out there is only the sign-in screen; signed in there are the
 * screens in `routes.tsx`, inside the shell with the bottom tab bar.
 */
export function App() {
  return (
    <AuthProvider>
      <Gate />
    </AuthProvider>
  );
}

function Gate() {
  const { user, isLoading } = useCurrentUser();
  if (isLoading) {
    return (
      <AppShell>
        <div className="p-6">
          <Loading label="Restoring your session…" />
        </div>
      </AppShell>
    );
  }
  if (!user) {
    return (
      <AppShell>
        <Routes>
          <Route path="/login" element={<SignInScreen />} />
          <Route path="/create" element={<CreateOrganizationScreen />} />
          <Route path="*" element={<Navigate to="/login" replace />} />
        </Routes>
      </AppShell>
    );
  }
  // A new person gets a fresh voice session: switching person always ends the old one.
  return (
    <VoiceProvider key={user.user_id}>
      <AppShell>
        <Routes>
          {ROUTES.map((route) => (
            <Route
              key={route.path}
              path={route.path}
              element={
                <RoleGate roles={route.roles} userRoles={user.roles}>
                  {route.screen}
                </RoleGate>
              }
            />
          ))}
          <Route path="/login" element={<Navigate to="/" replace />} />
          <Route path="/create" element={<Navigate to="/" replace />} />
          {Object.entries(REDIRECTS).map(([from, to]) => (
            <Route
              key={from}
              path={from}
              element={<Navigate to={to} replace />}
            />
          ))}
          <Route path="*" element={<NotFound />} />
        </Routes>
      </AppShell>
    </VoiceProvider>
  );
}

function RoleGate({
  roles,
  userRoles,
  children,
}: {
  roles?: Role[];
  userRoles: Role[];
  children: ReactNode;
}) {
  if (roles && !roles.some((role) => userRoles.includes(role))) {
    return <Navigate to="/" replace />;
  }
  return <>{children}</>;
}

function NotFound() {
  return (
    <Screen back="/" title="Nothing here">
      <p className="text-sm text-ink-soft">
        <Link to="/" className="text-accent underline">
          Back to home
        </Link>
      </p>
    </Screen>
  );
}
