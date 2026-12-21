def calculate(pricing, costs):
    n = pricing.monthly_customers
    price = pricing.price_krw
    fixed = sum(item.amount_krw for item in costs.fixed_costs)
    variable = costs.variable_cost_per_customer_krw
    margin = price - variable
    revenue = price * n
    expense = fixed + variable * n
    # 정수 나눗셈으로 올림해 큰 금액에서도 반올림 오차를 피한다.
    threshold = (fixed + margin - 1) // margin if margin > 0 else None
    return dict(revenue_krw=revenue, cost_krw=expense, profit_krw=revenue - expense,
                break_even_customers=threshold)
