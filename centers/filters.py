import django_filters

from .models import Center
from .search import course_ids_for_key, search_center_ids


class CenterFilter(django_filters.FilterSet):
    course = django_filters.CharFilter(method="filter_course")
    q = django_filters.CharFilter(method="filter_q")

    class Meta:
        model = Center
        fields = ["course", "q"]

    def filter_course(self, queryset, name, value):
        ids = course_ids_for_key(value)
        return queryset.filter(courses__id__in=ids).distinct()

    def filter_q(self, queryset, name, value):
        ids = search_center_ids(value)
        if ids is None:
            return queryset
        return queryset.filter(pk__in=ids)
