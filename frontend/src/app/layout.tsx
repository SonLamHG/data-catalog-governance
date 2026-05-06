import type { Metadata } from "next";
import { GoogleOAuthProvider } from "@react-oauth/google";
import { Inter, JetBrains_Mono } from "next/font/google";
import { Toaster } from "@/components/ui/sonner";
import { QueryProvider } from "@/components/providers/query-provider";
import { ThemeProvider } from "@/components/providers/theme-provider";
import { LanguageProvider } from "@/components/providers/language-provider";
import "./globals.css";

// Inter — gold-standard UI sans with full Vietnamese subset support so dấu
// like ấ/ặ/ữ render in-font instead of falling back to system fonts.
const fontSans = Inter({
  variable: "--font-inter",
  subsets: ["latin", "vietnamese"],
  display: "swap",
});

// JetBrains Mono — distinct, legible monospace for codes/IDs at small sizes.
// No "vietnamese" subset on Google Fonts (mono is mostly used for ASCII codes
// like measure_code), so latin + latin-ext is sufficient.
const fontMono = JetBrains_Mono({
  variable: "--font-jetbrains-mono",
  subsets: ["latin", "latin-ext"],
  display: "swap",
});

export const metadata: Metadata = {
  title: "AI20K Data Catalog",
  description: "AI-powered Data Catalog & Governance Platform",
};

export default function RootLayout({
  children,
}: Readonly<{
  children: React.ReactNode;
}>) {
  return (
    <html
      lang="vi"
      suppressHydrationWarning
      className={`${fontSans.variable} ${fontMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col bg-app-bg text-foreground">
        <GoogleOAuthProvider clientId={process.env.NEXT_PUBLIC_GOOGLE_CLIENT_ID ?? ""}>
          <ThemeProvider>
            <LanguageProvider>
              <QueryProvider>{children}</QueryProvider>
              <Toaster richColors position="top-right" />
            </LanguageProvider>
          </ThemeProvider>
        </GoogleOAuthProvider>
      </body>
    </html>
  );
}
