import os
import pytest
from bs4 import BeautifulSoup

def test_html_missing_cancel_button():
    """
    Доказывает баг Missing cancel button: парсит index.html и проверяет,
    что в статус-оверлее (#status-indicator) отсутствует кнопка отмены.
    """
    html_path = r"C:\Users\1\Desktop\roomai\frontend\index.html"
    assert os.path.exists(html_path), "index.html not found"

    with open(html_path, "r", encoding="utf-8") as f:
        soup = BeautifulSoup(f.read(), "html.parser")

    status_indicator = soup.find(id="status-indicator")
    assert status_indicator is not None, "Element #status-indicator not found"

    # Ищем любые кнопки или интерактивные элементы для отмены внутри статус-бокса
    buttons = status_indicator.find_all("button")
    links = status_indicator.find_all("a")
    
    # Доказываем, что кнопок или ссылок отмены нет
    cancel_elements = [b for b in buttons + links if "отмена" in b.text.lower() or "cancel" in b.text.lower() or "cancel" in str(b.get("id", ""))]
    
    assert len(cancel_elements) > 0, "No cancel elements found inside #status-indicator"
