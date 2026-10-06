import { useState } from "react";
import { Link } from "react-router-dom";
import client from "../api/client";
import { useAuth } from "../context/AuthContext";
import { useI18n } from "../i18n/context";
import { usePageTitle } from "../hooks/usePageTitle";
import { parseApiError } from "../utils/parseApiError";
import Header from "../components/layout/Header";
import Panel from "../components/ui/Panel";
import FormField from "../components/ui/FormField";
import Button from "../components/ui/Button";
import Alert from "../components/ui/Alert";

function InfoLayout({ title, children }) {
  usePageTitle(title);
  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <main className="max-w-3xl mx-auto px-4 sm:px-6 py-10">
        <h1 className="font-display text-3xl md:text-4xl text-ink mb-6">{title}</h1>
        <div className="space-y-5 text-ink/80 leading-relaxed">{children}</div>
      </main>
    </div>
  );
}

export function About() {
  const { t } = useI18n();
  return (
    <InfoLayout title={t("info.about.title")}>
      <p>{t("info.about.p1")}</p>
      <p>{t("info.about.p2")}</p>
      <p>{t("info.about.p3")}</p>
      <p>
        <Link to="/how-it-works" className="underline">{t("footer.howItWorks")}</Link>
        {" · "}
        <Link to="/safety" className="underline">{t("footer.safety")}</Link>
        {" · "}
        <Link to="/contact" className="underline">{t("footer.contact")}</Link>
      </p>
    </InfoLayout>
  );
}

export function HowItWorks() {
  const { t } = useI18n();
  const steps = (prefix) => (
    <ol className="list-decimal ps-6 space-y-2">
      {[1, 2, 3, 4].map((n) => (
        <li key={n}>{t(`${prefix}.${n}`)}</li>
      ))}
    </ol>
  );
  return (
    <InfoLayout title={t("info.how.title")}>
      <h2 className="font-display text-xl text-ink">{t("info.how.buyers")}</h2>
      {steps("info.how.buyers")}
      <h2 className="font-display text-xl text-ink pt-4">{t("info.how.sellers")}</h2>
      {steps("info.how.sellers")}
    </InfoLayout>
  );
}

export function Faq() {
  const { t } = useI18n();
  return (
    <InfoLayout title={t("info.faq.title")}>
      <div className="border-t border-line">
        {[1, 2, 3, 4, 5, 6, 7].map((n) => (
          <details key={n} className="border-b border-line py-4 group">
            <summary className="cursor-pointer font-medium text-ink list-none flex justify-between gap-4">
              {t(`info.faq.q${n}`)}
              <span className="text-ink/40 group-open:rotate-45 transition-transform">+</span>
            </summary>
            <p className="mt-2 text-sm">{t(`info.faq.a${n}`)}</p>
          </details>
        ))}
      </div>
    </InfoLayout>
  );
}

export function SafetyTips() {
  const { t } = useI18n();
  return (
    <InfoLayout title={t("info.safety.title")}>
      <p>{t("info.safety.intro")}</p>
      <ul className="space-y-3">
        {[1, 2, 3, 4, 5, 6, 7].map((n) => (
          <li key={n} className="border-s-4 border-gold ps-4 py-1">
            {t(`info.safety.${n}`)}
          </li>
        ))}
      </ul>
    </InfoLayout>
  );
}

const TOPICS = ["GENERAL", "ACCOUNT", "LISTING", "PAYMENT", "VET", "PARTNERSHIP"];

export function Contact() {
  const { t } = useI18n();
  const { user } = useAuth();
  const [form, setForm] = useState({
    name: user?.public_name ?? "",
    email: user?.email ?? "",
    topic: "GENERAL",
    message: "",
  });
  const [sentTo, setSentTo] = useState(null);
  const [error, setError] = useState(null);
  const [sending, setSending] = useState(false);

  const handleChange = (e) => setForm({ ...form, [e.target.name]: e.target.value });

  const submit = async (e) => {
    e.preventDefault();
    setError(null);
    setSending(true);
    try {
      await client.post("/safety/contact/", form);
      setSentTo(form.email);
    } catch (err) {
      setError(parseApiError(err, t("info.contact.error")));
    } finally {
      setSending(false);
    }
  };

  return (
    <InfoLayout title={t("info.contact.title")}>
      <p>{t("info.contact.intro")}</p>
      {sentTo ? (
        <Alert variant="success">{t("info.contact.sent", { email: sentTo })}</Alert>
      ) : (
        <form onSubmit={submit}>
          <Panel className="space-y-4 !p-6">
            {error && <Alert variant="error">{error}</Alert>}
            <div className="grid sm:grid-cols-2 gap-4">
              <FormField label={t("info.contact.name")} name="name" value={form.name} onChange={handleChange} required maxLength={100} />
              <FormField label={t("info.contact.email")} name="email" type="email" value={form.email} onChange={handleChange} required />
            </div>
            <FormField label={t("info.contact.topic")} name="topic" as="select" value={form.topic} onChange={handleChange}>
              {TOPICS.map((topic) => (
                <option key={topic} value={topic}>{t(`info.contact.topic.${topic}`)}</option>
              ))}
            </FormField>
            <FormField
              label={t("info.contact.message")}
              name="message"
              as="textarea"
              rows={5}
              maxLength={3000}
              value={form.message}
              onChange={handleChange}
              required
            />
            <Button type="submit" isLoading={sending}>
              {t("info.contact.send")}
            </Button>
          </Panel>
        </form>
      )}
    </InfoLayout>
  );
}
