import argparse
import base64
import json
import logging
import os
import sys
from pathlib import Path
from typing import Any, List, Optional

import fitz
import instructor
from dotenv import load_dotenv
from instructor.processing.multimodal import Image
from pydantic import BaseModel, Field, field_validator

load_dotenv()

logger = logging.getLogger("emenu")

RENDER_DPI = 300
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp"}
PDF_SUFFIXES = {".pdf"}
SUPPORTED_SUFFIXES = IMAGE_SUFFIXES | PDF_SUFFIXES

EXTRACTION_PROMPT = """You are extracting structured data from a single page of a restaurant menu.

Read the page as a human would: follow column order (full left column, then next column), honor RTL script order for Arabic/Hebrew, and pair each dish with its own price and description.

For every dish on this page, return one MenuItem. Rules:
- category: the nearest preceding section header (e.g. STARTERS, MAINS). If the dish has no explicit header, inherit the last section header seen above it on this page.
- dish_name: exact dish name as printed, without price or description.
- price: an object with fields amount, currency, unit.
  - amount: numeric value only, already locale-normalized to a plain float (e.g. "1.234,50" → 1234.50; "12,-" → 12.0). Use null when the price is missing, a placeholder ("$X", "—", "??"), or labelled "market price"/"MP"/"ask".
  - currency: ISO 4217 code only when the symbol or text unambiguously implies one currency ("€" → "EUR", "₴" → "UAH", "JPY" printed as text, "USD"/"US$" → "USD"). If the symbol is ambiguous across countries ("$" alone, "kr", "£" in a non-UK context, "R$" vs "R"), return the printed symbol/text as-is instead of guessing an ISO code. Null only if no currency mark is shown anywhere on the page.
  - unit: the pricing unit if printed ("per kg", "each", "per person", "half/full", "glass/bottle"). Null if the price is a flat amount for the dish.
- description: join multi-line descriptions into a single line; collapse runs of whitespace; empty string if no description.
- dish_id: the identifier printed on the menu (e.g. "A12", "B-7"). If none is printed, leave it empty — do not invent one.

If the page contains no dishes (cover, intro, contact info), return an empty items list."""

DEFAULT_MODELS = {
    "gemini": "gemini-3.1-pro-preview",
}


def get_client() -> tuple[instructor.Instructor, str]:
    provider = os.getenv("LLM_PROVIDER", "gemini").lower()
    if provider not in DEFAULT_MODELS:
        raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}")
    model = os.getenv("LLM_MODEL") or DEFAULT_MODELS[provider]

    if provider == "gemini":
        from google import genai

        client = instructor.from_genai(genai.Client(api_key=os.environ["GEMINI_API_KEY"]))
    else:
        # TODO add more LLM providers
        raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}")

    return client, model


def render_pdf_to_images(path: str | Path) -> list[bytes]:
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return [path.read_bytes()]
    if suffix not in PDF_SUFFIXES:
        raise ValueError(
            f"Unsupported file type {suffix!r}: expected PDF or image "
            f"({', '.join(sorted(SUPPORTED_SUFFIXES))})."
        )

    images: list[bytes] = []
    with fitz.open(path) as doc:
        for page in doc:
            pix = page.get_pixmap(dpi=RENDER_DPI)
            images.append(pix.tobytes("png"))
    return images


class Price(BaseModel):
    amount: Optional[float] = Field(
        default=None,
        description="Numeric price normalized to a plain float (locale-agnostic). "
        "Null if the price is missing or a placeholder.",
    )
    currency: Optional[str] = Field(
        default=None,
        description="ISO 4217 currency code (e.g. 'USD', 'EUR', 'UAH'). "
        "Null if no currency is printed on the page.",
    )
    unit: Optional[str] = Field(
        default=None,
        description="Pricing unit if printed (e.g. 'per kg', 'each', 'glass'). "
        "Null for flat per-dish prices.",
    )


class MenuItem(BaseModel):
    category: str = Field(
        description="Menu section header the dish belongs to (e.g. STARTERS, MAINS, DESSERTS). "
        "Inherit from the last seen section header if the dish has no explicit category."
    )
    dish_name: str = Field(
        description="Full dish name as printed on the menu, without price or description."
    )
    price: Price = Field(
        default_factory=Price,
        description="Structured price: amount, currency, unit.",
    )
    description: str = Field(
        default="",
        description="Dish description. Join multi-line text into a single line, collapse whitespace. "
        "Empty string if no description is present.",
    )
    dish_id: str = Field(
        description="Dish identifier printed on the menu (e.g. 'A12'). "
        "If absent, leave empty — it will be auto-assigned later."
    )

    @field_validator("description", "dish_name", "category", "dish_id", mode="before")
    @classmethod
    def _collapse_whitespace(cls, value: Any) -> str:
        if value is None:
            return ""
        return " ".join(str(value).split())


class Menu(BaseModel):
    items: List[MenuItem]


def extract_page(client: instructor.Instructor, model: str, image_bytes: bytes) -> Menu:
    encoded = base64.b64encode(image_bytes).decode("ascii")
    image = Image.from_base64(f"data:image/png;base64,{encoded}")
    return client.create(
        model=model,
        messages=[{"role": "user", "content": [EXTRACTION_PROMPT, image]}],
        response_model=Menu,
        max_retries=2,
    )


def extract_menu(
    client: instructor.Instructor, model: str, images: list[bytes]
) -> list[MenuItem]:
    items: list[MenuItem] = []
    seen: set[tuple[str, str, Optional[float]]] = set()
    last_category = ""
    auto_seq = 0
    for page_num, image_bytes in enumerate(images, start=1):
        page = extract_page(client, model, image_bytes)
        if not page.items:
            logger.warning("page %d: no items extracted", page_num)
        else:
            logger.info("page %d: %d items", page_num, len(page.items))
        for item in page.items:
            if item.category:
                last_category = item.category
            else:
                # TODO need think about this behave
                item.category = last_category
            key = (item.category.strip().lower(), item.dish_name.strip().lower(), item.price.amount)
            if key in seen:
                logger.info("page %d: dropped duplicate %r", page_num, item.dish_name)
                continue
            seen.add(key)
            if not item.dish_id:
                auto_seq += 1
                item.dish_id = f"{auto_seq:03d}"
            items.append(item)
    return items


def main() -> int:
    parser = argparse.ArgumentParser(description="Extract structured data from a PDF or image menu.")
    parser.add_argument("input", help="Path to the menu PDF or image.")
    parser.add_argument("-o", "--output", default="output.json", help="Output JSON path (default: output.json).")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    input_path = Path(args.input)
    if not input_path.exists():
        logger.error("input not found: %s", input_path)
        return 1

    images = render_pdf_to_images(input_path)
    logger.info("rendered %d page(s) from %s", len(images), input_path)

    client, model = get_client()
    items = extract_menu(client, model, images)

    output_path = Path(args.output)
    payload = [item.model_dump() for item in items]
    output_path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    logger.info("wrote %d item(s) to %s", len(items), output_path)
    return 0


if __name__ == "__main__":
    sys.exit(main())
