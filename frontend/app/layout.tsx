import type { Metadata } from "next";
import { SkipLink } from "@/components/a11y/SkipLink";
import { ThemeProvider } from "@/components/theme/ThemeProvider";
import { ToastProvider } from "@/components/ui/toast";
import "./globals.css";


export const metadata: Metadata = {
  title: "IPÌLẸ̀",
  description: "The financial foundation for households everywhere",
  icons: {
    icon: [
      { url: "/brand/Ipile1.png", type: "image/png" },
    ],
    shortcut: ["/brand/Ipile1.png"],
    apple: ["/brand/Ipile1.png"],
  },
};

const themeBootScript = `
(function(){
  try {
    var stored = localStorage.getItem('ipile_theme');
    var theme = stored === 'light' || stored === 'dark'
      ? stored
      : (window.matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    document.documentElement.setAttribute('data-theme', theme);
    document.documentElement.style.colorScheme = theme;
  } catch (e) {
    document.documentElement.setAttribute('data-theme', 'light');
  }
})();
`;

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: themeBootScript }} />
      </head>
      <body className="min-h-screen bg-canvas text-ink antialiased">
        <ThemeProvider>
          <SkipLink />
          <ToastProvider>{children}</ToastProvider>
        </ThemeProvider>
      </body>
    </html>
  );
}
