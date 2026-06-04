import json
import os
from typing import Optional
from db import get_setting, update_setting

TRANSLATIONS_DIR = "translations"
DEFAULT_LANG = "ru"
SUPPORTED_LANGS = ["ru", "en", "de", "es", "fr", "it", "pt", "zh"]

_lang_cache = {}
_user_lang_cache = {}

def load_translations(lang: str) -> dict:
    """Загружает JSON-файл с переводами для указанного языка."""
    if lang not in SUPPORTED_LANGS:
        lang = DEFAULT_LANG
    file_path = os.path.join(TRANSLATIONS_DIR, f"{lang}.json")
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            _lang_cache[lang] = json.load(f)
    except FileNotFoundError:
        with open(os.path.join(TRANSLATIONS_DIR, f"{DEFAULT_LANG}.json"), "r", encoding="utf-8") as f:
            _lang_cache[lang] = json.load(f)
    return _lang_cache[lang]

def get_translation(key: str, user_id: Optional[int] = None, lang: Optional[str] = None) -> str:
    """Возвращает строку по ключу на нужном языке."""
    if lang is None and user_id is not None:
        lang = _user_lang_cache.get(user_id)
        if lang is None:
            lang = get_setting(f"lang_{user_id}") or DEFAULT_LANG
            _user_lang_cache[user_id] = lang
    if lang is None:
        lang = DEFAULT_LANG
    translations = _lang_cache.get(lang)
    if translations is None:
        translations = load_translations(lang)
    return translations.get(key, key)

def set_user_language(user_id: int, lang: str):
    """Сохраняет выбранный язык пользователя в БД и обновляет кэш."""
    update_setting(f"lang_{user_id}", lang)
    _user_lang_cache[user_id] = lang