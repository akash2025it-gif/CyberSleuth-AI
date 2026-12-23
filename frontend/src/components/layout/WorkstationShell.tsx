import React, { useState } from "react";
import {
  Bell,
  Bot,
  Briefcase,
  ChevronRight,
  Clock,
  Cpu,
  Database,
  FileText,
  FolderSearch,
  GitFork,
  LayoutDashboard,
  Lock,
  LogOut,
  Menu,
  Plus,
  ScrollText,
  Search,
  Settings,
  ShieldCheck,
  Users,
  X,
} from "lucide-react";
import cybersleuthShieldImg from "../../assets/images/cybersleuth-shield.jpg";
import { Button } from "../ui";
import { cn } from "../../lib/cn";
import { isBrowserWebMode } from "../../lib/runtime";
import type { SystemReadiness, UserSummary } from "../../types/auth";
import type { IntelligenceTab } from "../intelligence/IntelligenceWorkspaceView";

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
  id: string;
  key: AppRouteKey;
  intelligenceTab?: IntelligenceTab;
  label: string;
  icon: React.ReactNode;
  hasChevron?: boolean;
}

const IO_NAV_ITEMS: NavItem[] = [
  {
    id: "nav-dashboard",
    key: "io-command-centre",
    label: "Command Centre",
    icon: <LayoutDashboard className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "nav-cases",
    key: "io-cases",
    label: "Investigations",
    icon: <Briefcase className="h-4 w-4" aria-hidden="true" />,
    hasChevron: true,
  },
  {
    id: "nav-evidence",
    key: "io-evidence",
    label: "Evidence Repository",
    icon: <FolderSearch className="h-4 w-4" aria-hidden="true" />,
    hasChevron: true,
  },
  {
    id: "nav-leads",
    key: "io-ai-assistant",
    intelligenceTab: "leads",
    label: "Investigation Leads",
    icon: <ShieldCheck className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "nav-analysis",
    key: "io-ai-assistant",
    intelligenceTab: "analysis",
    label: "Intelligence Analysis",
    icon: <Cpu className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "nav-graph",
    key: "io-ai-assistant",
    intelligenceTab: "graph",
    label: "Relationship Graph",
    icon: <GitFork className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "nav-timeline",
    key: "io-ai-assistant",
    intelligenceTab: "timeline",
    label: "Case Timeline",
    icon: <Clock className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "nav-copilot",
    key: "io-ai-assistant",
    intelligenceTab: "chat",
    label: "AI Assistant",
    icon: <Bot className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "nav-reports",
    key: "io-reports",
    label: "Document Centre",
    icon: <FileText className="h-4 w-4" aria-hidden="true" />,
  },
];

const ADMIN_NAV_ITEMS: NavItem[] = [
  {
    id: "nav-admin-dashboard",
    key: "admin-dashboard",
    label: "Admin Console",
    icon: <LayoutDashboard className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "nav-admin-users",
    key: "admin-users",
    label: "Officers & Users",
    icon: <Users className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "nav-admin-audit",
    key: "admin-audit",
    label: "Audit Trail",
    icon: <ScrollText className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "nav-admin-models",
    key: "admin-models",
    label: "AI Runtime",
    icon: <Cpu className="h-4 w-4" aria-hidden="true" />,
  },
  {
    id: "nav-admin-config",
    key: "admin-config",
    label: "System Health",
    icon: <Settings className="h-4 w-4" aria-hidden="true" />,
  },
];

interface WorkstationShellProps {
  user: UserSummary;
  activeRoute: AppRouteKey;
  activeIntelligenceTab?: IntelligenceTab;
  readiness: SystemReadiness | null;
  alertCount?: number;
  onNavigate: (route: AppRouteKey) => void;
  onOpenIntelligenceTab?: (tab: IntelligenceTab) => void;
  onNewInvestigation?: () => void;
  onGlobalSearch?: (query: string) => void;
  onLockSession: () => void;
  onSignOut: () => void;
  children: React.ReactNode;
}

