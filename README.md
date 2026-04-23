# emenu

Extract structured menu data from a PDF (or image) using a multimodal LLM. Each page is rendered PNG and sent to the model; results are merged, deduplicated, and written as JSON.

## Requirements

- Python 3.12+
- A Gemini API key (default provider)

## Setup

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# edit .env and set GEMINI_API_KEY
```

## Run

```bash
python main.py samples/espn_bet.pdf -o output.json
```

Arguments:
- positional: path to a `.pdf`, `.png`, `.jpg`, `.jpeg`, or `.webp`
- `-o / --output`: output JSON path (default: `output.json`)

## Output

A flat JSON array of menu items:

```json
[
  {
    "category": "BURGERS",
    "dish_name": "ALL AMERICAN BURGER",
    "price": { "amount": 17.0, "currency": "USD", "unit": null },
    "description": "7 oz. steakburger, choice of cheese, lettuce, tomato, onion, pickles, brioche bun",
    "dish_id": "001"
  }
]
```

## Configuration

Environment variables (via `.env`):

- `LLM_PROVIDER` — `gemini` (default)
- `LLM_MODEL` — override the default model id
- `GEMINI_API_KEY` — required for the default provider
