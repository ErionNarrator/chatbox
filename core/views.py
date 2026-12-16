from rest_framework import viewsets, status, generics
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.tokens import RefreshToken
from django.db.models import Q
from django.utils import timezone

from .models import User, Contact, Chat, ChatParticipant, Message, MessageStatus
from .serializers import (
    RegisterSerializer, LoginSerializer, UserSerializer,
    ContactSerializer, ChatSerializer, ChatCreateSerializer,
    MessageSerializer, MessageStatusSerializer,
)


def get_tokens_for_user(user):
    refresh = RefreshToken.for_user(user)
    return {'refresh': str(refresh), 'access': str(refresh.access_token)}


class RegisterView(generics.CreateAPIView):
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return Response({
            'user': UserSerializer(user).data,
            'tokens': get_tokens_for_user(user),
        }, status=status.HTTP_201_CREATED)


class LoginView(generics.GenericAPIView):
    permission_classes = [AllowAny]
    serializer_class = LoginSerializer

    def post(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.validated_data['user']
        return Response({
            'user': UserSerializer(user).data,
            'tokens': get_tokens_for_user(user),
        })


class MeView(generics.RetrieveUpdateAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user


class UserSearchView(generics.ListAPIView):
    """Поиск пользователей по email/имени для добавления в контакты."""
    permission_classes = [IsAuthenticated]
    serializer_class = UserSerializer

    def get_queryset(self):
        q = self.request.query_params.get('q', '').strip()
        if not q:
            return User.objects.none()
        return User.objects.filter(
            Q(email__icontains=q) | Q(name__icontains=q)
        ).exclude(id=self.request.user.id)[:20]


class ContactViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]
    serializer_class = ContactSerializer

    def get_queryset(self):
        return Contact.objects.filter(owner=self.request.user).select_related('contact_user')

    def perform_destroy(self, instance):
        instance.delete()

    @action(detail=True, methods=['post'])
    def block(self, request, pk=None):
        contact = self.get_object()
        contact.status = Contact.Status.BLOCKED
        contact.save()
        return Response(ContactSerializer(contact).data)


class ChatViewSet(viewsets.ModelViewSet):
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        return Chat.objects.filter(
            participants__user=self.request.user
        ).distinct().prefetch_related('participants__user')

    def get_serializer_class(self):
        if self.action == 'create':
            return ChatCreateSerializer
        return ChatSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        chat = serializer.save()
        return Response(ChatSerializer(chat, context={'request': request}).data,
                        status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['get'])
    def messages(self, request, pk=None):
        chat = self.get_object()
        qs = chat.messages.select_related('sender').prefetch_related('statuses__user')
        page = self.paginate_queryset(qs) if hasattr(self, 'paginate_queryset') else None
        serializer = MessageSerializer(page or qs, many=True)
        if page is not None:
            return self.get_paginated_response(serializer.data)
        return Response(serializer.data)

    @action(detail=True, methods=['post'])
    def send_message(self, request, pk=None):
        chat = self.get_object()
        data = request.data.copy()
        data['chat'] = chat.id
        serializer = MessageSerializer(data=data, context={'request': request})
        serializer.is_valid(raise_exception=True)
        message = serializer.save(sender=request.user, chat=chat)
        # создаём статусы для всех участников
        for p in chat.participants.exclude(user=request.user):
            MessageStatus.objects.create(message=message, user=p.user)
        return Response(MessageSerializer(message).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=['post'])
    def read_message(self, request, pk=None):
        """Отметить сообщение прочитанным: /chats/{chat_id}/read_message/ {message_id}"""
        chat = self.get_object()
        message_id = request.data.get('message_id')
        if not message_id:
            return Response({'detail': 'message_id обязателен'}, status=400)
        try:
            msg = chat.messages.get(id=message_id)
        except Message.DoesNotExist:
            return Response({'detail': 'Сообщение не найдено'}, status=404)
        status_obj, _ = MessageStatus.objects.get_or_create(message=msg, user=request.user)
        status_obj.read_at = timezone.now()
        if not status_obj.delivered_at:
            status_obj.delivered_at = timezone.now()
        status_obj.save()
        return Response(MessageStatusSerializer(status_obj).data)

    @action(detail=True, methods=['post'])
    def add_participant(self, request, pk=None):
        chat = self.get_object()
        user_id = request.data.get('user_id')
        if not user_id:
            return Response({'detail': 'user_id обязателен'}, status=400)
        if chat.participants.filter(user_id=user_id).exists():
            return Response({'detail': 'Уже участник'}, status=400)
        ChatParticipant.objects.create(chat=chat, user_id=user_id)
        return Response({'detail': 'Добавлен'}, status=201)


class MessageViewSet(viewsets.ReadOnlyModelViewSet):
    """Просмотр/удаление сообщений в чатах пользователя."""
    permission_classes = [IsAuthenticated]
    serializer_class = MessageSerializer

    def get_queryset(self):
        return Message.objects.filter(
            chat__participants__user=self.request.user
        ).select_related('sender').prefetch_related('statuses__user')

    def perform_destroy(self, instance):
        if instance.sender != self.request.user:
            raise PermissionError('Нельзя удалить чужое сообщение')
        instance.delete()