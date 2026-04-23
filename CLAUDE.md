# AI-Powered Menu Extraction Engine

## Project Overview
Prototype for extracting structured data from PDF menus (and images) using multimodal LLMs. Vision-first approach: PDFs are rendered to high-resolution images, then an LLM analyzes the physical layout of each page.

## Tech Stack
- **Python**: 3.12+
- **Structured extraction**: `instructor` (provider-agnostic wrapper)
- **Validation**: `pydantic` v2
- **PDF rendering**: `PyMuPDF` (fitz) — 300 DPI
- **LLM provider (default)**: Google Gemini 3.1 Pro
- **Swappable providers**: Anthropic Claude, OpenAI GPT — via `instructor.from_*`

---

### 1. Think Before Coding
**Don't assume. Don't hide confusion. Surface tradeoffs.**
- State your assumptions explicitly. When in doubt — ask.
- If the task has multiple interpretations — lay them out, don't silently pick one.
- If a simpler solution exists — say so. Push back when it's warranted.
- If something is unclear — stop, name what exactly, ask the question.

### 2. Simplicity First
**Minimum code that solves the task. Nothing speculative.**
- No features beyond what was asked.
- No abstractions for single-use code.
- No "flexibility" / "configurability" that wasn't requested.
- No error handling for scenarios that can't happen.
- If you ended up with 200 lines and 50 would do — rewrite.

Test: would a senior engineer call this overcomplicated? If yes — simplify.

### 3. Surgical Changes
**Touch only what's necessary. Clean up only your own mess.**
- Don't "improve" neighboring code, comments, or formatting.
- Don't refactor what isn't broken.
- Follow the existing style, even if you'd have written it differently.
- If you spot unrelated dead code — mention it, but don't delete without a request.
- Remove imports / variables / functions that became unused because of YOUR changes.

Every changed line must trace directly back to the user's request.

### 4. Goal-Driven Execution
**Define the success criterion. Loop until verified.**
- "Add validation" → "Write tests for invalid inputs, make them pass"
- "Fix the bug" → "Write a test that reproduces the bug, make it pass"
- "Refactor X" → "Tests pass before and after"

For multi-step tasks — a short plan with verify steps:
```
1. [step] → verify: [check]
2. [step] → verify: [check]
```

---

## Architecture Principles

### Vision-First, not text parsing
Do NOT use `page.get_text()` from PyMuPDF to extract menu content. Standard text extractors break on multi-column layouts, mix columns, and lose dish order. Always render the page to an image and send it to a multimodal model.

### Provider-agnostic layer
Switching LLMs should be a one-line change. Don't wire `google.generativeai` or `anthropic` directly into business logic. All model interaction goes through an `instructor.Instructor` client that returns a `Menu` pydantic object.

```python
client = instructor.from_gemini(...)     # default
client = instructor.from_anthropic(...)
client = instructor.from_openai(...)
```

Provider config via env (`LLM_PROVIDER`, `LLM_MODEL`, `*_API_KEY`).

### Rendering
- DPI: 300 (quality/tokens balance). Never go below 200.
- Format: PNG (lossless).
- Each page is a separate request; results are merged into one `Menu`.

## Data Schema

```python
class MenuItem(BaseModel):
    category: str           # menu section (STARTERS, MAIN, ...)
    dish_name: str          # full name
    price: Optional[float]  # None if $X or missing
    description: str        # multi-line — join into a single line
    dish_id: str            # ID from the menu or auto-increment

class Menu(BaseModel):
    items: List[MenuItem]
```

## Edge Cases (mandatory)
- **$X / placeholder / missing price** → `price = None`
- **Currency symbols** (`$`, `€`, `₴`, `£`, ...) — strip, keep the number only
- **Multi-line descriptions** — join, drop extra `\n` and whitespace
- **RTL languages** (Arabic, Hebrew) — preserve correct word order
- **Two-column pages** — read the full column, then the next one
- **Image-only PDFs** (scans) — work out of the box
- **Categories** — inherit the last header for dishes without an explicit category

## Project Layout
```
emenu/
├── main.py              # CLI: python main.py input.pdf -o output.json
├── requirements.txt
├── .env.example
└── samples/
```

A single `main.py` for the prototype — don't split into modules prematurely.

## Commands
```bash
pip install -r requirements.txt
python main.py path/to/menu.pdf -o output.json
LLM_PROVIDER=anthropic python main.py menu.pdf
```

## Error Behavior
- Empty page (0 items) — warning in the log, don't crash.
- Pydantic validation error — `instructor` retries on its own (max_retries=2).
- Output is an array of `MenuItem` in JSON (not wrapped in `{"items": ...}`).

## Code Comments
- Minimum comments. Default to none; a good variable / function name conveys WHAT.
- Add a comment only when the WHY is non-obvious (hidden constraint, workaround, counter-intuitive invariant).
- All comments and docstrings are **in English**, regardless of the language used with the user.
- No TODO/FIXME in the prototype, no "added for X" / "used by Y" — that's rot waiting to happen.

## What NOT to do
- Don't write your own OCR (Tesseract) — the model does it better.
- Don't parse LLM output with regex — the schema is validated by pydantic.
- Don't hardcode coordinates, languages, column counts, or currency.
- Don't add a DB / cache / web API to the prototype — CLI only.
