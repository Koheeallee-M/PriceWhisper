from flask import Flask, request, jsonify
from flask_cors import CORS
from datetime import datetime, timezone

try:
    from .database import get_db as get_postgres_db
    from .routes.products import products_bp
    from .routes.targets import targets_bp
    from .routes.comparisons import comparisons_bp
    from .routes.predictions import predictions_bp
except ImportError:
    from database import get_db as get_postgres_db
    from routes.products import products_bp
    from routes.targets import targets_bp
    from routes.comparisons import comparisons_bp
    from routes.predictions import predictions_bp

def create_app():
    app = Flask(__name__)
    CORS(app)

    app.register_blueprint(products_bp)
    app.register_blueprint(targets_bp)
    app.register_blueprint(comparisons_bp)
    app.register_blueprint(predictions_bp)
    return app


app = create_app()


def utc_now():
    return datetime.now(timezone.utc).isoformat()


@app.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "app": "PriceWhisper API"
    })



@app.get("/api/products")
def list_products():
    with get_postgres_db() as db:
        rows = db.execute("""
            SELECT
                p.id,
                p.name,
                sl.id AS listing_id,
                sl.site,
                sl.url,
                latest.price AS current_price,
                latest.currency,
                latest.observed_at AS updated_at
            FROM products p
            JOIN store_listings sl
                ON sl.product_id = p.id
            LEFT JOIN LATERAL (
                SELECT price, currency, observed_at
                FROM price_observations
                WHERE listing_id = sl.id
                  AND status <> 'rejected'
                ORDER BY observed_at DESC, id DESC
                LIMIT 1
            ) latest ON TRUE
            ORDER BY latest.observed_at DESC NULLS LAST
        """).fetchall()

        products = []

        for row in rows:
            product = dict(row)

            # Retrieve the two most recent observations.
            history = db.execute("""
                SELECT price, currency
                FROM price_observations
                WHERE listing_id = %s
                  AND status <> 'rejected'
                ORDER BY observed_at DESC, id DESC
                LIMIT 2
            """, (product["listing_id"],)).fetchall()

            product["previous_price"] = None
            product["price_change_status"] = "unavailable"
            product["price_difference"] = None
            product["price_percentage_change"] = None

            if history:
                latest = history[0]
                current_price = float(latest["price"])

                product["current_price"] = current_price
                product["currency"] = latest["currency"]

                if len(history) == 1:
                    product["price_change_status"] = "first_observation"

                else:
                    previous = history[1]
                    previous_price = float(previous["price"])

                    product["previous_price"] = previous_price

                    same_currency = (
                        (latest["currency"] or "").upper()
                        == (previous["currency"] or "").upper()
                    )

                    if not same_currency:
                        product["price_change_status"] = "currency_mismatch"

                    else:
                        difference = round(
                            current_price - previous_price, 2
                        )

                        product["price_difference"] = difference

                        if previous_price > 0:
                            product["price_percentage_change"] = round(
                                difference / previous_price * 100, 2
                            )

                        if difference < 0:
                            product["price_change_status"] = "price_drop"
                        elif difference > 0:
                            product["price_change_status"] = "price_increase"
                        else:
                            product["price_change_status"] = "unchanged"

            # Convert PostgreSQL timestamps into JSON-friendly strings.
            if product["updated_at"]:
                product["updated_at"] = (
                    product["updated_at"].isoformat()
                )

            products.append(product)

    return jsonify(products)

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)

