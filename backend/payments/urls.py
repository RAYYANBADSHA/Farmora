from django.urls import path

from . import views

app_name = "payments"

urlpatterns = [
    path("featured/tiers/", views.FeaturedTierListView.as_view(), name="featured-tiers"),
    path("featured/checkout/", views.FeaturedCheckoutView.as_view(), name="featured-checkout"),
    path("consultation/checkout/", views.ConsultationCheckoutView.as_view(), name="consultation-checkout"),
    path("history/", views.PaymentHistoryView.as_view(), name="history"),
    path("vet/earnings/", views.VetEarningsView.as_view(), name="vet-earnings"),
    path("admin/revenue/", views.AdminRevenueView.as_view(), name="admin-revenue"),
    path("admin/payments/", views.AdminPaymentListView.as_view(), name="admin-payments"),
    path("admin/payments/<uuid:pk>/refunded/", views.AdminMarkRefundedView.as_view(), name="admin-mark-refunded"),
    path("admin/payouts/balances/", views.AdminVetBalancesView.as_view(), name="admin-vet-balances"),
    path("admin/payouts/", views.AdminPayoutListCreateView.as_view(), name="admin-payouts"),
    path("callback/", views.gateway_callback, name="gateway-callback"),
    # Development-only. Guarded by DEBUG inside the view as well as here,
    # because a URL that only exists in DEBUG is easy to forget about and a
    # second check costs nothing.
    path("mock/<str:reference>/", views.mock_checkout, name="mock-checkout"),
]
