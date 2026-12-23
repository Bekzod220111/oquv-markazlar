from django.views.generic import TemplateView
from django.shortcuts import get_object_or_404
from rest_framework import generics
from rest_framework.response import Response
from rest_framework.views import APIView
from django_filters.rest_framework import DjangoFilterBackend
from django.db import models
from django.db.models import Avg, Count, F, Max, Min, OuterRef, Prefetch, Q, Subquery, Value
from django.db.models.functions import Coalesce

from .models import Center, CenterImage, Course, Review
from .serializers import CenterSerializer, CenterMapSerializer
from .filters import CenterFilter
from collections import Counter

from .search import course_ids_for_key, normalize, search_center_ids, text_matches
from .utils import haversine


# ---------- Sahifalar (HTML) ----------
class MapView(TemplateView):
    template_name = "map.html"


class AboutView(TemplateView):
    template_name = "about.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        center = get_object_or_404(
            annotated_centers().prefetch_related(
                "courses",
                Prefetch("images", queryset=CenterImage.objects.order_by("pk")),
                "reviews",
            ),
            pk=kwargs["pk"],
        )
        context["center"] = _finish(center)
        return context


class HomeView(TemplateView):
    template_name = "home.html"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        centers = annotated_centers().prefetch_related(
            Prefetch("images", queryset=CenterImage.objects.order_by("pk"))
        ).order_by("-rating_value", "name")
        context["centers"] = []
        for center in centers:
            center = _finish(center)
            center.cover_image = next(iter(center.images.all()), None)
            context["centers"].append(center)
        return context


# ---------- API ----------
def annotated_centers(course_filter=None):
    """Faol markazlar + hisoblangan reyting va narx oralig'i (subquery: join takrorlanmaydi).

    course_filter (Q, Course maydonlari bo'yicha) berilsa, narx oralig'i faqat shu kurslardan
    hisoblanadi (masalan qidiruvda "Ingliz tili" -> faqat ingliz tili kurslari narxi).
    Mos kurs topilmasa (markaz faqat nomi bo'yicha topilgan bo'lsa), umumiy narx oralig'i qoladi.
    """
    reviews = Review.objects.filter(center=OuterRef("pk")).order_by().values("center")
    all_courses = Course.objects.filter(centers=OuterRef("pk"))
    courses = all_courses.order_by().values("centers")

    extra = {}
    min_sources = [F("_cmin")]
    max_sources = [F("_cmax")]
    if course_filter is not None:
        narrowed = all_courses.filter(course_filter).order_by().values("centers")
        extra["_fmin"] = Subquery(narrowed.annotate(m=Min("price")).values("m"))
        extra["_fmax"] = Subquery(narrowed.annotate(m=Max("price")).values("m"))
        min_sources.insert(0, F("_fmin"))
        max_sources.insert(0, F("_fmax"))

    min_value = Coalesce(*min_sources) if course_filter is not None else F("_cmin")
    max_value = Coalesce(*max_sources) if course_filter is not None else F("_cmax")

    return Center.objects.filter(is_active=True).annotate(
        _avg=Subquery(reviews.annotate(a=Avg("rating")).values("a")),
        review_count=Coalesce(Subquery(reviews.annotate(n=Count("pk")).values("n")), 0),
        _cmin=Subquery(courses.annotate(m=Min("price")).values("m")),
        _cmax=Subquery(courses.annotate(m=Max("price")).values("m")),
        **extra,
    ).annotate(
        rating_value=Coalesce(F("_avg"), Value(0.0), output_field=models.FloatField()),
        price_min_value=min_value,
        price_max_value=max_value,
    )


def search_course_filter(params):
    """Qidiruv/filtr parametrlaridan "qaysi kurslar narxi hisoblansin" sharti (yoki None)."""
    cond, used = Q(), False
    q = (params.get("q") or "").strip()[:100]
    if q:
        ids = [
            c.id for c in Course.objects.all()
            if text_matches(q, c.name, c.alternative_names)
        ]
        if ids:
            cond &= Q(id__in=ids)
            used = True
    course = params.get("course")
    if course:
        cond &= Q(id__in=course_ids_for_key(course))
        used = True
    return cond if used else None


def _finish(center):
    center.rating = round(center.rating_value or 0, 1)
    center.price_min = center.price_min_value
    center.price_max = center.price_max_value
    return center


