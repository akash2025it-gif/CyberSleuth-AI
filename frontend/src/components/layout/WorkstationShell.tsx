import React, { useState } from "react";
import {
  Bot,
  Briefcase,
  Cpu,
  Database,
  FileText,
  FolderSearch,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  ScrollText,
  Settings,
  ShieldCheck,
  Users,
  X,
} from "lucide-react";
import goldJusticeShieldImg from "../../assets/images/gold-justice-shield.png";
import { Button } from "../ui";
import { cn } from "../../lib/cn";
import { isBrowserWebMode } from "../../lib/runtime";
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
  code: string;
  label: string;
  icon: React.ReactNode;
  badge?: string;
}

const IO_NAV_ITEMS: NavItem[] = [
  {
    key: "io-command-centre",
    code: "01",
    label: "Command Centre",
    icon: <LayoutDashboard className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "io-cases",
    code: "02",
    label: "Case Dossiers",
    icon: <Briefcase className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "io-evidence",
    code: "03",
    label: "Evidence Vault",
    icon: <FolderSearch className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "io-ai-assistant",
    code: "04",
    label: "Intelligence",
    icon: <Bot className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "io-reports",
    code: "05",
    label: "Reports",
    icon: <FileText className="h-4 w-4" aria-hidden="true" />,
  },
];

