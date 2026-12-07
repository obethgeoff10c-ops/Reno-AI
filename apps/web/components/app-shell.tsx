"use client";

import Link from "next/link";
import { usePathname, useRouter, useSelectedLayoutSegments } from "next/navigation";
import { ReactNode, useEffect, useLayoutEffect, useState } from "react";
import {
  BarChart3,
  Bell,
  Bot,
  Briefcase,
  Building2,
  Code2,
  CreditCard,
  GitBranch,
  Inbox,
  LayoutDashboard,
  Megaphone,
  Menu,
  Mic,
  PanelLeftClose,
  PanelLeftOpen,
  Plug,
  Settings,
  Shield,
  ShieldCheck,
  Sparkles,
  Store,
  Users,
  Wallet,
  Wand2,
  Workflow,
  X,
} from "lucide-react";
import { api } from "@/lib/api";
import { useLanguage, type I18nKey } from "@/lib/i18n";
import { RenoLanding } from "@/components/reno-landing";
import { RenoLogo, RenoMark } from "@/components/reno-logo";
import { CommandPalette } from "@/components/command-palette";
import { ThemeCustomizer } from "@/components/theme-customizer";
import { UserMenu } from "@/components/user-menu";
import { appShellExtensions } from "@/lib/extensions/app-shell";
import type { User } from "@/types";

const navigation: { href: string; labelKey: I18nKey; icon: typeof LayoutDashboard }[] = [
  { href: "/", labelKey: "nav.home", icon: LayoutDashboard },
  { href: "/agents", labelKey: "nav.agents", icon: Bot },
  { href: "/agents/new", labelKey: "nav.builder", icon: Wand2 },
  { href: "/studio", labelKey: "nav.studio", icon: GitBranch },
  { href: "/workflows", labelKey: "nav.workflows", icon: Workflow },
  { href: "/marketplace", labelKey: "nav.marketplace", icon: Store },
  { href: "/intelligence", labelKey: "nav.intelligence", icon: Sparkles },
  { href: "/trust", labelKey: "nav.trust", icon: ShieldCheck },
  { href: "/integrations", labelKey: "nav.integrations", icon: Plug },
  { href: "/crm", labelKey: "nav.crm", icon: Briefcase },
  { href: "/campaigns", labelKey: "nav.campaigns", icon: Megaphone },
  { href: "/voice-studio", labelKey: "nav.voiceStudio", icon: Mic },
  { href: "/team", labelKey: "nav.team", icon: Shield },
  { href: "/notifications", labelKey: "nav.notifications", icon: Bell },
  { href: "/developer", labelKey: "nav.developer", icon: Code2 },
  { href: "/inbox", labelKey: "nav.inbox", icon: Inbox },
  { href: "/reports", labelKey: "nav.reports", icon: BarChart3 },
  { href: "/clients", labelKey: "nav.clients", icon: Users },
];
const settingsEntry = { href: "/settings", labelKey: "nav.settings" as I18nKey, icon: Settings };

const COLLAPSED_KEY = "renoai.sidebar.collapsed";

const EXTRA_PUBLIC_PATHS = (process.env.NEXT_PUBLIC_PUBLIC_PATHS || "")
  .split(",")
  .map((path) => path.trim())
  .filter(Boolean);

const EXTRA_NAV_ICONS: Record<string, typeof LayoutDashboard> = {
  wallet: Wallet,
  "credit-card": CreditCard,
  billing: Wallet,
  sparkles: Wand2,
};

