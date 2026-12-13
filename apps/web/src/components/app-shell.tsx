import type { ReactNode } from "react";
import { NavLink, useLocation } from "react-router";
import { useCurrentUser } from "../auth/auth-context";
import { isTabPath, TABS, type AppRoute } from "../routes";
import { cx, IconDashboard, IconHome, IconTeam, IconUser } from "./ui";

/**
 * The app frame: one phone-width column on a quiet canvas. The tab bar (Profile · Home ·
 * Dashboard, plus Team for admins and supervisors) shows on the tab screens only; every
 * other screen is pushed on top.
 */
export function AppShell({ children }: { children: ReactNode }) {
  const { user } = useCurrentUser();
  const { pathname } = useLocation();
  const showTabs = Boolean(user) && isTabPath(pathname);
  return (
    <div className="mx-auto flex min-h-dvh w-full max-w-[440px] flex-col overflow-x-clip bg-canvas sm:shadow-[0_0_0_1px_rgb(0_0_0/0.04)]">
      <main
        key={showTabs ? pathname : undefined}
        className={cx("flex-1", showTabs && "animate-fade-in pb-24")}
      >
        {children}
      </main>
      {showTabs && <TabBar />}
    </div>
  );
}

function TabBar() {
  const { user } = useCurrentUser();
  const tabs = TABS.filter(
    (t) => !t.roles || t.roles.some((r) => user?.roles.includes(r)),
  );
  return (
    <nav
      aria-label="Main"
      className={cx(
        "fixed bottom-0 left-1/2 z-30 grid w-full max-w-[440px] -translate-x-1/2 border-t border-line bg-canvas/90 pb-[env(safe-area-inset-bottom)] backdrop-blur-md",
        tabs.length === 4 ? "grid-cols-4" : "grid-cols-3",
      )}
    >
      {tabs.map((tab) => (
        <Tab key={tab.path} route={tab} />
      ))}
    </nav>
  );
}

function Tab({ route }: { route: AppRoute }) {
  if (!route.tab) return null;
  const { label, icon } = route.tab;
  return (
    <NavLink
      to={route.path}
      end
      className={({ isActive }) =>
        cx(
          "flex h-14 flex-col items-center justify-center gap-0.5 text-[11px] font-medium transition-colors",
          isActive ? "text-accent" : "text-ink-soft hover:text-ink",
        )
      }
    >
      {icon === "profile" && <IconUser className="size-6" />}
      {icon === "home" && <IconHome className="size-6" />}
      {icon === "dashboard" && <IconDashboard className="size-6" />}
      {icon === "team" && <IconTeam className="size-6" />}
      {label}
    </NavLink>
  );
}
