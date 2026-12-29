import type { Metadata } from "next";
import { Geist, Geist_Mono } from "next/font/google";
import "./globals.css";

const geistSans = Geist({
  variable: "--font-geist-sans",
  subsets: ["latin"],
});

const geistMono = Geist_Mono({
  variable: "--font-geist-mono",
  subsets: ["latin"],
});

export const metadata: Metadata = {
  title: {
    default: "FLOTIQ · Optimización de recargas para flotas VTC",
    template: "%s · FLOTIQ",
  },
  description:
    "Planificación inteligente de recargas para flotas VTC: predicción de precios eléctricos, optimización con PuLP y un centro de operaciones a 48 horas.",
  applicationName: "FLOTIQ",
  keywords: [
    "flotas VTC",
    "recarga de vehículos eléctricos",
    "machine learning",
    "optimización energética",
    "PuLP",
  ],
  openGraph: {
    title: "FLOTIQ · Optimización de recargas para flotas VTC",
    description:
      "Predicción de precios y planificación de recargas a 48 horas para flotas eléctricas.",
    type: "website",
    locale: "es_ES",
  },
};

export default function RootLayout({ children }: LayoutProps<"/">) {
  return (
    <html
      lang="es"
      className={`${geistSans.variable} ${geistMono.variable} h-full antialiased`}
    >
      <body className="min-h-full flex flex-col">{children}</body>
    </html>
  );
}
