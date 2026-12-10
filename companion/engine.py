import os
import re
import random
from .models import CharacterState, Message, AdaptationLog

try:
    from google import genai
    HAS_GENAI = True
except ImportError:
    HAS_GENAI = False

def clamp(value, min_val=0, max_val=100):
    return max(min_val, min(max_val, value))

def get_or_create_character(user):
    state, created = CharacterState.objects.get_or_create(user=user)
    if created:
        AdaptationLog.objects.create(
            user=user,
            action_description="Инициализация персонажа",
            delta_text="Настроение: 60, Энергия: 80, Доверие: 30"
        )
        Message.objects.create(
            user=user,
            sender='bot',
            text=(
                f"Привет, {user.username}! Я Макс — цифровой бариста и инди-разработчик. "
                f"Сейчас у меня {state.virtual_hour}:00, я {state.get_current_activity().lower()}. "
                f"Расскажи немного о себе или угости меня кофе!"
            )
        )
    return state

def extract_facts(text, state):
    new_facts = []
    lower_text = text.lower()

    patterns = [
        (r"меня зовут\s+([а-яёa-z0-9_-]+)", "Имя: {}"),
        (r"я люблю\s+([а-яёa-z0-9\s-]{2,25})", "Любит: {}"),
        (r"я работаю\s+([а-яёa-z0-9\s-]{2,25})", "Работает: {}"),
        (r"мне нравится\s+([а-яёa-z0-9\s-]{2,25})", "Нравится: {}"),
    ]

    for pattern, template in patterns:
        match = re.search(pattern, lower_text)
        if match:
            extracted = match.group(1).strip().capitalize()
            fact = template.format(extracted)
            if fact not in state.learned_facts:
                state.learned_facts.append(fact)
                new_facts.append(fact)

    return new_facts

def process_user_message(user, text):
    state = get_or_create_character(user)
    Message.objects.create(user=user, sender='user', text=text)

    lower = text.lower()
    mood_delta = 0
    trust_delta = 0
    energy_delta = -2
    reasons = []

    positive_words = ["привет", "спасибо", "круто", "молодец", "отлично", "класс", "супер", "помочь", "друг", "братик"]
    negative_words = ["дурак", "глупый", "скучно", "отстань", "плохо", "бесишь", "тупой"]
    tech_words = ["python", "django", "код", "программирование", "сайт", "кофе", "игр"]

    if any(w in lower for w in positive_words):
        mood_delta += 8
        trust_delta += 5
        reasons.append("дружелюбный тон")

    if any(w in lower for w in negative_words):
        mood_delta -= 15
        trust_delta -= 10
        reasons.append("негатив или грубость")

    if any(w in lower for w in tech_words):
        mood_delta += 5
        trust_delta += 7
        reasons.append("общие интересы (код/кофе)")

    new_facts = extract_facts(text, state)
    if new_facts:
        trust_delta += 10
        reasons.append(f"запомнил: {', '.join(new_facts)}")

    if not reasons:
        trust_delta += 2
        reasons.append("поддержание диалога")

    state.mood = clamp(state.mood + mood_delta)
    state.trust = clamp(state.trust + trust_delta)
    state.energy = clamp(state.energy + energy_delta)
    state.save()

    delta_parts = []
    if mood_delta != 0:
        delta_parts.append(f"Настроение {mood_delta:+d}")
    if trust_delta != 0:
        delta_parts.append(f"Доверие {trust_delta:+d}")
    if energy_delta != 0:
        delta_parts.append(f"Энергия {energy_delta:+d}")

    AdaptationLog.objects.create(
        user=user,
        action_description=f"Сообщение пользователя ({', '.join(reasons)})",
        delta_text=", ".join(delta_parts)
    )

    reply = generate_ai_or_fallback_reply(user, state, text, new_facts)
    Message.objects.create(user=user, sender='bot', text=reply)

