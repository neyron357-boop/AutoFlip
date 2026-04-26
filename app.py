from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List, Tuple

from flask import Flask, jsonify, render_template, request

app = Flask(__name__)


@dataclass
class CarInput:
    vin: str
    make: str
    model: str
    year: int
    mileage_km: int
    photos_count: int
    auction_price: float
    damage_type: str
    location: str
    delivery_cost: float
    other_costs: float


BASE_REPAIR_BY_DAMAGE: Dict[str, Tuple[int, int, int]] = {
    "front": (1600, 3000, 20),
    "rear": (1200, 2500, 15),
    "side": (1000, 2200, 12),
    "suspension": (900, 1800, 10),
    "airbags": (1400, 3200, 25),
    "engine": (2500, 6000, 45),
    "transmission": (2200, 5000, 40),
    "geometry": (2800, 7000, 55),
    "minor": (500, 1200, 7),
}

SALE_MULTIPLIER_BY_AGE: List[Tuple[int, float]] = [
    (2, 1.45),
    (5, 1.35),
    (8, 1.28),
    (12, 1.2),
    (99, 1.12),
]



def parse_damage_tags(text: str) -> List[str]:
    normalized = (text or "").lower()
    tags = [tag for tag in BASE_REPAIR_BY_DAMAGE if tag in normalized]
    return tags or ["minor"]



def age_multiplier(year: int, now_year: int = 2026) -> float:
    age = max(0, now_year - year)
    for max_age, multiplier in SALE_MULTIPLIER_BY_AGE:
        if age <= max_age:
            return multiplier
    return 1.1



def compute_assessment(car: CarInput) -> dict:
    tags = parse_damage_tags(car.damage_type)

    repair_min = 0
    repair_max = 0
    risk = 8

    for tag in tags:
        lo, hi, tag_risk = BASE_REPAIR_BY_DAMAGE[tag]
        repair_min += lo
        repair_max += hi
        risk += tag_risk

    if car.mileage_km > 180_000:
        repair_min += 350
        repair_max += 900
        risk += 8
    elif car.mileage_km > 120_000:
        repair_min += 200
        repair_max += 500
        risk += 4

    if car.photos_count < 3:
        risk += 7

    complexity = "низкая"
    if repair_max >= 4000:
        complexity = "средняя"
    if repair_max >= 6500:
        complexity = "высокая"

    repair_mid = (repair_min + repair_max) / 2
    total_cost = car.auction_price + car.delivery_cost + car.other_costs + repair_mid

    sale_price = round(car.auction_price * age_multiplier(car.year) + 0.15 * repair_mid, 2)
    profit = round(sale_price - total_cost, 2)
    margin_pct = round((profit / total_cost) * 100, 1) if total_cost > 0 else 0

    critical = any(x in tags for x in ["geometry", "engine", "transmission"])
    risk = min(risk, 95)

    decision = "НЕ БРАТЬ"
    if (margin_pct >= 25 and risk <= 45 and not critical) or (margin_pct >= 30 and risk <= 60):
        decision = "БРАТЬ"

    if critical and margin_pct < 35:
        decision = "НЕ БРАТЬ"

    return {
        "repair": {
            "min": int(repair_min),
            "max": int(repair_max),
            "complexity": complexity,
            "tasks": [
                "Осмотр на подъемнике",
                "Дефектовка поврежденных узлов",
                "Кузовной/слесарный ремонт",
                "Контрольная диагностика и тест-драйв",
            ],
        },
        "finance": {
            "purchase": car.auction_price,
            "delivery": car.delivery_cost,
            "other": car.other_costs,
            "total_cost": round(total_cost, 2),
            "expected_sale": sale_price,
            "profit": profit,
            "margin_pct": margin_pct,
        },
        "risk_pct": risk,
        "decision": decision,
        "detected_damage_tags": tags,
        "summary": f"{car.make} {car.model} {car.year}: риск {risk}% | прибыль {margin_pct}% | {decision}",
    }


@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/evaluate", methods=["POST"])
def evaluate():
    payload = request.get_json(force=True)

    photos = payload.get("photos") or []
    if not photos:
        return jsonify({"error": "Добавьте минимум 1 фото."}), 400

    required = ["make", "model", "year", "mileage_km", "auction_price"]
    missing = [f for f in required if not payload.get(f)]
    if missing:
        return jsonify({"error": f"Не заполнены обязательные поля: {', '.join(missing)}"}), 400

    car = CarInput(
        vin=str(payload.get("vin", "")),
        make=str(payload.get("make")),
        model=str(payload.get("model")),
        year=int(payload.get("year")),
        mileage_km=int(payload.get("mileage_km")),
        photos_count=len(photos),
        auction_price=float(payload.get("auction_price")),
        damage_type=str(payload.get("damage_type", "minor")),
        location=str(payload.get("location", "")),
        delivery_cost=float(payload.get("delivery_cost", 0) or 0),
        other_costs=float(payload.get("other_costs", 0) or 0),
    )

    result = compute_assessment(car)
    return jsonify(result)


if __name__ == "__main__":
    app.run(debug=True, port=8080)
