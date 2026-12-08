from django.urls import path

from django.contrib.auth.views import LogoutView

from . import views, market, chat, profile

from .category_suggestions import suggest

urlpatterns = [
    path('market/category-suggestion/', suggest, name='category_suggestion'),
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
