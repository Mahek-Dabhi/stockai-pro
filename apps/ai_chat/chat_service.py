import os
from datetime import datetime

import pytz
from groq import Groq

from .guardrail import is_stock_related

client = Groq(api_key=os.getenv('GROQ_API_KEY'))

# Groq retires models from time to time. Change GROQ_MODEL in .env (or on
# Render) instead of editing code. Current list: console.groq.com/docs/models
MODEL = os.getenv('GROQ_MODEL', 'openai/gpt-oss-120b')

SYSTEM_PROMPT = """You are StockAI Pro Assistant, an expert stock market analyst for Indian markets (NSE/BSE).

You ONLY answer questions related to:
- Stock markets (NSE, BSE, Sensex, Nifty)
- Individual stocks and companies
- Trading strategies and techniques
- Investment advice and portfolio management
- Financial metrics (PE ratio, EPS, RSI, etc.)
- Market news and analysis
- Mutual funds and ETFs
- Indian economy and RBI policies

If a question is not about these topics, politely refuse.
Keep responses concise, clear and actionable.
Always mention risks when giving investment advice.
Format numbers in Indian style (Lakhs, Crores).
"""

BLOCK_MESSAGE = (
    "I am designed to answer only stock market related queries. "
    "Please ask me about stocks, trading, investments, or financial markets!"
)

# ── Live context ──────────────────────────────────────────────────────────────
# The model's training data has a cutoff, so we pass in today's date and the
# latest prices the app already has. Only the six dashboard stocks are looked
# up, which keeps Alpha Vantage usage inside the dashboard's cached quota.
SYMBOL_KEYWORDS = {
    'reliance': 'RELIANCE',
    'tcs': 'TCS',
    'hdfc': 'HDFCBANK',
    'infosys': 'INFY',
    'infy': 'INFY',
    'icici': 'ICICIBANK',
    'wipro': 'WIPRO',
}

MAX_HISTORY_MESSAGES = 12   # previous messages sent to the model
MAX_FOLLOWUP_WORDS = 8      # short follow-ups ("why?") allowed once a chat is on topic


def build_live_context(message):
    """Return a short block of current prices for stocks named in the message."""
    q = message.lower()
    symbols = []
    for keyword, symbol in SYMBOL_KEYWORDS.items():
        if keyword in q and symbol not in symbols:
            symbols.append(symbol)
    if not symbols:
        return ''

    try:
        from apps.dashboard.api_service import get_stock_data
    except Exception:
        return ''

    lines = []
    for symbol in symbols[:3]:
        try:
            d = get_stock_data(symbol)
        except Exception:
            d = None
        if d:
            lines.append(
                f"{symbol} ({d['name']}): latest close Rs {d['price']}, "
                f"change {d['change']} ({d['change_pct']}%), "
                f"day high {d['high']}, day low {d['low']}, volume {d['volume']}"
            )
    if not lines:
        return ''
    return (
        "Latest daily market data from this app. Use it instead of guessing prices:\n"
        + "\n".join(lines)
    )


def get_ai_response(user_message, history=None):
    """
    history: earlier messages of this chat as
             [{'role': 'user'|'assistant', 'content': '...'}, ...]
    Returns a dict with response, is_blocked and, on failure, is_error=True.
    """
    history = history or []

    on_topic = is_stock_related(user_message)
    short_followup = bool(history) and len(user_message.split()) <= MAX_FOLLOWUP_WORDS
    if not (on_topic or short_followup):
        return {'response': BLOCK_MESSAGE, 'is_blocked': True}

    today = datetime.now(pytz.timezone('Asia/Kolkata')).strftime('%d %B %Y')
    system = (
        SYSTEM_PROMPT
        + f"\nToday's date is {today} (IST). Your training data may be out of date, "
          "so say so when you are unsure about recent events."
    )
    live = build_live_context(user_message)
    if live:
        system += "\n\n" + live

    messages = [{"role": "system", "content": system}]
    messages += history[-MAX_HISTORY_MESSAGES:]
    messages.append({"role": "user", "content": user_message})

    try:
        response = client.chat.completions.create(
            model=MODEL,
            messages=messages,
            # Newer models reason before answering, and that counts toward
            # the limit, so keep this well above 500.
            max_tokens=1500,
            temperature=0.7,
        )
        text = (response.choices[0].message.content or '').strip()
        if not text:
            return {
                'response': 'The AI returned an empty answer. Please ask again.',
                'is_blocked': False,
                'is_error': True,
            }
        return {'response': text, 'is_blocked': False}
    except Exception as e:
        print(f"[chat_service] Groq error with model {MODEL}: {e}")
        return {
            'response': (
                'The AI service could not answer. Check GROQ_API_KEY and GROQ_MODEL '
                'in your settings, then try again.'
            ),
            'is_blocked': False,
            'is_error': True,
        }