from django.urls import path

from .views import RecentReviewsView, ReviewCreateView, ReviewReplyView, SellerReviewsView, PendingReviewsView

app_name = "reviews"

urlpatterns = [
    path("", ReviewCreateView.as_view(), name="create"),
    path("seller/<uuid:seller_id>/", SellerReviewsView.as_view(), name="seller-reviews"),
    path("mine/pending/", PendingReviewsView.as_view(), name="pending"),
    path("recent/", RecentReviewsView.as_view(), name="recent"),
    path("<uuid:pk>/reply/", ReviewReplyView.as_view(), name="reply"),
]
