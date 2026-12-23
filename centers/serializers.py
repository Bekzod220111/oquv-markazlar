from rest_framework import serializers
from .models import Center, Course, CenterImage, Review


class CourseSerializer(serializers.ModelSerializer):
    class Meta:
        model = Course
        fields = ["id", "name", "alternative_names", "price", "description", "duration"]


class CenterImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = CenterImage
        fields = ["id", "image", "alt"]


class ReviewSerializer(serializers.ModelSerializer):
    class Meta:
        model = Review
        fields = ["id", "author", "rating", "text", "created_at"]


class CenterMapSerializer(serializers.ModelSerializer):
    """Xarita markerlari uchun yengil ro'yxat (kurs/rasm/sharhlarsiz)."""
    price_min = serializers.IntegerField(read_only=True)
    price_max = serializers.IntegerField(read_only=True)
    rating = serializers.FloatField(read_only=True)
    distance_km = serializers.FloatField(read_only=True)

    class Meta:
        model = Center
        fields = ["id", "name", "address", "latitude", "longitude", "price_min", "price_max", "rating", "distance_km"]


class CenterSerializer(serializers.ModelSerializer):
    """To'liq ma'lumot (marker bosilganda va /about/ uchun)."""
    distance_km = serializers.FloatField(read_only=True)
    courses = CourseSerializer(many=True, read_only=True)
    images = CenterImageSerializer(many=True, read_only=True)
    reviews = ReviewSerializer(many=True, read_only=True, source="reviews_list")
    image_url = serializers.SerializerMethodField()
    price_min = serializers.IntegerField(read_only=True)
    price_max = serializers.IntegerField(read_only=True)
    rating = serializers.FloatField(read_only=True)
    review_count = serializers.IntegerField(read_only=True)

    def get_image_url(self, obj):
        image = next(iter(obj.images.all()), None)
        if image is None:
            return None
        return self.context["request"].build_absolute_uri(image.image.url)

    class Meta:
        model = Center
        fields = [
            "id", "name", "description", "phone", "address",
            "latitude", "longitude", "rating", "review_count", "price_min", "price_max",
            "image_url", "distance_km", "alternative_names", "email", "website", "instagram",
            "telegram", "working_hours", "is_active", "courses", "images", "reviews",
        ]
