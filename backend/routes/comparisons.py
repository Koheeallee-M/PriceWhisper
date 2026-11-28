from flask import Blueprint, request, jsonify

from ..database import get_db as get_postgres_db
from ..services.comparison_service import calculate_match_score


comparisons_bp = Blueprint("comparisons", __name__)

@comparisons_bp.get("/api/compare")

def compare_products():
    query = request.args.get("q", "").strip()

    if len(query) < 2:
        return jsonify({
            "error": "Enter at least two characters."
        }), 400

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
                latest.observed_at AS updated_at,
                latest.status AS price_status
            FROM products p
            JOIN store_listings sl
                ON sl.product_id = p.id
            JOIN LATERAL (
                SELECT
                    po.price,
                    po.currency,
                    po.observed_at,
                    po.status
                FROM price_observations po
                WHERE po.listing_id = sl.id
                  AND po.status <> 'rejected'
                ORDER BY po.observed_at DESC, po.id DESC
                LIMIT 1
            ) latest ON TRUE
            ORDER BY latest.observed_at DESC
        """).fetchall()

    matches = []

    for row in rows:
        product = dict(row)

        score = calculate_match_score(
            query,
            product.get("name", "")
        )

        # Exclude very weak matches.
        if score < 0.25:
            continue

        product["current_price"] = float(product["current_price"])
        product["updated_at"] = (
            product["updated_at"].isoformat()
            if product["updated_at"] else None
        )

        product["match_score"] = round(score, 3)

        if score >= 0.70:
            product["match_confidence"] = "Likely match"
        elif score >= 0.40:
            product["match_confidence"] = "Possible match"
        else:
            product["match_confidence"] = "Weak match"

        matches.append(product)

    matches.sort(
        key=lambda product: (
            -product["match_score"],
            product["current_price"]
        )
    )

    return jsonify(matches)
