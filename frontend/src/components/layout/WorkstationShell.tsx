import React from "react";
import {
  Activity,
  Bot,
  Briefcase,
  Database,
  FilePlus2,
  FileText,
  FolderSearch,
  LayoutDashboard,
  Lock,
  LogOut,
  ScrollText,
  Settings,
  Shield,
  Users,
} from "lucide-react";
import { BrandMark } from "./BrandMark";
import { Badge, Button, StatusPill } from "../ui";
import { cn } from "../../lib/cn";
import type { SystemReadiness, UserSummary } from "../../types/auth";

export type AppRouteKey =
  | "io-command-centre"
  | "io-cases"
  | "io-create-case"
  | "io-evidence"
  | "io-ai-assistant"
  | "io-reports"
  | "admin-dashboard"
  | "admin-users"
  | "admin-audit"
  | "admin-anonymisation"
  | "admin-models"
  | "admin-config";

interface NavItem {
  key: AppRouteKey;
  label: string;
  icon: React.ReactNode;
  badge?: string;
}

const IO_NAV_ITEMS: NavItem[] = [
  {
    key: "io-command-centre",
    label: "Command Centre",
    icon: <LayoutDashboard className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "io-cases",
    label: "My Cases",
    icon: <Briefcase className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "io-create-case",
    label: "Create Case",
    icon: <FilePlus2 className="h-4 w-4" aria-hidden="true" />,
    badge: "M3",
  },
  {
    key: "io-evidence",
    label: "Evidence & Graph",
    icon: <FolderSearch className="h-4 w-4" aria-hidden="true" />,
    badge: "M4–5",
  },
  {
    key: "io-ai-assistant",
    label: "AI Assistant",
    icon: <Bot className="h-4 w-4" aria-hidden="true" />,
    badge: "M6",
  },
  {
    key: "io-reports",
    label: "Reports & Drafts",
    icon: <FileText className="h-4 w-4" aria-hidden="true" />,
    badge: "M7",
  },
];

const ADMIN_NAV_ITEMS: NavItem[] = [
  {
    key: "admin-dashboard",
    label: "Admin Dashboard",
    icon: <LayoutDashboard className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "admin-users",
    label: "User Management",
    icon: <Users className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "admin-audit",
    label: "Audit Log Viewer",
    icon: <ScrollText className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "admin-anonymisation",
    label: "Data Anonymisation",
    icon: <Shield className="h-4 w-4" aria-hidden="true" />,
    badge: "M7",
  },
  {
    key: "admin-models",
    label: "Local AI Models",
    icon: <Bot className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "admin-config",
    label: "System Health & Config",
    icon: <Settings className="h-4 w-4" aria-hidden="true" />,
  },
];

interface WorkstationShellProps {
  user: UserSummary;
  activeRoute: AppRouteKey;
  readiness: SystemReadiness | null;
  onNavigate: (route: AppRouteKey) => void;
  onLockSession: () => void;
  onSignOut: () => void;
  children: React.ReactNode;
}