const ADMIN_NAV_ITEMS: NavItem[] = [
  {
    key: "admin-dashboard",
    code: "01",
    label: "Admin Dashboard",
    icon: <LayoutDashboard className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "admin-users",
    code: "02",
    label: "Officers & Users",
    icon: <Users className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "admin-audit",
    code: "03",
    label: "Audit Chain",
    icon: <ScrollText className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "admin-models",
    code: "04",
    label: "AI Runtime",
    icon: <Cpu className="h-4 w-4" aria-hidden="true" />,
  },
  {
    key: "admin-config",
    code: "05",
    label: "System Health",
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
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const isAdmin = user.role === "administrator";
  const isJudgeDemo = user.username.startsWith("judge_demo_");
  const navItems = isAdmin ? ADMIN_NAV_ITEMS : IO_NAV_ITEMS;

  const nowLabel = new Date().toLocaleString("en-IN", {
    day: "2-digit",
    month: "short",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
    hour12: false,
  });

  const handleNavClick = (key: AppRouteKey) => {
    setMobileNavOpen(false);
    onNavigate(key);
  };

  const sidebarContent = (
    <div className="h-full flex flex-col justify-between bg-obsidian text-ivory">
      <div>
        {/* Brand Lockup */}
        <div className="px-5 py-4 border-b border-stone/15 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <img
              src={goldJusticeShieldImg}
              alt="CyberSleuth AI Shield"
              className="h-8 w-auto object-contain shrink-0"
            />
            <div className="leading-tight min-w-0">
              <span className="block font-sans text-base font-bold tracking-tight text-ivory truncate">
                CyberSleuth <span className="text-champagne">AI</span>
              </span>
              <span className="block text-[9.5px] font-mono uppercase tracking-[0.16em] text-stone">
                {isAdmin ? "Admin Governance" : "Forensic Desk"}
              </span>
            </div>
          </div>

          <button
            type="button"
            aria-label="Close navigation"
            onClick={() => setMobileNavOpen(false)}
            className="lg:hidden p-1.5 text-stone hover:text-ivory rounded-sm"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {/* Unit Classification Banner */}
        <div className="px-5 py-2.5 border-b border-stone/10 bg-graphite/40 flex items-center justify-between text-[10px] font-mono uppercase tracking-wider">
          <span className="text-champagne">
            {isJudgeDemo ? "Synthetic Sandbox" : isAdmin ? "Admin Tier" : "IO Clearance"}
          </span>
          <span className="text-stone/70">
            {isBrowserWebMode() ? "WEB" : "LOCAL"}
          </span>
        </div>

        {/* Role-Scoped Forensic Rail */}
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
                onClick={() => handleNavClick(item.key)}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "w-full flex items-center justify-between px-3 py-2.5 text-[13px] rounded-sm transition-colors duration-150 text-left group",
                  isActive
                    ? "bg-burgundy/90 text-ivory font-medium border-l-2 border-champagne"
                    : "text-stone hover:text-ivory hover:bg-graphite/70 border-l-2 border-transparent",
                )}
              >
                <span className="flex items-center gap-2.5 min-w-0">
                  <span
                    className={cn(
                      "font-mono text-[10px] w-4 shrink-0",
                      isActive ? "text-champagne" : "text-stone/50 group-hover:text-stone",
                    )}
                  >
                    {item.code}
                  </span>
                  <span className={isActive ? "text-ivory" : "text-stone group-hover:text-ivory"}>
                    {item.icon}
                  </span>
                  <span className="truncate">{item.label}</span>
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
      <div className="p-4 border-t border-stone/15 space-y-3 bg-graphite/35">
        <div className="flex items-center gap-2.5">
          <div className="h-9 w-9 rounded-sm bg-graphite border border-champagne/50 flex items-center justify-center text-xs font-mono font-semibold text-champagne shrink-0">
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
            <p className="text-[10.5px] font-mono text-stone truncate">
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
    </div>
  );

  return (
    <div className="h-screen overflow-hidden bg-ivory text-obsidian flex">
      {/* Desktop Left Forensic Rail */}
      <aside className="hidden lg:block w-60 h-full shrink-0 border-r border-stone/20">
        {sidebarContent}
      </aside>

      {/* Mobile Slide-Over Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 lg:hidden flex">
          <div
            className="fixed inset-0 bg-obsidian/70 backdrop-blur-[1px]"
            onClick={() => setMobileNavOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 max-w-[82vw] h-full border-r border-stone/25 shadow-elevated">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Warm Ivory Forensic Dossier Canvas */}
      <div className="relative flex-1 min-w-0 flex flex-col bg-ivory overflow-hidden">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 cs-forensic-grid opacity-60"
        />

        {/* Top Context & Telemetry Ribbon */}
        <header className="relative z-10 h-12 px-4 sm:px-6 lg:px-8 bg-paper/90 border-b border-stone/30 flex items-center justify-between gap-3 text-[11px] font-mono text-obsidian/75">
          <div className="flex items-center gap-3 min-w-0">
            <button
              type="button"
              aria-label="Open navigation menu"
              onClick={() => setMobileNavOpen(true)}
              className="lg:hidden p-1.5 rounded-sm border border-stone/40 bg-white text-obsidian hover:border-obsidian"
            >
              <Menu className="h-4 w-4" aria-hidden="true" />
            </button>
            <span className="inline-flex items-center gap-1.5 text-obsidian font-semibold truncate">
              <ShieldCheck className="h-3.5 w-3.5 text-burgundy shrink-0" aria-hidden="true" />
              <span className="truncate">
                {isJudgeDemo ? "JUDGE SANDBOX // SYNTHETIC DATA" : "INVESTIGATION WORKSTATION"}
              </span>
            </span>
          </div>

          <div className="flex items-center gap-3 sm:gap-4 shrink-0">
            <span className="hidden md:inline text-obsidian/60">{nowLabel}</span>
            <span className="inline-flex items-center gap-1.5 text-obsidian">
              <Database className="h-3 w-3 text-champagne-ink" aria-hidden="true" />
              <span>DB: {readiness?.database_status ?? "checking"}</span>
            </span>
            <span className="hidden sm:inline-flex items-center gap-1.5 text-obsidian/70">
              <span
                aria-hidden="true"
                className="h-2 w-2 rounded-full bg-champagne"
              />
              {isBrowserWebMode() ? "HTTPS Session" : "Local Mode"}
            </span>
            <span className="hidden lg:inline text-obsidian/60">
              Lock: {readiness?.inactivity_timeout_minutes ?? 30}m
            </span>
          </div>
        </header>

        <main className="relative z-10 flex-1 px-4 sm:px-6 lg:px-8 py-5 sm:py-6 overflow-y-auto">
          {children}
        </main>
      </div>
    </div>
  );
};
