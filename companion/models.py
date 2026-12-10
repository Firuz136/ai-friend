from django.db import models
from django.contrib.auth.models import User


class CharacterState(models.Model):
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name='character')
    mood = models.IntegerField(default=60)          # Настроение (0 - 100)
    energy = models.IntegerField(default=80)        # Энергия (0 - 100)
    trust = models.IntegerField(default=30)         # Доверие к пользователю (0 - 100)
    virtual_hour = models.IntegerField(default=10)  # Внутреннее время персонажа (0 - 23)
    learned_facts = models.JSONField(default=list)  # Запомненные факты о пользователе

    def get_emotion(self):
        if self.energy < 20:
            return {"label": "Сонный", "emoji": "😴"}
        if self.mood >= 75:
            return {"label": "Воодушевлён", "emoji": "🤩"}
        if self.mood >= 45:
            return {"label": "Спокоен", "emoji": "😊"}
        if self.mood >= 25:
            return {"label": "Устал / Грустит", "emoji": "😔"}
        return {"label": "Раздражён", "emoji": "😠"}

    def get_current_activity(self):
        h = self.virtual_hour
        if 0 <= h < 7:
            return "Спит и видит сны о чистом коде"
        elif 7 <= h < 10:
            return "Просыпается и варит утренний фильтр-кофе"
        elif 10 <= h < 14:
            return "Пишет код и тестирует новые фичи"
        elif 14 <= h < 16:
            return "Обедает и листает статьи про технологии"
        elif 16 <= h < 20:
            return "Работает за ноутбуком под лоу-фай музыку"
        elif 20 <= h < 23:
            return "Отдыхает, читает книгу или играет в инди-игру"
        else:
            return "Готовится ко сну и подводит итоги дня"

    def __str__(self):
        return f"Персонаж для {self.user.username}"


class Message(models.Model):
    SENDER_CHOICES = [
        ('user', 'Пользователь'),
        ('bot', 'Персонаж'),
    ]
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='messages')
    sender = models.CharField(max_length=10, choices=SENDER_CHOICES)
    text = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['created_at']


class AdaptationLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='adaptation_logs')
    action_description = models.CharField(max_length=255)
    delta_text = models.CharField(max_length=100)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
