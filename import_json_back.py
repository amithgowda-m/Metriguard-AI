import json
import os
import re
import time
import requests


def full_res(url):
  """Open Food Facts serves 400px thumbnails by default; label fine print needs
  the full-resolution original (``front_en.12.400.jpg`` -> ``front_en.12.full.jpg``)."""
  return re.sub(r"\.(100|200|400)\.jpg$", ".full.jpg", url or "")


os.makedirs("legal_metrology_dataset/back_images", exist_ok=True)

url = "https://world.openfoodfacts.org/api/v2/search"
headers = {
    "User-Agent": "LegalMetrologyComplianceProject/1.0 (student-research)"
}

dataset = []
count = 0
page = 1

while count < 100 and page <= 30:
  params = {
      "countries_tags_en": "india",
      "page": page,
      "page_size": 50,
      "fields": "code,product_name,brands,quantity,manufacturing_places,origins,packaging,images,image_packaging_url,image_ingredients_url,image_nutrition_url",
  }

  res = requests.get(url, params=params, headers=headers, timeout=20)
  if res.status_code != 200 or not res.text.strip():
    time.sleep(2)
    page += 1
    continue

  products = res.json().get("products", [])
  if not products:
    break

  for product in products:
    if count >= 100:
      break

    # 1. Strictly take ONLY back/packaging/ingredients/nutrition URLs (NEVER image_front_url)
    back_urls = []
    for key in [
        "image_packaging_url",
        "image_ingredients_url",
        "image_nutrition_url",
    ]:
      if product.get(key):
        back_urls.append(full_res(product[key]))

    # 2. Also grab extra uploaded raw photos (keys "2", "3", "4" are usually back/side views)
    barcode = str(product.get("code") or "")
    images_dict = product.get("images") or {}
    if len(barcode) >= 8:
      # Open Food Facts image folder path splits barcode into 3/3/3/rest
      folder = (
          f"{barcode[:3]}/{barcode[3:6]}/{barcode[6:9]}/{barcode[9:]}"
          if len(barcode) > 9
          else barcode
      )
      for img_id in ["2", "3", "4"]:
        if img_id in images_dict:
          back_urls.append(
              f"https://images.openfoodfacts.org/images/products/{folder}/{img_id}.400.jpg".replace(
                  ".400.jpg", ".jpg"
              )
          )

    # Deduplicate while preserving order
    back_urls = list(dict.fromkeys(back_urls))
    if not back_urls:
      continue

    # Download the first valid back-of-pack image
    for idx, img_url in enumerate(back_urls):
      try:
        img_res = requests.get(img_url, headers=headers, timeout=30)
        if (
            img_res.status_code == 200 and len(img_res.content) > 15000
        ):  # Skip tiny thumbnails
          img_filename = f"{barcode}_back_{idx+1}.jpg"
          img_path = os.path.join(
              "legal_metrology_dataset/back_images", img_filename
          )
          with open(img_path, "wb") as f:
            f.write(img_res.content)

          dataset.append({
              "id": barcode,
              "image_path": f"back_images/{img_filename}",
              "product_name": product.get("product_name", ""),
              "brand_or_manufacturer": product.get("brands", ""),
              "net_quantity": product.get("quantity", ""),
              "manufacturing_places": product.get("manufacturing_places", ""),
              "country_of_origin": product.get("origins", "India"),
              "mrp": "",
              "pkd_date": "",
              "use_by": "",
              "consumer_care": "",
          })
          count += 1
          print(
              f"[{count}/100] Saved BACK image: {img_filename} ({product.get('product_name')})"
          )
          break
      except Exception:
        continue

  page += 1
  time.sleep(0.5)

with open(
    "legal_metrology_dataset/back_annotations.json", "w", encoding="utf-8"
) as f:
  json.dump(dataset, f, indent=2, ensure_ascii=False)

print(f"\nDone! Saved {len(dataset)} back-of-pack images.")
