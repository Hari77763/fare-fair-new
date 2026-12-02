import "./globals.css";
import type { Metadata } from "next";
import { AuthProvider } from "@/lib/auth";
import Header from "@/components/Header";
import Footer from "@/components/Footer";
import Chatbot from "@/components/Chatbot";
import Fx from "@/components/fx";
import SmoothScroll from "@/components/SmoothScroll";
import SignInNudge from "@/components/SignInNudge";

export const metadata: Metadata = { title: "FareFair — compare flights fairly", description: "India-first flight comparison. Cheapest and cheapest trusted, side by side. No platform fee." };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <head>
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link rel="preconnect" href="https://fonts.gstatic.com" crossOrigin="" />
        <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700&family=Sora:wght@600;700;800&display=swap" rel="stylesheet" />
      </head>
      <body>
        <AuthProvider>
          <Fx />
          <SmoothScroll />
          <Header />
          <main className="min-h-[70vh]">{children}</main>
          <Footer />
          <Chatbot />
          <SignInNudge />
        </AuthProvider>
      </body>
    </html>
  );
}
