from flask import Blueprint, request, jsonify

from ..database import get_db as get_postgres_db

targets_bp = Blueprint("targets", __name__)

@targets_bp.post("/api/products/<int:product_id>/target")

def set_target_price(product_id):
    data = request.get_json(silent=True)

    if not isinstance(data, dict):
        return jsonify({"error": "Send a valid JSON object."}), 400

    target_price = data.get("target_price")
    target_currency = data.get("target_currency")
    client_id = data.get("client_id")

    try:
        target_price = float(target_price)

        if not math.isfinite(target_price) or target_price < 0:
            raise ValueError

    except (ValueError, TypeError):
        return jsonify({
            "error": "Target price must be a valid non-negative number."
        }), 400

    if not isinstance(target_currency, str) or not re.fullmatch(
        r"[A-Za-z]{3}", target_currency.strip()
    ):
        return jsonify({"error": "A valid three-letter currency is required."}), 400

    target_currency = target_currency.strip().upper()

    try:
        import uuid
        client_id = str(uuid.UUID(client_id))
    except (ValueError, TypeError, AttributeError):
        return jsonify({"error": "A valid client ID is required."}), 400

    with get_postgres_db() as db:

        product = db.execute("""
            SELECT id
            FROM products
            WHERE id = %s
        """, (product_id,)).fetchone()

        if product is None:
            return jsonify({"error": "Product not found."}), 404

        db.execute("""
            INSERT INTO price_targets (
                client_id,
                product_id,
                target_price,
                target_currency
            )
            VALUES (%s, %s, %s, %s)
            ON CONFLICT (client_id, product_id)
            DO UPDATE SET
                target_price = EXCLUDED.target_price,
                target_currency = EXCLUDED.target_currency
        """, (
            client_id,
            product_id,
            target_price,
            target_currency
        ))

    return jsonify({
        "message": "Target price saved successfully.",
        "product_id": product_id,
        "target_price": target_price,
        "target_currency": target_currency,
        "client_id": client_id
    }), 200



@targets_bp.get("/api/products/<int:product_id>/target")

def get_target_price(product_id):
    client_id = request.args.get("client_id")

    try:
        import uuid
        client_id = str(uuid.UUID(client_id))
    except (ValueError, TypeError, AttributeError):
        return jsonify({"error": "A valid client ID is required."}), 400

    with get_postgres_db() as db:

        product = db.execute("""
            SELECT id, name
            FROM products
            WHERE id = %s
        """, (product_id,)).fetchone()

        if product is None:
            return jsonify({"error": "Product not found."}), 404

        target = db.execute("""
            SELECT target_price, target_currency
            FROM price_targets
            WHERE product_id = %s
              AND client_id = %s
        """, (product_id, client_id)).fetchone()

    return jsonify({
        "product_id": product["id"],
        "name": product["name"],
        "target_price": (
            float(target["target_price"]) if target else None
        ),
        "target_currency": (
            target["target_currency"] if target else None
        )
    }), 200