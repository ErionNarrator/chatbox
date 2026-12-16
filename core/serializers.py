from rest_framework import serializers
from django.contrib.auth import authenticate
from django.core.validators import validate_email
from django.core.exceptions import ValidationError as DjangoValidationError
from .models import (
    User, SocialAccount, Contact, Chat, ChatParticipant, Message, MessageStatus
)

class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8) 
    confirm_password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ('email', 'name', 'password', 'confirm_password')

    def validate_email(seft, value):
        try:
            validate_email(value)
        except DjangoValidationError:
            raise serializers.ValidationError('Invalid email address')
        if User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError('Пользователей с таким email уже существует')
        return value.lower()

    def validate(self, attrs):
        if attrs['password'] != attrs['confirm_password']:
            raise serializers.ValidationError({'confirm_password': 'Пароли не совпадают'})
        return attrs

    def create(self, validated_data):
        validated_data.pop('confirm_password')
        return User.objects.create_user(
            email=validated_data['email'],
            name=validated_data['name'],
            password=validated_data['password']
        )

class LoginSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        user = authenticate(email=attrs['email'].lower(), password=attrs['password'])
        if not user:
            raise serializers.ValidationError('Неверный email или пароль')
        if not user.is_active:
            raise serializers.ValidationError('Аккаунт отключён')
        attrs['user'] = user
        return attrs

class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ('id', 'email', 'name', 'date_joined')
        read_only_fields = ('id', 'email', 'date_joined')


class SocialAccountSerializer(serializers.ModelSerializer):
    class Meta:
        model = SocialAccount
        fields = ('id', 'provider', 'provider_user_id', 'created_at')

class ContactSerializer(serializers.ModelSerializer):
    contact_user = UserSerializer(read_only=True)
    contact_user_id = serializers.IntegerField(write_only=True)

    class Meta:
        model = Contact
        fields = ('id', 'contact_user', 'contact_user_id', 'status', 'created_at', 'updated_at')
        read_only_fields = ('id', 'status', 'created_at', 'updated_at')

    def validate_contact_user_id(self, value):
        request = self.context['request']
        if value == request.user.id:
            raise serializers.ValidationError('Нельзя добавить себя в контакты')
        if not User.objects.filter(id=value).exists():
            raise serializers.ValidationError('Пользователь не найден')
        if Contact.objects.filter(owner=request.user, contact_user_id=value).exists():
            raise serializers.ValidationError('Уже в контактах')
        return value

    def create(self, validated_data):
        return Contact.objects.create(
            owner=self.context['request'].user,
            contact_user_id=validated_data['contact_user_id'],
            status=Contact.Status.ACCEPTED,
        )

class ChatParticipantSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)

    class Meta:
        model = ChatParticipant
        fields = ('id', 'user', 'is_admin', 'joined_at')


class ChatSerializer(serializers.ModelSerializer):
    participants = ChatParticipantSerializer(many=True, read_only=True)
    last_message = serializers.SerializerMethodField()

    class Meta:
        model = Chat
        fields = ('id', 'type', 'title', 'avatar', 'created_by', 'created_at', 'updated_at',
                  'participants', 'last_message')
        read_only_fields = ('id', 'created_by', 'created_at', 'updated_at')

    def get_last_message(self, obj):
        msg = obj.messages.order_by('-created_at').first()
        if not msg:
            return None
        return MessageSerializer(msg).data


class ChatCreateSerializer(serializers.ModelSerializer):
    participant_ids = serializers.ListField(
        child=serializers.IntegerField(), write_only=True, allow_empty=False
    )

    class Meta:
        model = Chat
        fields = ('id', 'type', 'title', 'participant_ids')

    def validate_participant_ids(self, value):
        request = self.context['request']
        ids = set(value)
        ids.add(request.user.id)
        users = User.objects.filter(id__in=ids)
        if users.count() != len(ids):
            raise serializers.ValidationError('Некоторые пользователи не найдены')

        if self.initial_data.get('type') == Chat.Type.PRIVATE and len(ids) != 2:
            raise serializers.ValidationError('Личный чат должен содержать ровно 2 участника')

        # Проверка на существующий личный чат
        if self.initial_data.get('type') == Chat.Type.PRIVATE:
            existing = Chat.objects.filter(
                type=Chat.Type.PRIVATE,
                participants__user_id__in=ids
            ).annotate(
                num=serializers.models.Count('participants')
            ).filter(num=2).first()
            if existing:
                raise serializers.ValidationError(
                    {'chat_id': existing.id, 'detail': 'Личный чат уже существует'}
                )
        return list(ids)

    def create(self, validated_data):
        participant_ids = validated_data.pop('participant_ids')
        chat = Chat.objects.create(created_by=self.context['request'].user, **validated_data)
        for uid in participant_ids:
            ChatParticipant.objects.create(
                chat=chat, user_id=uid,
                is_admin=(uid == self.context['request'].user.id)
            )
        return chat

class MessageStatusSerializer(serializers.ModelSerializer):
    user = UserSerializer(read_only=True)

    class Meta:
        model = MessageStatus
        fields = ('id', 'user', 'delivered_at', 'read_at')


class MessageSerializer(serializers.ModelSerializer):
    sender = UserSerializer(read_only=True)
    statuses = MessageStatusSerializer(many=True, read_only=True)

    class Meta:
        model = Message
        fields = ('id', 'chat', 'sender', 'content', 'message_type',
                  'attachment', 'created_at', 'edited_at', 'statuses')
        read_only_fields = ('id', 'chat', 'sender', 'created_at', 'edited_at')

    def validate(self, attrs):
        if attrs.get('message_type') == Message.Type.TEXT and not attrs.get('content'):
            raise serializers.ValidationError({'content': 'Текст не может быть пустым'})
        return attrs
