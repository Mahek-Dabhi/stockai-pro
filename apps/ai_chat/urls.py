from django.urls import path
from . import views

urlpatterns = [
    path('', views.chat_view, name='ai_chat'),
    path('c/<int:conversation_id>/', views.chat_view, name='chat_conversation'),
    path('c/<int:conversation_id>/delete/', views.delete_conversation, name='chat_delete'),
    path('api/', views.chat_api, name='chat_api'),
]