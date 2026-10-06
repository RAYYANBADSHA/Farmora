import Header from "../components/layout/Header";
import PageContainer from "../components/layout/PageContainer";
import Alert from "../components/ui/Alert";
import { usePageTitle } from "../hooks/usePageTitle";

export default function Terms() {
  usePageTitle("Terms of Service");
  return (
    <div className="min-h-screen bg-paper">
      <Header />
      <PageContainer className="max-w-2xl">
        <h1 className="font-display text-3xl text-ink mb-2">Terms of Service</h1>
        <p className="text-xs text-ink/40 mb-6">Last updated: draft — not yet reviewed by a lawyer</p>

        <div className="mb-6">
          <Alert variant="warning">
            This is placeholder text for development purposes. Before Farmora is used by real people
            with real money and livestock, this page needs review by someone qualified to draft binding
            terms — especially the sections on payment, disputes between buyers and sellers, and
            liability for AI-generated health screenings.
          </Alert>
        </div>

        <div className="space-y-6 text-sm text-ink/70 leading-relaxed">
          <section>
            <h2 className="font-display text-lg text-ink mb-2">1. What Farmora Is</h2>
            <p>
              Farmora is a platform connecting livestock buyers, sellers, and veterinarians. Farmora
              itself is not a party to any sale, auction, or veterinary consultation conducted through
              the platform — it facilitates the connection between users.
            </p>
          </section>
          <section>
            <h2 className="font-display text-lg text-ink mb-2">2. Accounts</h2>
            <p>
              You're responsible for the accuracy of information you provide, including listing
              details, CNIC/PVMC verification documents, and animal health information. Misrepresenting
              an animal's condition or identity documents may result in account suspension.
            </p>
          </section>
          <section>
            <h2 className="font-display text-lg text-ink mb-2">3. AI-Generated Screenings</h2>
            <p>
              Disease detection and diet recommendation results are automated preliminary screenings,
              not veterinary diagnoses. Always consult a licensed veterinarian for medical decisions
              about your animals.
            </p>
          </section>
          <section>
            <h2 className="font-display text-lg text-ink mb-2">4. Auctions and Bidding</h2>
            <p>
              Bids placed through the platform are binding commitments between buyer and seller.
              Farmora does not guarantee the completion of any transaction.
            </p>
          </section>
        </div>
      </PageContainer>
    </div>
  );
}
