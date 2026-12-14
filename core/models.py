from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.utils import timezone
from django.core.validators import validate_email
from django.core.exceptions import ValidationError


class UserManager(BaseUserManager):
    def create_user(self, email, name, password=None, **extra_fields):
        if not email:
            raise ValueError('Email обязателен')
        email = self.normalize_email(email)
        try:
            validate_email(email)
        except ValidationError:
            raise ValueError('Некорректный email')

        user = self.model(email=email, name=name, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, name, password=None, **extra_fields):
        extra_fields.setdefault('is_staff', True)
        extra_fields.setdefault('is_superuser', True)
        return self.create_user(email, name, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    email = models.EmailField(
        unique=True,
        max_length=255,
        verbose_name='Email',
        error_messages={'unique': 'Пользователь с таким email уже существует.'}
    )
    name = models.CharField(max_length=150, verbose_name='Имя')
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    date_joined = models.DateTimeField(default=timezone.now)

    groups = models.ManyToManyField(
        'auth.Group',
        verbose_name='Группы',
        blank=True,
        related_name='core_user_set',
        related_query_name='core_user',
    )
    user_permissions = models.ManyToManyField(
        'auth.Permission',
        verbose_name='Права',
        blank=True,
        related_name='core_user_permission_set',
        related_query_name='core_user',
    )

    objects = UserManager()

    USERNAME_FIELD = 'email'
    REQUIRED_FIELDS = ['name']

    class Meta:
        verbose_name = 'Пользователь'
        verbose_name_plural = 'Пользователи'

    def __str__(self):
        return self.email


class SocialAccount(models.Model):
    class Provider(models.TextChoices):
        FACEBOOK = 'facebook', 'Facebook'
        GOOGLE = 'google', 'Google'
        APPLE = 'apple', 'Apple'

    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='social_accounts'
    )
    provider = models.CharField(max_length=20, choices=Provider.choices, verbose_name='Провайдер')
    provider_user_id = models.CharField(max_length=255, verbose_name='ID в провайдере')
    access_token = models.TextField(blank=True, null=True)
    refresh_token = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('provider', 'provider_user_id')
        verbose_name = 'Социальный аккаунт'
        verbose_name_plural = 'Социальные аккаунты'

    def __str__(self):
        return f'{self.user.email} — {self.provider}'



class Contact(models.Model):

    class Status(models.TextChoices):
        PENDING = 'pending', 'Ожидает подтверждения'
        ACCEPTED = 'accepted', 'Принят'
        BLOCKED = 'blocked', 'Заблокирован'

    owner = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='contacts'
    )    
    contact_user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='contact_of'
    )
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.ACCEPTED
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = ('owner', 'contact_user')
        verbose_name = 'Контакт'
        verbose_name_plural = 'Контакты'

    def __str__(self):
        return f'{self.owner.email} → {self.contact_user.email}'

class Chat(models.Model):
   
    class Type(models.TextChoices):
        PRIVATE = 'private', 'Личный'
        GROUP = 'group', 'Групповой'

    type = models.CharField(
        max_length=20,
        choices=Type.choices,
        default=Type.PRIVATE
    )
    title = models.CharField(max_length=255, blank=True, null=True, verbose_name='Название (для группы)')
    avatar = models.ImageField(upload_to='chat_avatars/', blank=True, null=True)
    created_by = models.ForeignKey(
        User,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name='created_chats'
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = 'Чат'
        verbose_name_plural = 'Чаты'
        ordering = ('-updated_at',)

    def __str__(self):
        return self.title or f'Chat #{self.pk}'


class ChatParticipant(models.Model):
    chat = models.ForeignKey(
        Chat,
        on_delete=models.CASCADE,
        related_name='participants'
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='chat_participations'
    )
    joined_at = models.DateTimeField(auto_now_add=True)
    is_admin = models.BooleanField(default=False)

    class Meta:
        unique_together = ('chat', 'user')
        verbose_name = 'Участник чата'
        verbose_name_plural = 'Участники чата'

    def __str__(self):
        return f'{self.user.email} в {self.chat}'

        
class Message(models.Model):
    class Type(models.TextChoices):
        TEXT = 'text', 'Текст'
        IMAGE = 'image', 'Изображение'
        FILE = 'file', 'Файл'
        SYSTEM = 'system', 'Системное'

    chat = models.ForeignKey(
        Chat,
        on_delete=models.CASCADE,
        related_name='messages'
    )
    sender = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='messages'
    )
    content = models.TextField(blank=True)
    message_type = models.CharField(
        max_length=20,
        choices=Type.choices,
        default=Type.TEXT
    )
    attachment = models.FileField(upload_to='attachments/', blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        verbose_name = 'Сообщение'
        verbose_name_plural = 'Сообщения'
        ordering = ('created_at',)
        indexes = [
            models.Index(fields=['chat', 'created_at']),
        ]

    def __str__(self):
        return f'{self.sender.email}: {self.content[:30]}'


class MessageStatus(models.Model):
    """
    Статус прочтения/доставки сообщения для каждого пользователя.
    Нужен для галочек "доставлено / прочитано".
    """
    message = models.ForeignKey(
        Message,
        on_delete=models.CASCADE,
        related_name='statuses'
    )
    user = models.ForeignKey(
        User,
        on_delete=models.CASCADE,
        related_name='message_statuses'
    )
    delivered_at = models.DateTimeField(null=True, blank=True)
    read_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        unique_together = ('message', 'user')
        verbose_name = 'Статус сообщения'
        verbose_name_plural = 'Статусы сообщений'

    def __str__(self):
        return f'{self.message_id} → {self.user.email}'

