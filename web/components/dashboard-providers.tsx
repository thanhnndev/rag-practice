"use client";

import { ThemeProvider } from "next-themes";

import { Toaster } from "@/components/ui/sonner";

export function DashboardProviders({ children }: { children: React.ReactNode }) {
  return (
    <ThemeProvider
      attribute="class"
      defaultTheme="light"
      enableSystem
      // next-themes renders an inline script; React 19 only accepts it as data on the client.
      scriptProps={typeof window === "undefined" ? undefined : { type: "application/json" }}
    >
      {children}
      <Toaster position="top-center" closeButton richColors />
    </ThemeProvider>
  );
}
