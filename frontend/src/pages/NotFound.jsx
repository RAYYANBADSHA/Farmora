import { Link } from "react-router-dom";
import Header from "../components/layout/Header";
import Button from "../components/ui/Button";
import { usePageTitle } from "../hooks/usePageTitle";

export default function NotFound() {
  usePageTitle("Page not found");
  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <div className="max-w-md mx-auto px-6 py-24 text-center">
        <p className="font-mono text-xs uppercase tracking-widest text-gold-dark mb-2">404</p>
        <h1 className="font-display text-2xl text-ink mb-2">Page not found.</h1>
        <p className="text-ink/50 mb-6">The page you're looking for doesn't exist or may have moved.</p>
        <Link to="/">
          <Button variant="secondary">Back to Home</Button>
        </Link>
      </div>
    </div>
  );
}
