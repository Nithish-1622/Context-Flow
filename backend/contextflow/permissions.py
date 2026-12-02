from django.conf import settings
from rest_framework.permissions import BasePermission


class IsAuthenticatedOrDebugGuest(BasePermission):
    def has_permission(self, request, view):
        return request.user.is_authenticated or settings.DEBUG
