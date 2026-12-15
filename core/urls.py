from django.urls import path

from django.contrib.auth.views import LogoutView

from . import views, market, chat, profile

from .category_suggestions import suggest

from django.views.generic import TemplateView
from . import student_auth

urlpatterns = [
    path("register/email/", student_auth.verify_email, name="verify_email"),
    path("register/email/confirm/<str:token>/", student_auth.confirm_email, name="confirm_email"),
    path("password/reset/", student_auth.StudentResetView.as_view(), name="reset_password"),
    path("password/reset/sent/", TemplateView.as_view(template_name="core/recovery.html",
         extra_context={"heading": "Check your inbox", "detail": "If this email belongs to a student account, a reset link will arrive shortly."}), name="reset_sent"),
    path("password/reset/complete/", TemplateView.as_view(template_name="core/recovery.html",
         extra_context={"heading": "Password updated", "detail": "Sign in with your new password."}), name="reset_complete"),
    path("password/reset/<uidb64>/<token>/", student_auth.StudentResetConfirmView.as_view(), name="reset_confirm"),
    path('market/category-suggestion/', suggest, name='category_suggestion'),
    path("market/shops/", market.search_shops, name="search_shops"),
    path("students/<int:pk>/follow/", market.follow_shop, name="follow_shop"),
    path("access/", views.restriction, name="restriction"),
    path("deactivate/", views.deactivate, name="deactivate"),
    path("students/<int:pk>/connections/<str:group>/", market.connections, name="connections"),
    path("listings/<int:pk>/renew/", market.renew, name="renew"),
    path("reviews/<int:pk>/report/", market.report_review, name="report_review"),
    path("messages/<int:pk>/safety/", chat.safety, name="safety"),
    path('profile/', market.shop, name='my_shop'),
    path('students/<int:pk>/', market.shop, name='student_shop'),
    path('market/publish/', market.publish, name='publish'),
    path('market/listings/<int:pk>/<str:action>/', market.listing_action),
    path('market/offers/<int:pk>/', market.deal_action),
    path('market/offers/<int:pk>/handover/', market.handover_photo),
    path('', views.splash, name='splash'),
    path('login/', views.StudentLoginView.as_view(), name='login'),
    path('register/', views.register, name='register'),
    path('register/enrollment/', views.enrollment, name='enrollment'),
    path('logout/', LogoutView.as_view(next_page='login'), name='logout'),
    path('following/', market.following, name='following'),
    path('discover/', views.discover, name='discover'),
    path('offers/', views.offers, name='offers'),
    path('my-listings/', views.my_listings, name='my_listings'),
    path('saved/', views.saved, name='saved'),
    path('matches/', views.matches, name='matches'),
    path('listings/<int:pk>/', market.product, name='product'),
    path('listings/<int:pk>/edit/', market.edit_listing, name='edit_listing'),
    path('settings/', profile.settings_page, name='settings'),
    path('notifications/', market.notifications, name='notifications'),
    path('ping/', chat.ping),
    path('messages/', chat.inbox, name='inbox'),
    path('messages/<int:pk>/', chat.inbox, name='chat'),
    path('market/offers/<int:pk>/messages/', chat.poll),
    path('market/offers/<int:pk>/message/', chat.send),
    path('listings/new/', views.create_listing, name='create_listing'),
]
