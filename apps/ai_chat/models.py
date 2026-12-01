from django.db import models
from django.contrib.auth.models import User


class Conversation(models.Model):
    """One chat thread. The sidebar history lists these."""
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='conversations')
    title = models.CharField(max_length=80, default='New chat')
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']

    def __str__(self):
        return f"{self.user.username} - {self.title}"


class ChatLog(models.Model):
    user = models.ForeignKey(User, on_delete=models.CASCADE)
    # null=True keeps chats saved before this change working
    conversation = models.ForeignKey(
        Conversation, on_delete=models.CASCADE,
        null=True, blank=True, related_name='messages'
    )
    message = models.TextField()
    response = models.TextField()
    is_blocked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f"{self.user.username} - {self.created_at}"