from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import generics, permissions, filters

from .models import Listing
from .serializers import ListingListSerializer, ListingDetailSerializer, ListingCreateSerializer


class IsSellerOrReadOnly(permissions.BasePermission):
    def has_object_permission(self, request, view, obj):
        if request.method in permissions.SAFE_METHODS:
            return True
        return obj.seller == request.user


class ListingListCreateView(generics.ListCreateAPIView):
    queryset = Listing.objects.filter(status=Listing.Status.ACTIVE).prefetch_related("images")
    filter_backends = [DjangoFilterBackend, filters.SearchFilter, filters.OrderingFilter]
    filterset_fields = ["animal_type", "purpose", "listing_mode", "location", "status"]
    search_fields = ["title", "breed", "description"]
    ordering_fields = ["starting_price", "auction_deadline", "created_at"]

    def get_serializer_class(self):
        return ListingCreateSerializer if self.request.method == "POST" else ListingListSerializer

    def get_permissions(self):
        if self.request.method == "POST":
            return [permissions.IsAuthenticated()]
        return [permissions.AllowAny()]

    def get_queryset(self):
        if self.request.method == "POST":
            return Listing.objects.all()
        return super().get_queryset()


class ListingDetailView(generics.RetrieveUpdateDestroyAPIView):
    queryset = Listing.objects.all().prefetch_related("images")
    serializer_class = ListingDetailSerializer
    permission_classes = [IsSellerOrReadOnly]
