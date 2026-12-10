from django.shortcuts import render, redirect
from django.contrib.auth import login
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.decorators import login_required
from .engine import get_or_create_character, process_user_message, handle_quick_action

def index(request):
    # Если пользователь не вошёл — показываем гостевую страницу с кнопкой "Войти"
    if not request.user.is_authenticated:
        return render(request, 'companion/index.html', {'is_guest': True})

    state = get_or_create_character(request.user)
    messages = request.user.messages.all()
    logs = request.user.adaptation_logs.all()[:8]  # Последние 8 изменений

    context = {
        'is_guest': False,
        'state': state,
        'emotion': state.get_emotion(),
        'activity': state.get_current_activity(),
        'messages': messages,
        'logs': logs,
    }
    return render(request, 'companion/index.html', context)

def register_view(request):
    if request.user.is_authenticated:
        return redirect('index')

    if request.method == 'POST':
        form = UserCreationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            get_or_create_character(user)
            return redirect('index')
    else:
        form = UserCreationForm()

    return render(request, 'companion/register.html', {'form': form})

@login_required
def send_message(request):
    if request.method == 'POST':
        text = request.POST.get('text', '').strip()
        if text:
            process_user_message(request.user, text)
    return redirect('index')

@login_required
def quick_action(request, action_type):
    if request.method == 'POST':
        handle_quick_action(request.user, action_type)
    return redirect('index')
