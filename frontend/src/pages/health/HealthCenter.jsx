import { Link } from "react-router-dom";
import { useAuth } from "../../context/AuthContext";
import Header from "../../components/layout/Header";
import PageContainer from "../../components/layout/PageContainer";
import Panel from "../../components/ui/Panel";
import Button from "../../components/ui/Button";
import Badge from "../../components/ui/Badge";
import { usePageTitle } from "../../hooks/usePageTitle";

const TOOLS = [
  {
    to: "/health/disease-check",
    title: "Check Animal Health",
    description:
      "Upload a photo of your animal for a preliminary Lumpy Skin Disease (LSD) and Foot-and-Mouth Disease (FMD) screening.",
    cta: "Check a Photo",
    disabled: false,
  },
  {
    to: "/health/diet-advisor",
    title: "Diet & Nutrition Advisor",
    description:
      "New to livestock farming or just want a second opinion? Enter your animal's details and get a feeding plan — fodder, concentrate, and water requirements.",
    cta: "Get a Feeding Plan",
    disabled: false,
  },
  {
    to: "/health/vets",
    title: "Book a Veterinarian",
    description:
      "Browse verified veterinarians, check their availability, and book a remote consultation — no listing or prior diagnosis required.",
    cta: "Browse Vets",
    disabled: false,
  },
];

export default function HealthCenter() {
  usePageTitle("Health Center");
  const { user } = useAuth();
  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer>
        <div className="mb-10 flex items-start justify-between gap-4 flex-wrap">
          <div>
            <span className="font-mono text-[11px] uppercase tracking-widest text-gold-dark">Livestock Health Center</span>
            <h1 className="font-display text-3xl text-ink mt-2">Health tools for every animal owner</h1>
            <p className="text-ink/60 mt-2 max-w-2xl">
              Log in to use the Diet Advisor and Disease Check tools and keep a saved history — whether
              or not you're selling on Farmora. Browsing vets doesn't require an account.
            </p>
          </div>
          {user && (
            <Link to="/health/my-activity">
              <Button variant="secondary" size="compact">
                My Appointments & Diet Plans
              </Button>
            </Link>
          )}
        </div>

        <div className="grid md:grid-cols-3 gap-6">
          {TOOLS.map((tool) => (
            <Panel key={tool.title} className="flex flex-col">
              <div className="flex-1">
                <div className="flex items-start justify-between gap-2 mb-2">
                  <h2 className="font-display text-lg text-ink">{tool.title}</h2>
                  {tool.disabled && <Badge variant="neutral">Soon</Badge>}
                </div>
                <p className="text-sm text-ink/60">{tool.description}</p>
              </div>
              <div className="mt-6">
                {tool.disabled ? (
                  <Button variant="secondary" size="compact" disabled>
                    {tool.cta}
                  </Button>
                ) : (
                  <Link to={tool.to}>
                    <Button size="compact">{tool.cta}</Button>
                  </Link>
                )}
              </div>
            </Panel>
          ))}
        </div>
      </PageContainer>
    </div>
  );
}
