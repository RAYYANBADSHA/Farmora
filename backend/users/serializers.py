from django.contrib.auth.password_validation import validate_password
from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer

from .models import User


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, validators=[validate_password])
    password_confirm = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = [
            "username", "email", "password", "password_confirm",
            "role", "phone_number", "location",
            "cnic_number", "pvmc_license_number", "specialization",
        ]

    def validate(self, attrs):
        if attrs["password"] != attrs.pop("password_confirm"):
            raise serializers.ValidationError({"password_confirm": "Passwords do not match."})

        role = attrs.get("role")
        if role == User.Role.SELLER and not attrs.get("cnic_number"):
            raise serializers.ValidationError({"cnic_number": "CNIC is required for seller accounts."})
        if role == User.Role.VET and not attrs.get("pvmc_license_number"):
            raise serializers.ValidationError({"pvmc_license_number": "PVMC license number is required for vet accounts."})
        return attrs

    def create(self, validated_data):
        user = User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            password=validated_data["password"],
            role=validated_data.get("role", User.Role.BUYER),
            phone_number=validated_data.get("phone_number"),
            location=validated_data.get("location", ""),
            cnic_number=validated_data.get("cnic_number"),
            pvmc_license_number=validated_data.get("pvmc_license_number"),
            specialization=validated_data.get("specialization", ""),
        )
        return user


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = [
            "id", "username", "email", "role", "phone_number", "phone_verified",
            "location", "profile_picture", "cnic_verified", "pvmc_verified",
            "specialization", "consultation_fee", "rating_average", "rating_count",
            "created_at",
        ]
        read_only_fields = [
            "id", "role", "phone_verified", "cnic_verified", "pvmc_verified",
            "rating_average", "rating_count", "created_at",
        ]


class CustomTokenObtainPairSerializer(TokenObtainPairSerializer):
    """Adds role and id into the JWT payload so the frontend can route users
    to the right dashboard immediately after login without an extra API call."""

    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        token["role"] = user.role
        token["username"] = user.username
        return token
