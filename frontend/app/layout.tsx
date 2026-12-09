import type { Metadata } from "next";
import { AuthProvider } from "@/app/components/auth-provider";
import { getCurrentCustomer } from "@/app/lib/auth-session";
import Navbar from "@/app/components/navbar";
import "./globals.css";

export const metadata: Metadata = {
  title: {
    default: "PeperoLife — Sweet deliveries across Korea",
    template: "%s | PeperoLife",
  },
  description:
    "Send thoughtful Pepero gifts, notes, and smiles across South Korea with PeperoLife.",
};

export const instant = false;

export default async function RootLayout({ children }: LayoutProps<"/">) {
  const currentUser = await getCurrentCustomer();
  return (
    <html lang="en" className="h-full antialiased font-sans">
      <body className="min-h-full flex flex-col">
        <AuthProvider initialUser={currentUser}>
          <Navbar />
          <main className="site-main">{children}</main>
        </AuthProvider>
      </body>
    </html>
  );
}
