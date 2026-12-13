import type { ReactNode } from "react";
import type { Role } from "./auth/auth-context";
import { ChangeScreen } from "./screens/change-screen";
import { ConversationScreen } from "./screens/conversation-screen";
import { DashboardScreen } from "./screens/dashboard-screen";
import { HomeScreen } from "./screens/home-screen";
import { NewChangeScreen } from "./screens/new-change-screen";
import { NewClientScreen } from "./screens/new-client-screen";
import { NewJobScreen } from "./screens/new-job-screen";
import { OrganizationScreen } from "./screens/organization-screen";
import { PersonScreen } from "./screens/person-screen";
import { ProfileScreen } from "./screens/profile-screen";
import { QuestionScreen } from "./screens/question-screen";
import { SignOffScreen } from "./screens/sign-off-screen";
import { SystemsScreen } from "./screens/systems-screen";

/**
 * Every screen of the signed-in app, in one table. One route, one file in `screens/`.
 *
 *   Profile  ◄── tab bar ──►  Home (mic + your tasks)  ◄── tab bar ──►  Dashboard  ◄──►  Team
 *                                                                     (admins, supervisors:
 *                                                                      people, clients, jobs)
 *                                   │
 *                 tap a task card ──┼──► /sign-offs/:id   (customer, approver)
 *                                   ├──► /questions/:id   (expert)
 *                                   ├──► /changes/:id     (technician, ops)
 *                                   └──► /jobs/:id/new    (technician, typed instead of spoken)
 *
 * `tab` routes show the bottom tab bar; every other screen is pushed on top with a back button.
 * `roles` limits who may open a screen; anyone else is sent home.
 */
export interface AppRoute {
  path: string;
  screen: ReactNode;
  tab?: { label: string; icon: "profile" | "home" | "dashboard" | "team" };
  roles?: Role[];
}

/** Who runs the organization: admins set up people; supervisors book clients and jobs. */
const ORG_MANAGERS: Role[] = ["admin", "ops"];

const CHANGE_READERS: Role[] = [
  "worker",
  "specialist",
  "approver",
  "ops",
  "admin",
];

export const TABS: AppRoute[] = [
  {
    path: "/profile",
    screen: <ProfileScreen />,
    tab: { label: "Profile", icon: "profile" },
  },
  { path: "/", screen: <HomeScreen />, tab: { label: "Home", icon: "home" } },
  {
    path: "/dashboard",
    screen: <DashboardScreen />,
    tab: { label: "Dashboard", icon: "dashboard" },
  },
  {
    path: "/team",
    screen: <OrganizationScreen />,
    tab: { label: "Team", icon: "team" },
    roles: ORG_MANAGERS,
  },
];

export const ROUTES: AppRoute[] = [
  ...TABS,
  {
    path: "/sign-offs/:approvalId",
    screen: <SignOffScreen />,
    roles: ["customer", "approver"],
  },
  {
    path: "/questions/:caseId",
    screen: <QuestionScreen />,
    roles: ["specialist"],
  },
  {
    path: "/changes/:changeId",
    screen: <ChangeScreen />,
    roles: CHANGE_READERS,
  },
  { path: "/jobs/:jobId/new", screen: <NewChangeScreen />, roles: ["worker"] },
  { path: "/conversations/:sessionId", screen: <ConversationScreen /> },
  { path: "/systems", screen: <SystemsScreen />, roles: ["ops", "admin"] },
  {
    path: "/team/people/new",
    screen: <PersonScreen />,
    roles: ["admin"],
  },
  {
    path: "/team/people/:userId",
    screen: <PersonScreen />,
    roles: ["admin"],
  },
  {
    path: "/team/clients/new",
    screen: <NewClientScreen />,
    roles: ORG_MANAGERS,
  },
  { path: "/team/jobs/new", screen: <NewJobScreen />, roles: ORG_MANAGERS },
];

/** Old addresses from earlier versions of the app, so saved links still land somewhere. */
export const REDIRECTS: Record<string, string> = {
  "/you": "/profile",
  "/activity": "/dashboard",
  "/demo": "/systems",
  "/worker": "/",
  "/worker/jobs/:jobId": "/",
  "/approvals": "/",
  "/specialist": "/",
  "/ops": "/",
};

export function isTabPath(pathname: string): boolean {
  return TABS.some((t) => t.path === pathname);
}
