from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from .models import (
    User,
    SocialAccount,
    Contact,
    Chat,
    ChatParticipant,
    Message,
    MessageStatus,
)

# Register your models here.
@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ('owner', 'contact_user', 'status', 'created_at')
    list_filter = ('status',)
    search_fields = ('owner__email', 'contact_user__email')

@admin.register(Chat)
class ChatAdmin(admin.ModelAdmin):
    list_display = ('id', 'type', 'title', 'created_by', 'updated_at')
    list_filter = ('type',)

@admin.register(ChatParticipant)
class ChatParticipantAdmin(admin.ModelAdmin):
    list_display = ('chat', 'user', 'is_admin', 'joined_at')

@admin.register(Message)
class MessageAdmin(admin.ModelAdmin):
    list_display = ('id', 'chat', 'sender', 'message_type', 'created_at')
    list_filter = ('message_type',)
    search_fields = ('content',)

@admin.register(MessageStatus)
class MessageStatusAdmin(admin.ModelAdmin):
    list_display = ('message', 'user', 'delivered_at', 'read_at')

