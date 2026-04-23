# TODO — Menu Extraction Engine

## Step 1. Окружение
- [x] Создать `requirements.txt`: `instructor`, `pydantic`, `pymupdf`, `google-genai`, `anthropic`, `openai`, `python-dotenv`
- [x] Создать `.env.example` с `LLM_PROVIDER`, `LLM_MODEL`, `GEMINI_API_KEY`, `ANTHROPIC_API_KEY`, `OPENAI_API_KEY`
- [x] `uv venv --python 3.12 .venv` + `uv pip install -r requirements.txt`
- [x] verify: `import instructor, fitz, pydantic, google.genai, anthropic, openai` — ok на 3.12.13

## Step 2. Pydantic-схема
- [x] В `main.py` описать `MenuItem` и `Menu` по PRD
- [x] `price: Optional[float]`, docstrings в `Field(description=...)` для LLM
- [x] verify: `Menu(items=[...])` собирается, `$X` → `None` не падает

## Step 3. PDF → изображения (Vision-First)
- [x] Функция `render_pdf_to_images(path) -> list[bytes]` через PyMuPDF, 300 DPI, PNG
- [x] Поддержка входа уже-изображения (`.png/.jpg`) — без рендера, сразу bytes
- [x] verify: на тестовом PDF получаем N изображений, каждое открывается

## Step 4. Provider-agnostic LLM клиент
- [x] Функция `get_client() -> instructor.Instructor` читает `LLM_PROVIDER` из env
- [x] Ветки: `gemini` (default, model=`gemini-3.1-pro`), `anthropic`, `openai`
- [x] verify: переключение провайдера через env без изменения кода

## Step 5. Извлечение со страницы
- [x] Функция `extract_page(client, image_bytes) -> Menu`
- [x] Промпт: инструкции по edge cases (цены, RTL, колонки, multi-line descriptions, `$X` → None)
- [x] `max_retries=2` через instructor
- [x] verify: на одной странице возвращает валидный `Menu`

## Step 6. Склейка страниц
- [x] Пройти все изображения, собрать `items` в один список
- [x] Автоинкремент `dish_id` если пусто (`item-001`, ...)
- [x] Наследование `category` от последнего непустого header
- [x] verify: multi-page PDF → один массив без дублей ID

## Step 7. Post-processing
- [x] Нормализация цены (стрипать символы валют, `$X` → None)
- [x] Склейка multi-line `description` в одну строку, trim whitespace
- [x] verify: в output.json нет `\n` внутри description, price всегда float/null

## Step 8. CLI
- [x] `argparse`: `input` (позиционный), `-o/--output` (default `output.json`)
- [x] Логирование страниц и предупреждений (пустые страницы)
- [x] Запись массива `MenuItem` (не `{"items": ...}`) в JSON с `ensure_ascii=False`
- [x] verify: `python main.py sample.pdf -o out.json` создаёт корректный JSON

## Step 9. Тест на реальных данных
- [x] `samples/espn_bet.pdf` (2 стр., US sports-bar menu) → `samples/espn_bet.json`: 90 items, 17 категорий, currency=USD, 50 позиций с `price.amount=null` (drinks с `$X`-плейсхолдером), описания склеены (0 `\n`, 0 двойных пробелов), dish_id автоинкрементирован (на меню ID не печатаются).
- [x] Покрытые edge cases: `$X` → null, currency-symbol → ISO ("USD"), multi-line descriptions склейка, наследование category от section header, автоинкремент dish_id.
- [ ] Не покрыто (нет подходящих образцов): 2-колоночный layout, RTL (арабский/иврит), нелатинские currency symbols (€/₴/£/¥), locale-формат `1.234,50`, unit-цены (`per kg`, `glass/bottle`), printed dish_id, image-only сканы. Оставлено открытым — требуется дополнительный sample-набор.
