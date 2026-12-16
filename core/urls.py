from django.urls import path, include
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    RegisterView, LoginView, MeView, UserSearchView,
    ContactViewSet, ChatViewSet, MessageViewSet,
)

router = DefaultRouter()
router.register('contacts', ContactViewSet, basename='contacts')
router.register('chats', ChatViewSet, basename='chats')
router.register('messages', MessageViewSet, basename='messages')

urlpatterns = [
    path('auth/register/', RegisterView.as_view(), name='register'),
    path('auth/login/', LoginView.as_view(), name='login'),
    path('auth/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
    path('me/', MeView.as_view(), name='me'),
    path('users/search/', UserSearchView.as_view(), name='user_search'),
    path('', include(router.urls)),
]