import json

from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .chat_service import get_ai_response
from .models import ChatLog, Conversation

MAX_HISTORY_TURNS = 6   # question/answer pairs sent back to the model


def build_history(conversation):
    """Earlier messages of this chat, oldest first, in the format Groq expects."""
    if conversation is None:
        return []
    logs = (
        conversation.messages
        .filter(is_blocked=False)
        .order_by('-created_at')[:MAX_HISTORY_TURNS]
    )
    messages = []
    for log in reversed(list(logs)):
        messages.append({'role': 'user', 'content': log.message})
        messages.append({'role': 'assistant', 'content': log.response})
    return messages


@login_required
def chat_view(request, conversation_id=None):
    """/chat/ opens a new empty chat. /chat/c/<id>/ reopens a saved one."""
    conversations = Conversation.objects.filter(user=request.user)[:50]
    active = None
    chats = []
    if conversation_id is not None:
        active = get_object_or_404(Conversation, pk=conversation_id, user=request.user)
        chats = active.messages.order_by('created_at')
    return render(request, 'ai_chat/chat.html', {
        'chats': chats,
        'conversations': conversations,
        'active_conversation': active,
    })


@login_required
def chat_api(request):
    if request.method != 'POST':
        return JsonResponse({'error': 'Invalid method'}, status=405)

    try:
        data = json.loads(request.body)
    except ValueError:
        return JsonResponse({'error': 'Invalid request'}, status=400)

    message = (data.get('message') or '').strip()
    if not message:
        return JsonResponse({'error': 'Empty message'}, status=400)

    conversation = None
    conversation_id = data.get('conversation_id')
    if conversation_id:
        try:
            conversation = Conversation.objects.get(pk=conversation_id, user=request.user)
        except (Conversation.DoesNotExist, ValueError, TypeError):
            return JsonResponse({'error': 'This chat no longer exists. Start a new chat.'}, status=404)

    result = get_ai_response(message, build_history(conversation))

    # Failed calls are shown to the user but not saved, so a retry is clean
    # and the error text never ends up in the model's context.
    if result.get('is_error'):
        return JsonResponse(result)

    new_conversation = conversation is None
    if new_conversation:
        title = message if len(message) <= 40 else message[:40].rstrip() + '…'
        conversation = Conversation.objects.create(user=request.user, title=title)

    ChatLog.objects.create(
        user=request.user,
        conversation=conversation,
        message=message,
        response=result['response'],
        is_blocked=result['is_blocked'],
    )
    conversation.save(update_fields=['updated_at'])   # moves it to the top of history

    result.update({
        'conversation_id': conversation.id,
        'title': conversation.title,
        'new_conversation': new_conversation,
    })
    return JsonResponse(result)


@login_required
@require_POST
def delete_conversation(request, conversation_id):
    conversation = get_object_or_404(Conversation, pk=conversation_id, user=request.user)
    conversation.delete()   # its messages are deleted with it
    return redirect('ai_chat')