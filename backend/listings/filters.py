import django_filters

from .models import Listing


class ListingFilter(django_filters.FilterSet):
    price_min = django_filters.NumberFilter(field_name="starting_price", lookup_expr="gte")
    price_max = django_filters.NumberFilter(field_name="starting_price", lookup_expr="lte")
    breed = django_filters.CharFilter(field_name="breed", lookup_expr="icontains")
    location = django_filters.CharFilter(field_name="location", lookup_expr="icontains")

    class Meta:
        model = Listing
        fields = [
            "animal_type", "purpose", "listing_mode", "status", "breed", "city", "location",
            "price_min", "price_max", "seller",
        ]
