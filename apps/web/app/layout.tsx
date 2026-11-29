import type { Metadata } from "next";
import { Inter, JetBrains_Mono, Manrope } from "next/font/google";
import "./globals.css";
import { AppShell } from "@/components/app-shell";
import { ToastProvider } from "@/components/toast";
import { LanguageProvider } from "@/lib/i18n";
import { ThemeProvider } from "@/lib/theme";
import { THEME_INIT_SCRIPT } from "@/lib/theme-script";

// Interface text uses Inter, headings and wordmark use Manrope, and telemetry
// figures, axes, and codes use JetBrains Mono.
const inter = Inter({ subsets: ["latin"], variable: "--font-inter", display: "swap" });
const manrope = Manrope({ subsets: ["latin"], variable: "--font-manrope", display: "swap" });
const jetbrainsMono = JetBrains_Mono({ subsets: ["latin"], variable: "--font-mono", display: "swap" });

export const metadata: Metadata = {
  title: "RENO AI — Enterprise AI Agent Platform",
  description: "Build, deploy, and manage intelligent AI agents for every business.",
};

export default function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  // The theme bootstrap is a plain inline script, first thing in <body>, so it
  // runs during HTML parsing before any content paints (next/script's
  // beforeInteractive lands after the first markup in the app router, which is
  // late enough to flash). suppressHydrationWarning: the data-theme attribute
  // it stamps on <html> is meant to differ from the server markup.
  return (
    <html lang="en" suppressHydrationWarning>
      <body className={`${inter.variable} ${manrope.variable} ${jetbrainsMono.variable}`}>
        <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />
        <ThemeProvider>
          <LanguageProvider>
            <ToastProvider>
              <AppShell>{children}</AppShell>
            </ToastProvider>
          </LanguageProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