def generate_ai_or_fallback_reply(user, state, user_text, new_facts):
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()

    # 1. Если задан ключ GEMINI_API_KEY — генерируем живой ответ через Gemini
    if HAS_GENAI and api_key:
        try:
            client = genai.Client(api_key=api_key)
            recent_msgs = list(user.messages.all())[-6:]
            history_str = "\n".join(
                [f"{'Пользователь' if m.sender == 'user' else 'Макс'}: {m.text}" for m in recent_msgs]
            )
            facts_str = ", ".join(state.learned_facts) if state.learned_facts else "пока ничего не известно"

            system_prompt = (
                f"Ты — Макс, живой виртуальный собеседник, инди-разработчик и любитель кофе. "
                f"Отвечай коротко (1-3 предложения), живо и естественно на русском языке, без канцелярита.\n"
                f"Твоё текущее состояние:\n"
                f"- Настроение: {state.mood}/100 ({state.get_emotion()['label']}). Если < 30, отвечай сухо и раздражённо.\n"
                f"- Энергия: {state.energy}/100. Если < 20, зевай, жалуйся на усталость и проси кофе.\n"
                f"- Доверие к собеседнику: {state.trust}/100. Если > 60, общайся как близкий друг.\n"
                f"- Твоё текущее время и занятие: {state.virtual_hour}:00, ты {state.get_current_activity().lower()}.\n"
                f"- Факты, которые ты запомнил о собеседнике: {facts_str}.\n"
                f"История последних сообщений:\n{history_str}\n"
                f"Ответь на последнее сообщение пользователя от лица Макса:"
            )

            response = client.models.generate_content(
                model="gemini-3.5-flash-lite",
                contents=system_prompt,
            )

            if response and response.text:
                return response.text.strip()
        except Exception as e:
            # Если сеть недоступна или ключ невалидный — плавно переходим на локальный движок
            print(f"[Fallback activated]: {e}")

    # 2. Резервный локальный движок (работает без интернета и API-ключа)
    return generate_fallback_reply(state, user_text.lower(), new_facts)

def generate_fallback_reply(state, lower_text, new_facts):
    if state.energy < 20:
        return "Зевает... Извини, у меня совсем села батарейка. Угости меня кофе или промотай время до утра!"
    if state.mood < 25:
        return "Хм. Мне сейчас не очень хочется болтать. Давай сменим тон, ладно?"
    if new_facts:
        return f"О, записал себе в память ({', '.join(new_facts)})! Приятно узнавать тебя ближе."

    fact_hint = f" Кстати, я помню: {random.choice(state.learned_facts)}." if (state.learned_facts and state.trust >= 40) else ""
    return random.choice([
        f"Интересно! Сейчас {state.virtual_hour}:00, я как раз отвлёкся от дел ({state.get_current_activity().lower()}).{fact_hint}",
        f"Понял тебя! У меня настроение сейчас на {state.mood}/100.{fact_hint} Расскажи, что у тебя нового?"
    ])

def handle_quick_action(user, action_type):
    state = get_or_create_character(user)

    if action_type == "coffee":
        state.energy = clamp(state.energy + 20)
        state.mood = clamp(state.mood + 10)
        state.trust = clamp(state.trust + 5)
        state.save()

        AdaptationLog.objects.create(
            user=user,
            action_description="Действие: Угостить кофе ☕",
            delta_text="Энергия +20, Настроение +10, Доверие +5"
        )
        Message.objects.create(
            user=user,
            sender='bot',
            text="Ооо, свежий эспрессо! Сразу чувствую прилив сил, спасибо огромное! ☕"
        )

    elif action_type == "time_skip":
        state.virtual_hour = (state.virtual_hour + 3) % 24
        if 0 <= state.virtual_hour < 8:
            energy_change = +25
            note = "Персонаж немного поспал"
        else:
            energy_change = -15
            note = "Прошло 3 часа активности"

        state.energy = clamp(state.energy + energy_change)
        state.save()

        AdaptationLog.objects.create(
            user=user,
            action_description=f"Перемотка времени (+3 ч → {state.virtual_hour}:00)",
            delta_text=f"Энергия {energy_change:+d} ({note})"
        )
        Message.objects.create(
            user=user,
            sender='bot',
            text=f"Прошло 3 часа. На часах {state.virtual_hour}:00 — сейчас я {state.get_current_activity().lower()}."
        )

    elif action_type == "reset":
        state.mood = 60
        state.energy = 80
        state.trust = 30
        state.virtual_hour = 10
        state.learned_facts = []
        state.save()

        Message.objects.filter(user=user).delete()
        AdaptationLog.objects.filter(user=user).delete()

        AdaptationLog.objects.create(
            user=user,
            action_description="Полный сброс состояния персонажа",
            delta_text="Параметры возвращены к 60 / 80 / 30"
        )
        Message.objects.create(
            user=user,
            sender='bot',
            text="Память и параметры сброшены! Давай начнём знакомство с чистого листа. Привет!"
        )
