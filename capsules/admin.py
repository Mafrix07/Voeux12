from django.contrib import admin

from .models import Capsule, Contribution, Recipient, User


class ReadOnlyAdmin(admin.ModelAdmin):
    """L’admin sert à dépanner et à effacer sur demande, pas à écrire ni à lire."""

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False


@admin.register(User)
class UserAdmin(ReadOnlyAdmin):
    list_display = ["email", "name", "is_staff", "created_at"]
    search_fields = ["email", "name"]
    exclude = ["password"]


@admin.register(Capsule)
class CapsuleAdmin(ReadOnlyAdmin):
    list_display = ["title", "creator_name", "created_at", "unlock_at", "notification_sent"]
    list_filter = ["notification_sent"]
    search_fields = ["title", "creator__email"]
    date_hierarchy = "unlock_at"


@admin.register(Contribution)
class ContributionAdmin(ReadOnlyAdmin):
    """Les réponses n’apparaissent jamais ici, même après l’ouverture."""

    list_display = ["display_name", "capsule", "sealed_at", "notified_at"]
    search_fields = ["display_name", "user__email", "capsule__title"]
    fields = ["capsule", "user", "display_name", "sealed_at", "notified_at"]


@admin.register(Recipient)
class RecipientAdmin(ReadOnlyAdmin):
    list_display = ["name", "email", "capsule", "notified_at"]
    search_fields = ["name", "email", "capsule__title"]
