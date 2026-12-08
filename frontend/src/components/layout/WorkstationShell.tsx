import React from "react";
import {
  Bot,
  Briefcase,
  Cpu,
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
import goldJusticeShieldImg from "../../assets/images/gold-justice-shield.png";
import courthouseBackdropImg from "../../assets/images/courthouse-backdrop.jpg";
import { Button } from "../ui";
import { cn } from "../../lib/cn";
import type { SystemReadiness, UserSummary } from "../../types/auth";

export type AppRouteKey =
  | "io-command-centre"
  | "io-cases"
  | "io-case-detail"
  | "io-assign-folder"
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
    label: "Cases",
    icon: <Briefcase className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "io-evidence",
    label: "Evidence",
    icon: <FolderSearch className="h-4 w-4" aria-hidden="true" />,
    badge: "M4",
  },
  {
    key: "io-ai-assistant",
    label: "Intelligence",
    icon: <Bot className="h-4 w-4" aria-hidden="true" />,
    badge: "M5–6",
  },
  {
    key: "io-reports",
    label: "Reports",
    icon: <FileText className="h-4 w-4" aria-hidden="true" />,
    badge: "M7",
  },
  {
    key: "io-create-case",
    label: "New Case",
    icon: <Settings className="h-4 w-4" aria-hidden="true" />,
    badge: "M3",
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
    label: "Users",
    icon: <Users className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "admin-audit",
    label: "Audit Logs",
    icon: <ScrollText className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "admin-anonymisation",
    label: "Anonymisation",
    icon: <Shield className="h-4 w-4" aria-hidden="true" />,
    badge: "M7",
  },
  {
    key: "admin-models",
    label: "AI Status",
    icon: <Cpu className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "admin-config",
    label: "System Settings",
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

  const nowLabel = new Date().toLocaleString("en-IN", {
    weekday: "short",
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });

  return (
    <div className="h-screen overflow-hidden bg-ivory text-obsidian flex">
      {/* Dark Obsidian Left Sidebar matching approved CyberSleuth AI mockup */}
      <aside className="w-60 h-full shrink-0 bg-obsidian text-ivory border-r border-stone/20 flex flex-col justify-between">
        <div>
          {/* Brand Lockup with Gold Justice Shield */}
          <div className="px-5 py-5 border-b border-stone/15 flex items-center gap-3">
            <img
              src={goldJusticeShieldImg}
              alt="CyberSleuth AI Shield"
              className="h-9 w-auto object-contain shrink-0"
            />
            <div className="leading-tight">
              <span className="block font-sans text-lg font-bold tracking-tight text-ivory">
                CyberSleuth <span className="text-champagne">AI</span>
              </span>
              <span className="block text-[10px] font-mono uppercase tracking-wider text-champagne">
                {isAdmin ? "Admin Console" : "Investigation Unit"}
              </span>
            </div>
          </div>

          {/* Role-Scoped Navigation Menu */}
          <nav
            aria-label="Primary Workstation Navigation"
            className="px-3 py-4 space-y-1"
          >
            {navItems.map((item) => {
              const isActive =
                item.key === activeRoute ||
                (item.key === "io-cases" &&
                  (activeRoute === "io-case-detail" ||
                    activeRoute === "io-assign-folder" ||
                    activeRoute === "io-create-case"));
              return (
                <button
                  key={item.key}
                  type="button"
                  onClick={() => onNavigate(item.key)}
                  aria-current={isActive ? "page" : undefined}
                  className={cn(
                    "w-full flex items-center justify-between px-3.5 py-2.5 text-[13px] rounded-md transition-all duration-150 text-left",
                    isActive
                      ? "bg-gradient-to-r from-[#6D2323] to-[#561B1B] text-ivory font-medium border-l-2 border-champagne shadow-sm"
                      : "text-stone hover:text-ivory hover:bg-graphite/75",
                  )}
                >
                  <span className="flex items-center gap-3">
                    <span className={isActive ? "text-ivory" : "text-stone"}>
                      {item.icon}
                    </span>
                    <span>{item.label}</span>
                  </span>
                  {item.badge && (
                    <span className="font-mono text-[10px] px-1.5 py-0.5 bg-graphite/90 border border-stone/25 text-stone rounded-sm">
                      {item.badge}
                    </span>
                  )}
                </button>
              );
            })}
          </nav>
        </div>

        {/* Bottom Operator Identity + Lock / Sign Out */}
        <div className="p-4 border-t border-stone/15 space-y-3 bg-graphite/40">
          <div className="flex items-center gap-2.5">
            <div className="h-9 w-9 rounded-full bg-graphite border border-champagne/60 flex items-center justify-center text-xs font-semibold text-champagne shrink-0">
              {user.full_name
                .split(" ")
                .map((p) => p[0])
                .join("")
                .slice(0, 2)
                .toUpperCase()}
            </div>
            <div className="min-w-0">
              <p className="text-xs font-semibold text-ivory truncate">
                {user.full_name}
              </p>
              <p className="text-[11px] text-stone truncate">
                {isAdmin ? "Police Administrator" : "Investigating Officer"}
              </p>
            </div>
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

      {/* Main Warm Ivory Canvas with Subtle Courthouse Watermark */}
      <div className="relative flex-1 min-w-0 flex flex-col bg-ivory overflow-hidden">
        <img
          src={courthouseBackdropImg}
          alt=""
          aria-hidden="true"
          className="pointer-events-none select-none absolute top-0 right-0 h-full w-[58%] object-cover object-right opacity-75"
        />
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              "linear-gradient(90deg, rgba(245,241,232,0.96) 0%, rgba(245,241,232,0.82) 62%, rgba(245,241,232,0.48) 100%)",
          }}
        />

        {/* Subtle Top Utility Strip */}
        <header className="relative z-10 h-12 px-8 flex items-center justify-end gap-4 text-[11px] font-mono text-obsidian/70 border-b border-stone/25">
          <span>{nowLabel}</span>
          <span className="inline-flex items-center gap-1.5 text-obsidian font-medium">
            <span
              aria-hidden="true"
              className="h-2 w-2 rounded-full bg-champagne"
            />
            Online (Local)
          </span>
          <span className="hidden sm:inline text-obsidian/65">
            DB: {readiness?.database_status ?? "checking"}
          </span>
          <span className="hidden md:inline text-obsidian/65">
            Lock: {readiness?.inactivity_timeout_minutes ?? 30}m
          </span>
        </header>

        <main className="relative z-10 flex-1 px-8 py-6 overflow-y-auto">
          {children}
        </main>
      </div>
    </div>
  );
};
