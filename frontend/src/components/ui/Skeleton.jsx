/** A single skeleton block. Compose these to mirror the real layout being replaced — never a lone centered spinner for content with a known shape. */
export function SkeletonBlock({ className = "" }) {
  return <div className={`bg-line/60 animate-pulse ${className}`} />;
}

/** Pre-composed skeleton for a ledger row (Home listing grid), matching ListingCard's actual layout. */
export function ListingRowSkeleton() {
  return (
    <div className="grid grid-cols-[80px_1fr_auto] sm:grid-cols-[96px_2fr_1fr_auto] gap-4 items-center border-b border-line py-4">
      <SkeletonBlock className="w-20 h-16 sm:w-24 sm:h-20" />
      <div className="space-y-2">
        <SkeletonBlock className="h-5 w-3/4" />
        <SkeletonBlock className="h-3 w-1/2" />
      </div>
      <div className="hidden sm:block">
        <SkeletonBlock className="h-5 w-20" />
      </div>
      <SkeletonBlock className="h-6 w-24" />
    </div>
  );
}

/** Pre-composed skeleton for the photo-forward listing card (Home browse grid). */
export function ListingCardSkeleton() {
  return (
    <div className="border border-line bg-paper-raised">
      <SkeletonBlock className="aspect-[4/3] w-full" />
      <div className="p-4 space-y-2">
        <SkeletonBlock className="h-5 w-3/4" />
        <SkeletonBlock className="h-3 w-1/2" />
        <SkeletonBlock className="h-6 w-24 mt-3" />
      </div>
    </div>
  );
}

/** Pre-composed skeleton for a stat card (dashboards). */
export function StatCardSkeleton() {
  return (
    <div className="space-y-2">
      <SkeletonBlock className="h-3 w-24" />
      <SkeletonBlock className="h-8 w-16" />
    </div>
  );
}
