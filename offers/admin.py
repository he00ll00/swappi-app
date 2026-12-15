from django.contrib import admin

from .models import Meetup, Message, Offer, Rating


class MessageInline(admin.TabularInline):
    model = Message
    extra = 0


@admin.register(Offer)
class OfferAdmin(admin.ModelAdmin):
    list_display = ("listing", "buyer", "offer_type", "amount", "status", "created_at")
    list_filter = ("status", "offer_type")
    inlines = [MessageInline]


@admin.register(Meetup)
class MeetupAdmin(admin.ModelAdmin):
    list_display = ("offer", "location", "scheduled_at", "status", "buyer_confirmed", "seller_confirmed")
    list_filter = ("status", "location")


@admin.register(Rating)
class RatingAdmin(admin.ModelAdmin):
    def has_change_permission(self, request, obj=None):
        return False

    list_display = ("ratee", "rater", "stars", "created_at")
