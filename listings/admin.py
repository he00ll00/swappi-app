from django.contrib import admin

from .models import Category, CategoryPrediction, Listing, ListingPhoto, ListingView, SavedItem, WishlistItem


class ListingPhotoInline(admin.TabularInline):
    model = ListingPhoto
    extra = 0


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ("name", "slug", "sort_order")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = ("title", "seller", "category", "listing_type", "price", "status", "created_at")
    list_filter = ("status", "listing_type", "condition", "category")
    search_fields = ("title", "description", "seller__email")
    inlines = [ListingPhotoInline]


admin.site.register(SavedItem)
admin.site.register(WishlistItem)
admin.site.register(ListingView)


@admin.register(CategoryPrediction)
class CategoryPredictionAdmin(admin.ModelAdmin):
    list_display = ("created_at", "title", "suggested_category", "final_category", "version")
    readonly_fields = ("created_at", "user", "title", "description", "suggested_category",
                       "final_category", "version", "listing")

    def has_add_permission(self, request):
        return False
