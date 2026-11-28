from flask import Blueprint, request, jsonify

from ..database import get_db as get_postgres_db
from ..services.product_service import normalize_product_text


products_bp = Blueprint("products", __name__)

@products_bp.post("/api/products")

def save_product():
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Send a valid JSON object."}), 400

    name = data.get("name")
    site = data.get("site")
    url = data.get("url")
    price = data.get("price")
    currency = data.get("currency")

    # Validate the required product information.
    if not all(
        isinstance(value, str) and value.strip()
        for value in (name, site, url)
    ):
        return jsonify({
            "error": "name, site, and url are required."
        }), 400

    name = name.strip()
    site = site.strip()
    url = url.strip()

    currency = (
        currency.strip().upper()
        if isinstance(currency, str) and currency.strip()
        else None
    )

    if currency and len(currency) != 3:
        return jsonify({
            "error": "Currency must be a three-letter code."
        }), 400

    if price is not None:
        price = str(price).strip() or None

    # Convert the submitted price into a number.
    def numeric_price(value):
        if value is None:
            return None

        try:
            result = float(str(value).replace(",", "").strip())

            if result < 0:
                return None

            return result

        except (ValueError, TypeError):
            return None

    new_price = numeric_price(price)

    # Normalize the name so similarly written names
    # can be matched to the same canonical product.
    normalized_name = normalize_product_text(name)

    price_change = {
        "status": "unavailable",
        "previous_price": None,
        "current_price": new_price,
        "difference": None,
        "percentage_change": None,
        "currency": currency
    }

    with get_postgres_db() as db:

        # 1. Find an existing canonical product.
        product = db.execute("""
            SELECT id, name
            FROM products
            WHERE normalized_name = %s
            ORDER BY id
            LIMIT 1
        """, (normalized_name,)).fetchone()

        # 2. Create the canonical product if it doesn't exist.
        if not product:
            product = db.execute("""
                INSERT INTO products (name, normalized_name)
                VALUES (%s, %s)
                RETURNING id, name
            """, (name, normalized_name)).fetchone()

        # 3. Find or create the store listing.
        listing = db.execute("""
            INSERT INTO store_listings (product_id, site, url)
            VALUES (%s, %s, %s)
            ON CONFLICT (url) DO UPDATE SET
                product_id = EXCLUDED.product_id,
                site = EXCLUDED.site
            RETURNING id, product_id, site, url
        """, (product["id"], site, url)).fetchone()

        # 4. Retrieve the previous price observation.
        previous = db.execute("""
            SELECT price, currency
            FROM price_observations
            WHERE listing_id = %s
              AND status <> 'rejected'
            ORDER BY observed_at DESC, id DESC
            LIMIT 1
        """, (listing["id"],)).fetchone()

        previous_price = None
        previous_currency = None

        if previous:
            previous_price = float(previous["price"])
            previous_currency = previous["currency"]

        # 5. Compare the old and new prices.
        if new_price is not None and previous_price is not None:

            same_currency = (
                (currency or "").upper()
                == (previous_currency or "").upper()
            )

            if same_currency:
                difference = round(
                    new_price - previous_price, 2
                )

                percentage = (
                    round((difference / previous_price) * 100, 2)
                    if previous_price > 0
                    else None
                )

                if difference < 0:
                    status = "price_drop"
                elif difference > 0:
                    status = "price_increase"
                else:
                    status = "unchanged"

                price_change = {
                    "status": status,
                    "previous_price": previous_price,
                    "current_price": new_price,
                    "difference": difference,
                    "percentage_change": percentage,
                    "currency": currency
                }

            else:
                price_change["status"] = "currency_mismatch"
                price_change["previous_price"] = previous_price

        elif new_price is not None:
            price_change["status"] = "first_observation"

        # 6. Record the new community price observation.
        if new_price is not None and currency:
            db.execute("""
                INSERT INTO price_observations
                    (listing_id, price, currency, status)
                VALUES (%s, %s, %s, 'unverified')
            """, (listing["id"], new_price, currency))

        # 7. Retrieve the latest observation for the response.
        latest = db.execute("""
            SELECT price, currency, observed_at
            FROM price_observations
            WHERE listing_id = %s
              AND status <> 'rejected'
            ORDER BY observed_at DESC, id DESC
            LIMIT 1
        """, (listing["id"],)).fetchone()

        saved_product = {
            "id": product["id"],
            "name": product["name"],
            "site": listing["site"],
            "url": listing["url"],
            "current_price": (
                float(latest["price"]) if latest else None
            ),
            "currency": latest["currency"] if latest else None,
            "updated_at": (
                latest["observed_at"].isoformat()
                if latest else None
            )
        }

    # Target prices will be migrated separately.
    target_alert = {
        "status": "not_set",
        "target_price": None,
        "target_currency": None,
        "current_price": new_price,
        "message": "Target price functionality will be migrated separately."
    }

    return jsonify({
        "message": "Product saved successfully.",
        "product": saved_product,
        "price_change": price_change,
        "target_alert": target_alert
    }), 201


@products_bp.get("/api/products/<int:product_id>/history")
def product_history(product_id):
    with get_postgres_db() as db:

        product = db.execute("""
            SELECT id, name
            FROM products
            WHERE id = %s
        """, (product_id,)).fetchone()

        if product is None:
            return jsonify({"error": "Product not found."}), 404

        history = db.execute("""
            SELECT
                po.price,
                po.currency,
                po.observed_at AS recorded_at,
                po.status,
                sl.id AS listing_id,
                sl.site,
                sl.url
            FROM price_observations po
            JOIN store_listings sl
                ON sl.id = po.listing_id
            WHERE sl.product_id = %s
              AND po.status <> 'rejected'
            ORDER BY po.observed_at ASC, po.id ASC
        """, (product_id,)).fetchall()

        history_data = []

        for item in history:
            observation = dict(item)

            if observation["recorded_at"]:
                observation["recorded_at"] = (
                    observation["recorded_at"].isoformat()
                )

            observation["price"] = float(observation["price"])
            history_data.append(observation)

    return jsonify({
        "product": dict(product),
        "history": history_data
    })