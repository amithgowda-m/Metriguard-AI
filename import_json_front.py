import json
import os
import re
import time
import requests


def full_res(url):
  """Open Food Facts serves 400px thumbnails by default; label fine print needs
  the full-resolution original (``front_en.12.400.jpg`` -> ``front_en.12.full.jpg``)."""
  return re.sub(r"\.(100|200|400)\.jpg$", ".full.jpg", url or "")


os.makedirs("legal_metrology_dataset/images", exist_ok=True)

# Use the stable v2 Search API instead of legacy cgi/search.pl
url = "https://world.openfoodfacts.org/api/v2/search"
headers = {
    "User-Agent": (
        "LegalMetrologyComplianceProject/1.0 (contact@example.com)"
    )  # OFF requires a contact/project string
}

dataset = []
count = 0
page = 1

while count < 100 and page <= 15:
  params = {
      "countries_tags_en": "india",
      "page": page,
      "page_size": 50,  # Smaller pages avoid server timeouts/empty responses
      "fields": "code,product_name,brands,quantity,manufacturing_places,origins,packaging,image_packaging_url,image_ingredients_url,image_front_url",
  }

  res = requests.get(url, params=params, headers=headers, timeout=20)

  # Verify valid HTTP 200 and JSON response before parsing
  if res.status_code != 200 or not res.text.strip():
    print(f"Page {page} returned status {res.status_code}. Retrying...")
    time.sleep(2)
    page += 1
    continue

  try:
    data = res.json()
  except ValueError:
    print(f"Non-JSON response on page {page}: {res.text[:120]}")
    page += 1
    continue

  products = data.get("products", [])
  if not products:
    break

  for product in products:
    if count >= 100:
      break

    # Prefer back-of-pack 'packaging' or 'ingredients' photo, fallback to front
    img_url = (
        product.get("image_packaging_url")
        or product.get("image_ingredients_url")
        or product.get("image_front_url")
    )
    qty = (product.get("quantity") or "").strip()
    brand = (product.get("brands") or "").strip()

    if not img_url or not (qty or brand):
      continue

    barcode = str(product.get("code") or f"item_{count}")
    img_filename = f"{barcode}.jpg"
    img_path = os.path.join("legal_metrology_dataset/images", img_filename)

    try:
      img_res = requests.get(full_res(img_url), headers=headers, timeout=30)
      if img_res.status_code == 200 and img_res.content:
        with open(img_path, "wb") as f:
          f.write(img_res.content)

        dataset.append({
            "id": barcode,
            "image_path": f"images/{img_filename}",
            "product_name": product.get("product_name", ""),
            "brand_or_manufacturer": brand,
            "net_quantity": qty,
            "manufacturing_places": product.get("manufacturing_places", ""),
            "country_of_origin": product.get("origins", "India"),
            "packaging_type": product.get("packaging", ""),
            "mrp": "",
        })
        count += 1
        print(f"[{count}/100] Downloaded {barcode} - {product.get('product_name')}")
    except Exception as e:
      print(f"Skipped {barcode}: {e}")

  page += 1
  time.sleep(0.5)  # Respect Open Food Facts API rate limits

with open(
    "legal_metrology_dataset/annotations.json", "w", encoding="utf-8"
) as f:
  json.dump(dataset, f, indent=2, ensure_ascii=False)

print(f"\nDone! Saved {len(dataset)} images and annotations.json.")

