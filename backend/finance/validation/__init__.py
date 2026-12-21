def verify(data):
    n = data["monthly_customers"]
    fixed = sum(x["amount_krw"] for x in data["fixed_costs"])
    margin = data["price_krw"] - data["variable_cost_per_customer_krw"]
    if data["profit_krw"] != n * margin - fixed:
        raise ValueError("월 손익 검산 실패")
    k = data["break_even_customers"]
    if margin <= 0:
        if k is not None:
            raise ValueError("손익분기 고객 수는 null이어야 합니다.")
    elif k is None or not (k - 1) * margin < fixed <= k * margin:
        raise ValueError("손익분기점 검산 실패")