export const WorkstationShell: React.FC<WorkstationShellProps> = ({
  user,
  activeRoute,
  readiness,
  onNavigate,
  onLockSession,
  onSignOut,
  children,
}) => {
  const isAdmin = user.role === "administrator";
  const navItems = isAdmin ? ADMIN_NAV_ITEMS : IO_NAV_ITEMS;
  const currentNav = navItems.find((item) => item.key === activeRoute);

  const dbState: "ok" | "warning" | "critical" =
    readiness?.database_status === "connected"
      ? "ok"
      : readiness?.database_status === "not_configured"
        ? "warning"
        : "critical";

  return (
    <div className="h-screen overflow-hidden bg-obsidian text-ivory flex">
      {/* Fixed Left Forensic Navigation Rail */}
      <aside className="w-64 h-full shrink-0 bg-graphite border-r border-stone/20 flex flex-col justify-between overflow-y-auto">
        <div>
          <div className="px-5 py-4 border-b border-stone/15">
            <BrandMark
              size={30}
              subtitle={isAdmin ? "Administration Console" : "Investigation Unit"}
            />
          </div>

          <div className="px-4 py-4">
            <p className="px-2 pb-2 text-[10px] font-mono uppercase tracking-[0.18em] text-stone">
              {isAdmin ? "Administrator Workspace" : "Investigating Officer"}
            </p>
            <nav aria-label="Primary Workstation Navigation" className="space-y-1">
              {navItems.map((item) => {
                const isActive = item.key === activeRoute;
                return (
                  <button
                    key={item.key}
                    type="button"
                    onClick={() => onNavigate(item.key)}
                    aria-current={isActive ? "page" : undefined}
                    className={cn(
                      "w-full flex items-center justify-between px-3 py-2.5 text-xs rounded-sm border-l-2 transition-colors duration-150 text-left",
                      isActive
                        ? "bg-obsidian border-champagne text-ivory font-medium"
                        : "border-transparent text-stone hover:text-ivory hover:bg-obsidian/45",
                    )}
                  >
                    <span className="flex items-center gap-2.5">
                      <span className={isActive ? "text-champagne" : "text-stone"}>
                        {item.icon}
                      </span>
                      <span>{item.label}</span>
                    </span>
                    {item.badge && (
                      <span className="font-mono text-[10px] px-1.5 py-0.5 bg-obsidian/80 border border-stone/25 text-stone rounded-sm">
                        {item.badge}
                      </span>
                    )}
                  </button>
                );
              })}
            </nav>
          </div>
        </div>

        {/* Bottom Operator Identity & Session Controls */}
        <div className="p-4 border-t border-stone/15 space-y-3 bg-obsidian/35">
          <div className="space-y-1">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold text-ivory truncate">
                {user.full_name}
              </span>
              <Badge tone="accent" mono>
                {isAdmin ? "ADMIN" : "IO"}
              </Badge>
            </div>
            <p className="text-[11px] font-mono text-stone truncate">
              @{user.username}
              {user.badge_number ? ` • ${user.badge_number}` : ""}
            </p>
          </div>
          <div className="grid grid-cols-2 gap-2">
            <Button
              variant="secondary"
              size="sm"
              leftIcon={<Lock className="h-3 w-3" aria-hidden="true" />}
              onClick={onLockSession}
            >
              Lock
            </Button>
            <Button
              variant="ghost"
              size="sm"
              leftIcon={<LogOut className="h-3 w-3" aria-hidden="true" />}
              onClick={onSignOut}
            >
              Sign Out
            </Button>
          </div>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 min-w-0 flex flex-col">
        <header className="h-14 border-b border-stone/20 bg-graphite/70 px-6 flex items-center justify-between gap-4">
          <div className="flex items-center gap-2.5 min-w-0">
            <Activity className="h-4 w-4 text-champagne shrink-0" aria-hidden="true" />
            <span className="text-xs font-mono uppercase tracking-wider text-stone">
              {isAdmin ? "Admin" : "IO"}
            </span>
            <span className="text-stone/50">/</span>
            <span className="text-sm font-semibold text-ivory truncate">
              {currentNav?.label ?? "Workstation"}
            </span>
          </div>

          <div className="flex items-center gap-2">
            <StatusPill
              label="Mode"
              value={readiness?.offline_mode ? "Offline" : "Local"}
              state="ok"
            />
            <StatusPill
              label="DB"
              value={readiness?.database_status ?? "checking"}
              state={readiness ? dbState : "warning"}
            />
            <StatusPill
              label="Local AI"
              value={
                readiness?.model_status === "available"
                  ? "Ready"
                  : "Not Installed"
              }
              state={readiness?.model_status === "available" ? "ok" : "warning"}
            />
            <span className="hidden xl:inline-flex items-center gap-1.5 text-[11px] font-mono text-stone pl-2 border-l border-stone/20">
              <Database className="h-3 w-3 text-champagne" aria-hidden="true" />
              Lock: {readiness?.inactivity_timeout_minutes ?? 30}m
            </span>
          </div>
        </header>

        <main className="flex-1 p-6 lg:p-8 overflow-y-auto">{children}</main>
      </div>
    </div>
  );
};