class CenterListView(generics.ListAPIView):
    """Xarita ro'yxati: ?north&south&east&west&q&course&lat&lon&sort"""
    serializer_class = CenterMapSerializer
    filter_backends = [DjangoFilterBackend]
    filterset_class = CenterFilter
    pagination_class = None
    MAX_RESULTS = 300

    def get_queryset(self):
        return annotated_centers(search_course_filter(self.request.query_params))

    def list(self, request, *args, **kwargs):
        qs = self.get_queryset()
        params = request.query_params
        edges = [params.get(k) for k in ("north", "south", "east", "west")]
        if any(v is not None for v in edges):
            try:
                north, south, east, west = (float(v) for v in edges)
            except (TypeError, ValueError):
                return Response({"error": "north, south, east va west raqam bo'lishi kerak"}, status=400)
            if not (-90 <= south <= north <= 90 and -180 <= west <= 180 and -180 <= east <= 180):
                return Response({"error": "Xarita chegaralari noto'g'ri"}, status=400)
            qs = qs.filter(latitude__gte=south, latitude__lte=north)
            if west <= east:
                qs = qs.filter(longitude__gte=west, longitude__lte=east)
            else:  # 180-meridian orqali o'tadigan oyna
                qs = qs.filter(Q(longitude__gte=west) | Q(longitude__lte=east))

        qs = self.filter_queryset(qs).distinct()

        lat, lon = params.get("lat"), params.get("lon")
        has_location = False
        if lat and lon:
            try:
                lat, lon = float(lat), float(lon)
            except ValueError:
                return Response({"error": "lat va lon raqam bo'lishi kerak"}, status=400)
            has_location = True

        centers = [_finish(c) for c in qs]
        if has_location:
            for c in centers:
                c.distance_km = round(haversine(lat, lon, c.latitude, c.longitude), 2)

        sort = params.get("sort")
        if sort == "rating":
            centers.sort(key=lambda c: -c.rating)
        elif sort == "price_asc":
            centers.sort(key=lambda c: (c.price_min is None, c.price_min or 0))
        elif sort == "price_desc":
            centers.sort(key=lambda c: (c.price_max is None, -(c.price_max or 0)))
        elif has_location:
            centers.sort(key=lambda c: c.distance_km)

        return Response(self.get_serializer(centers[: self.MAX_RESULTS], many=True).data)


class CenterDetailView(generics.RetrieveAPIView):
    serializer_class = CenterSerializer

    def get_queryset(self):
        return annotated_centers().prefetch_related(
            "courses",
            Prefetch("images", queryset=CenterImage.objects.order_by("pk")),
        )

    def get_object(self):
        center = _finish(super().get_object())
        center.reviews_list = list(center.reviews.order_by("-created_at")[:20])
        return center


class SuggestView(APIView):
    """Qidiruv tagida chiqadigan takliflar: kurslar va markazlar. ?q=sat"""
    LIMIT = 5

    def get(self, request):
        q = (request.query_params.get("q") or "").strip()[:100]
        if not q:
            return Response({"courses": [], "centers": []})

        active = Q(centers__is_active=True)
        # Bir xil nomli kurslar (har markazda alohida qator) bitta taklifga birlashtiriladi
        groups = {}
        rows = Course.objects.filter(centers__is_active=True).values_list("name", "alternative_names", "centers")
        for name, alt, center_id in rows:
            if not text_matches(q, name, alt):
                continue
            g = groups.setdefault(normalize(name), {"names": Counter(), "centers": set()})
            g["names"][name] += 1
            g["centers"].add(center_id)
        courses = [
            {"type": "course", "key": key, "name": g["names"].most_common(1)[0][0], "center_count": len(g["centers"])}
            for key, g in groups.items()
        ]
        ids = search_center_ids(q) or set()
        centers = [
            {"type": "center", "id": c.id, "name": c.name, "address": c.address,
             "rating": round(c.rating_value or 0, 1), "latitude": c.latitude, "longitude": c.longitude}
            for c in annotated_centers().filter(pk__in=ids).order_by("-rating_value", "name")[: self.LIMIT]
        ]
        courses.sort(key=lambda x: -x["center_count"])
        return Response({"courses": courses[: self.LIMIT], "centers": centers})
