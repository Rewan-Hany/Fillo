import "./globals.css";
export const metadata = { title: "Fillo - Your Info. Every Form. Filled Smarter." };
export default function Root({ children }: { children: React.ReactNode }) {
  return <html lang="en"><body className="bg-gradient-to-b from-violet-50 to-white text-slate-800 min-h-screen">{children}</body></html>;
}
