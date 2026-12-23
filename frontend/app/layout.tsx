import "@fontsource-variable/figtree";
import "./globals.css";
import "./responsive.css";
export const metadata = {
  title: "Twiggy Genie · Food delivery",
  description: "Find dinner, build your cart and track a simulated order.",
};
export default function Layout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en-IN">
      <body>{children}</body>
    </html>
  );
}