export const WorkstationShell: React.FC<WorkstationShellProps> = ({
  user,
  activeRoute,
  activeIntelligenceTab = "analysis",
  readiness,
  alertCount = 0,
  onNavigate,
  onOpenIntelligenceTab,
  onNewInvestigation,
  onGlobalSearch,
  onLockSession,
  onSignOut,
  children,
}) => {
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [searchText, setSearchText] = useState("");
  const isAdmin = user.role === "administrator";
  const isJudgeDemo =
    user.username === "judge@cybersleuth.ai" ||
    user.username.startsWith("judge_demo_");
  const navItems = isAdmin ? ADMIN_NAV_ITEMS : IO_NAV_ITEMS;

  const handleNavClick = (item: NavItem) => {
    setMobileNavOpen(false);
    if (item.intelligenceTab && onOpenIntelligenceTab) {
      onOpenIntelligenceTab(item.intelligenceTab);
    } else {
      onNavigate(item.key);
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const q = searchText.trim();
    if (!q) return;
    if (onGlobalSearch) {
      onGlobalSearch(q);
    } else {
      onNavigate(isAdmin ? "admin-audit" : "io-cases");
    }
  };

  const sidebarContent = (
    <div className="h-full flex flex-col justify-between bg-navy-950 text-slate-100">
      <div>
        {/* Brand Lockup */}
        <div className="px-5 py-4 border-b border-slate-800/80 flex items-center justify-between gap-3">
          <div className="flex items-center gap-3 min-w-0">
            <div className="h-9 w-9 rounded-lg overflow-hidden border border-forensic-cyan/40 shadow-cyanGlow bg-navy-900 shrink-0">
              <img
                src={cybersleuthShieldImg}
                alt="CyberSleuth AI Shield"
                className="h-full w-full object-cover"
              />
            </div>
            <div className="leading-tight min-w-0">
              <span className="block font-sans text-base font-bold tracking-tight text-white truncate">
                CyberSleuth <span className="text-forensic-cyan">AI</span>
              </span>
              <span className="block text-[9.5px] font-mono uppercase tracking-[0.14em] text-slate-400">
                {isAdmin ? "Admin Governance" : "Cyber Forensics"}
              </span>
            </div>
          </div>

          <button
            type="button"
            aria-label="Close navigation"
            onClick={() => setMobileNavOpen(false)}
            className="xl:hidden min-h-[44px] min-w-[44px] flex items-center justify-center text-slate-400 hover:text-white rounded-md"
          >
            <X className="h-4 w-4" aria-hidden="true" />
          </button>
        </div>

        {/* Unit Classification Banner */}
        <div className="px-5 py-2 border-b border-slate-800/60 bg-navy-900/60 flex items-center justify-between text-[10px] font-mono uppercase tracking-wider">
          <span className="text-forensic-cyan">
            {isJudgeDemo
              ? "Synthetic Sandbox"
              : isAdmin
                ? "Admin Tier"
                : "IO Clearance"}
          </span>
          <span className="text-slate-500">
            {isBrowserWebMode() ? "WEB" : "LOCAL"}
          </span>
        </div>

        {/* Role-Scoped Forensic Rail */}
        <nav
          aria-label="Primary Workstation Navigation"
          className="px-3 py-4 space-y-1"
        >
          {navItems.map((item) => {
            const isCasesChild =
              item.key === "io-cases" &&
              (activeRoute === "io-case-detail" ||
                activeRoute === "io-assign-folder" ||
                activeRoute === "io-create-case");

            const isActive = item.intelligenceTab
              ? activeRoute === "io-ai-assistant" &&
                activeIntelligenceTab === item.intelligenceTab
              : item.key === activeRoute || isCasesChild;

            return (
              <button
                key={item.id}
                type="button"
                onClick={() => handleNavClick(item)}
                aria-current={isActive ? "page" : undefined}
                className={cn(
                  "w-full flex items-center justify-between px-3 py-2.5 text-[13px] rounded-md transition-all duration-150 text-left group focus:outline-none focus-visible:ring-2 focus-visible:ring-forensic-cyan",
                  isActive
                    ? "bg-forensic-blue text-white font-semibold shadow-glow"
                    : "text-slate-400 hover:text-slate-100 hover:bg-navy-800/80",
                )}
              >
                <span className="flex items-center gap-3 min-w-0">
                  <span
                    className={cn(
                      "shrink-0 transition-colors",
                      isActive
                        ? "text-white"
                        : "text-slate-400 group-hover:text-forensic-cyan",
                    )}
                  >
                    {item.icon}
                  </span>
                  <span className="truncate">{item.label}</span>
                </span>
                {item.hasChevron && (
                  <ChevronRight
                    className={cn(
                      "h-3.5 w-3.5 shrink-0",
                      isActive ? "text-white/80" : "text-slate-600",
                    )}
                    aria-hidden="true"
                  />
                )}
              </button>
            );
          })}
        </nav>
      </div>

      {/* Bottom Operator Identity + Lock / Sign Out */}
      <div className="p-4 border-t border-slate-800/80 space-y-3 bg-navy-900/50">
        <div className="flex items-center gap-3">
          <div className="h-9 w-9 rounded-full bg-forensic-blue/20 border border-forensic-cyan/50 flex items-center justify-center text-xs font-mono font-bold text-forensic-cyan shrink-0">
            {user.full_name
              .split(" ")
              .map((p) => p[0])
              .join("")
              .slice(0, 2)
              .toUpperCase()}
          </div>
          <div className="min-w-0">
            <p className="text-xs font-semibold text-white truncate">
              {user.full_name}
            </p>
            <p className="text-[10.5px] font-mono text-slate-400 truncate">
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
    <div className="h-screen overflow-hidden bg-navy-900 text-slate-100 flex">
      {/* Desktop Left Forensic Rail */}
      <aside className="hidden xl:block w-60 h-full shrink-0 border-r border-slate-800/80">
        {sidebarContent}
      </aside>

      {/* Mobile / Tablet Slide-Over Drawer */}
      {mobileNavOpen && (
        <div className="fixed inset-0 z-50 xl:hidden flex">
          <div
            className="fixed inset-0 bg-navy-950/80 backdrop-blur-sm"
            onClick={() => setMobileNavOpen(false)}
            aria-hidden="true"
          />
          <aside className="relative z-10 w-64 max-w-[82vw] h-full border-r border-slate-800 shadow-elevated">
            {sidebarContent}
          </aside>
        </div>
      )}

      {/* Main Deep Midnight Navy Investigation Canvas */}
      <div className="relative flex-1 min-w-0 flex flex-col bg-navy-900 overflow-hidden">
        <div
          aria-hidden="true"
          className="pointer-events-none absolute inset-0 cs-forensic-grid opacity-45"
        />

        {/* Top Command Bar */}
        <header className="relative z-10 h-14 px-4 sm:px-6 lg:px-8 bg-navy-950/75 backdrop-blur-md border-b border-slate-800/80 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3 flex-1 min-w-0 max-w-xl">
            <button
              type="button"
              aria-label="Open navigation menu"
              onClick={() => setMobileNavOpen(true)}
              className="xl:hidden min-h-[44px] min-w-[44px] flex items-center justify-center rounded-md border border-slate-700 bg-navy-800 text-slate-200 hover:border-forensic-cyan"
            >
              <Menu className="h-4 w-4" aria-hidden="true" />
            </button>

            <form
              onSubmit={handleSearchSubmit}
              className="relative flex-1 max-w-md hidden sm:block"
            >
              <Search
                className="pointer-events-none absolute left-3 top-1/2 -translate-y-1/2 h-3.5 w-3.5 text-slate-400"
                aria-hidden="true"
              />
              <input
                type="search"
                aria-label="Search cases, entities, or evidence"
                placeholder="Search cases, entities, or evidence..."
                value={searchText}
                onChange={(e) => setSearchText(e.target.value)}
                className="w-full h-9 pl-9 pr-3 rounded-md bg-navy-800/90 border border-slate-700/70 text-xs text-slate-100 placeholder:text-slate-500 focus:border-forensic-cyan focus:outline-none transition-colors"
              />
            </form>
          </div>

          <div className="flex items-center gap-3 shrink-0">
            <span className="hidden xl:inline-flex items-center gap-1.5 text-[11px] font-mono text-slate-400 px-2.5 py-1 rounded-md bg-navy-800/70 border border-slate-700/60">
              <Database
                className="h-3 w-3 text-forensic-cyan"
                aria-hidden="true"
              />
              <span>DB: {readiness?.database_status ?? "checking"}</span>
            </span>

            <span className="hidden md:inline-flex items-center gap-1.5 text-[11px] font-mono text-slate-300">
              <ShieldCheck
                className="h-3.5 w-3.5 text-forensic-cyan"
                aria-hidden="true"
              />
              <span>
                {isJudgeDemo ? "SYNTHETIC DEMO" : "VERIFIED SESSION"}
              </span>
            </span>

            {!isAdmin && (
              <button
                type="button"
                aria-label="Pending verification alerts"
                onClick={() =>
                  onOpenIntelligenceTab
                    ? onOpenIntelligenceTab("analysis")
                    : onNavigate("io-command-centre")
                }
                className="relative p-2 rounded-md bg-navy-800/90 border border-slate-700/70 text-slate-300 hover:text-white hover:border-forensic-cyan/60 transition-colors"
              >
                <Bell className="h-4 w-4" aria-hidden="true" />
                {alertCount > 0 && (
                  <span className="absolute -top-1 -right-1 h-4 min-w-[16px] px-1 rounded-full bg-amber-500 text-navy-950 text-[10px] font-bold flex items-center justify-center">
                    {alertCount}
                  </span>
                )}
              </button>
            )}

            {!isAdmin && onNewInvestigation && (
              <Button
                variant="primary"
                size="sm"
                leftIcon={<Plus className="h-3.5 w-3.5" aria-hidden="true" />}
                onClick={onNewInvestigation}
              >
                New Investigation
              </Button>
            )}
          </div>
        </header>

        <main className="relative z-10 flex-1 px-4 sm:px-6 lg:px-8 py-6 overflow-y-auto">
          {children}
        </main>
      </div>
    </div>
  );
};
