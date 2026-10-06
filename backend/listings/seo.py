"""
Search engines and link previews.

The frontend is a single-page app: its HTML is the same empty shell for
every URL, filled in by JavaScript. Google can render that, but WhatsApp,
Facebook and most chat apps don't run JavaScript when they build a link
preview — so a shared listing would preview as a generic "Farmora" card.

- ShareListingView: a tiny server-rendered page per listing carrying the
  OpenGraph tags (title, price, city, photo) that previews read, which
  immediately forwards real visitors to the listing in the app. The Share
  and WhatsApp buttons share this URL.
- sitemap.xml / robots.txt: tell search engines which pages exist.

In production, route /share/, /sitemap.xml and /robots.txt on the main
domain to the backend (one Nginx location block each).
"""

from django.conf import settings
from django.http import Http404, HttpResponse
from django.shortcuts import render
from django.utils.html import escape

from .models import Listing

STATIC_PAGES = ["", "about", "how-it-works", "faq", "safety", "contact", "health", "health/vets", "terms", "privacy"]


def share_listing(request, pk):
    listing = (
        Listing.objects.filter(pk=pk, status__in=[Listing.Status.ACTIVE, Listing.Status.SOLD])
        .select_related("seller")
        .prefetch_related("images")
        .first()
    )
    if listing is None:
        raise Http404

    target = f"{settings.FRONTEND_URL}/listings/{listing.pk}"
    images = list(listing.images.all())
    primary = next((img for img in images if img.is_primary), images[0] if images else None)
    image_url = request.build_absolute_uri(primary.image.url) if primary else None

    price = f"Rs. {listing.starting_price:,.0f}"
    if listing.listing_mode == Listing.ListingMode.AUCTION:
        price = f"Auction from {price}"
    place = ", ".join(filter(None, [listing.city, listing.location]))
    description = " · ".join(filter(None, [
        price, listing.get_animal_type_display(), listing.breed, place,
        "Sold" if listing.status == Listing.Status.SOLD else "",
    ]))

    return render(request, "listings/share.html", {
        "title": listing.title,
        "description": description,
        "image_url": image_url,
        "target": target,
    })


def sitemap(request):
    base = settings.FRONTEND_URL.rstrip("/")
    urls = [f"{base}/{path}" if path else f"{base}/" for path in STATIC_PAGES]
    for pk, updated in Listing.objects.filter(status=Listing.Status.ACTIVE).values_list("pk", "updated_at")[:45000]:
        urls.append((f"{base}/listings/{pk}", updated))

    lines = ['<?xml version="1.0" encoding="UTF-8"?>', '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">']
    for entry in urls:
        loc, updated = entry if isinstance(entry, tuple) else (entry, None)
        lastmod = f"<lastmod>{updated:%Y-%m-%d}</lastmod>" if updated else ""
        lines.append(f"  <url><loc>{escape(loc)}</loc>{lastmod}</url>")
    lines.append("</urlset>")
    return HttpResponse("\n".join(lines), content_type="application/xml")


def robots(request):
    base = settings.FRONTEND_URL.rstrip("/")
    body = "\n".join([
        "User-agent: *",
        # Private, per-user or admin screens — nothing useful to index.
        "Disallow: /dashboard",
        "Disallow: /messages",
        "Disallow: /profile",
        "Disallow: /billing",
        "Disallow: /consultation/",
        "Disallow: /api/",
        "Disallow: /admin/",
        f"Sitemap: {base}/sitemap.xml",
        "",
    ])
    return HttpResponse(body, content_type="text/plain")
