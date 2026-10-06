import Header from "../components/layout/Header";
import PageContainer from "../components/layout/PageContainer";
import Alert from "../components/ui/Alert";
import { usePageTitle } from "../hooks/usePageTitle";

export default function Privacy() {
  usePageTitle("Privacy Policy");
  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer className="max-w-2xl">
        <h1 className="font-display text-3xl text-ink mb-2">Privacy Policy</h1>
        <p className="text-xs text-ink/40 mb-6">Last updated: draft — not yet reviewed by a lawyer</p>

        <div className="mb-6">
          <Alert variant="warning">
            This is placeholder text for development purposes. Before real users' CNIC images, PVMC
            documents, or animal health photos are collected, this page needs review by someone
            qualified to draft a policy that actually matches what the app does — especially data
            retention for verification documents and any future third-party integrations (payment
            processors, Google Cloud Vision, video calling).
          </Alert>
        </div>

        <div className="space-y-6 text-sm text-ink/70 leading-relaxed">
          <section>
            <h2 className="font-display text-lg text-ink mb-2">What We Collect</h2>
            <p>
              Account details (username, email, phone), CNIC and PVMC verification documents,
              listing photos, animal health check photos, location data you provide, and messages
              you send through the platform.
            </p>
          </section>
          <section>
            <h2 className="font-display text-lg text-ink mb-2">How Photos Are Used</h2>
            <p>
              Disease-check photos are analyzed by an automated classifier and, if you have a Google
              Cloud Vision API key configured, also sent to Google's Vision API for a quality check.
              Photos are stored so you can review your check history.
            </p>
          </section>
          <section>
            <h2 className="font-display text-lg text-ink mb-2">Verification Documents</h2>
            <p>
              CNIC and PVMC documents are stored privately and only accessible to you and platform
              administrators reviewing your verification request — not shown publicly.
            </p>
          </section>
          <section>
            <h2 className="font-display text-lg text-ink mb-2">Third Parties</h2>
            <p>
              We do not sell your data. Photos may be sent to Google Cloud Vision for quality
              checking. Payment information, if collected in the future, would be handled by the
              relevant payment provider directly.
            </p>
          </section>
        </div>
      </PageContainer>
    </div>
  );
}