const EXTRA_NAV = (process.env.NEXT_PUBLIC_EXTRA_NAV || "")
  .split(",")
  .map((entry) => entry.trim())
  .filter(Boolean)
  .map((entry) => {
    const [label, href, icon] = entry.split("|").map((part) => (part || "").trim());
    return { label, href, icon: EXTRA_NAV_ICONS[icon] || Wallet };
  })
  .filter((item) => item.label && item.href);

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const router = useRouter();
  const { t, lang } = useLanguage();
  const [user, setUser] = useState<User | null>(null);
  const [loading, setLoading] = useState(pathname !== "/login");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [customizerOpen, setCustomizerOpen] = useState(false);
  useLayoutEffect(() => {
    try { setCollapsed(localStorage.getItem(COLLAPSED_KEY) === "1"); } catch {}
  }, []);
  function toggleCollapsed() {
    const next = !collapsed;
    setCollapsed(next);
    try { localStorage.setItem(COLLAPSED_KEY, next ? "1" : "0"); } catch {}
  }

  const isHome = pathname === "/";
  const isLogin = pathname === "/login";
  const [rootSegment] = useSelectedLayoutSegments();
  const isPortal = pathname.startsWith("/portal/") || rootSegment === "portal";
  const isWidget = pathname.startsWith("/widget/") || rootSegment === "widget";
  const isExtraPublic = EXTRA_PUBLIC_PATHS.some(
    (path) => pathname === path || pathname.startsWith(`${path}/`),
  );
  const isBare = isLogin || isPortal || isWidget || isExtraPublic;

  useEffect(() => {
    if (isBare) { setLoading(false); setUser(null); return; }
    let cancelled = false;
    api<User>("/auth/me")
      .then((current) => { if (!cancelled) setUser(current); })
      .catch(() => {
        if (!cancelled) {
          setUser(null);
          if (!isHome) router.replace("/login");
        }
      })
      .finally(() => { if (!cancelled) setLoading(false); });
    return () => { cancelled = true; };
  }, [isBare, isHome, pathname, router]);

  async function logout() {
    await api("/auth/logout", { method: "POST" });
    setUser(null);
    router.push("/login");
    router.refresh();
  }

  if (isBare) return <>{children}</>;
  if (loading) {
    return (
      <div className="app-loader">
        <RenoMark size={28} />
        <span>{t("shell.loading")}</span>
      </div>
    );
  }
  if (!user) {
    if (isHome) return <RenoLanding />;
    return (
      <div className="app-loader">
        <RenoMark size={28} />
        <span>{t("shell.loading")}</span>
      </div>
    );
  }

  const workspaceLabel = (
    <div className="sidebar-workspace">
      {user.agency.logo_url ? <img src={user.agency.logo_url} alt="" /> : <Building2 size={16} strokeWidth={1.5} />}
      <span>{user.agency.name}</span>
    </div>
  );
  const WorkspaceLabel = appShellExtensions.WorkspaceLabel;

  const isNavActive = (href: string) => {
    if (href === "/") return pathname === "/";
    if (href === "/agents/new") return pathname.startsWith("/agents/new");
    if (href === "/agents") return pathname === "/agents" || (pathname.startsWith("/agents/") && !pathname.startsWith("/agents/new"));
    return pathname.startsWith(href);
  };

  return (
    <div className={`app-layout${collapsed ? " sidebar-collapsed" : ""}`}>
      <button className="mobile-menu" onClick={() => setMobileOpen(true)} aria-label={t("shell.openMenu")}>
        <Menu size={18} strokeWidth={1.5} />
      </button>
      {mobileOpen && <div className="sidebar-overlay" onClick={() => setMobileOpen(false)} />}
      <aside className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`}>
        <button
          type="button"
          className="sidebar-toggle"
          onClick={toggleCollapsed}
          aria-label={collapsed ? t("shell.expandMenu") : t("shell.collapseMenu")}
          title={collapsed ? t("shell.expandMenu") : t("shell.collapseMenu")}
        >
          {collapsed ? <PanelLeftOpen size={16} strokeWidth={1.5} /> : <PanelLeftClose size={16} strokeWidth={1.5} />}
        </button>
        <div className="brand-row">
          <Link href="/" className="brand" aria-label="RENO AI">
            <RenoLogo size={28} compact={collapsed} />
          </Link>
          <button className="sidebar-close" onClick={() => setMobileOpen(false)} aria-label={t("shell.closeMenu")}>
            <X size={18} strokeWidth={1.5} />
          </button>
        </div>
        {WorkspaceLabel ? <WorkspaceLabel user={user}>{workspaceLabel}</WorkspaceLabel> : workspaceLabel}
        <nav>
          <span className="nav-label">{t("nav.section")}</span>
          {navigation.map((item) => (
            <Link
              key={item.href}
              href={item.href}
              className={isNavActive(item.href) ? "active" : ""}
              title={t(item.labelKey)}
              onClick={() => setMobileOpen(false)}
            >
              <item.icon size={16} strokeWidth={1.5} />
              <span>{t(item.labelKey)}</span>
            </Link>
          ))}
          {[...EXTRA_NAV, ...(appShellExtensions.extraNav?.(lang) ?? [])].map((item) => {
            const Icon = item.icon;
            const active = pathname.startsWith(item.href);
            return (
              <Link key={item.href} href={item.href} className={active ? "active" : ""} title={item.label} onClick={() => setMobileOpen(false)}>
                <Icon size={16} strokeWidth={1.5} />
                <span>{item.label}</span>
              </Link>
            );
          })}
          <Link
            href={settingsEntry.href}
            className={pathname.startsWith(settingsEntry.href) ? "active" : ""}
            title={t(settingsEntry.labelKey)}
            onClick={() => setMobileOpen(false)}
          >
            <settingsEntry.icon size={16} strokeWidth={1.5} />
            <span>{t(settingsEntry.labelKey)}</span>
          </Link>
        </nav>
        <div className="sidebar-bottom">
          <button
            type="button"
            className="appearance-btn"
            onClick={() => setCustomizerOpen(true)}
            title={t("shell.appearance")}
            aria-label={t("shell.appearance")}
          >
            <span className="appearance-swatch" />
            {!collapsed && <span>{t("shell.appearance")}</span>}
          </button>
          <UserMenu name={user.name} detail={user.email} onLogout={logout} />
        </div>
      </aside>
      <main className="main-content">{children}</main>
      <ThemeCustomizer open={customizerOpen} onClose={() => setCustomizerOpen(false)} />
      <CommandPalette />
    </div>
  );
}
