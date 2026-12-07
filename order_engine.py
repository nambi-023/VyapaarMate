
from matcher import match_product


def process_order(product_request, quantity):
    decision, matches = match_product(product_request)

    result = {
        "request": product_request,
        "quantity": quantity,
        "status": "PENDING",
        "message": "",
        "product": None,
        "total": None
    }

    if quantity <= 0:
        result["status"] = "REJECTED"
        result["message"] = "Quantity must be greater than zero."
        return result

    if decision == "CLARIFY":
        result["status"] = "CLARIFICATION_REQUIRED"
        result["message"] = "Product could not be identified."
        return result

    if decision == "CONFIRM":
        result["status"] = "CUSTOMER_CONFIRMATION_REQUIRED"
        result["message"] = (
            f'Did you mean {matches[0]["name"]}?'
        )
        return result

    product = matches[0]

    result["product"] = product["name"]

    if quantity > product["stock"]:
        result["status"] = "ON_HOLD"
        result["message"] = (
            f'Only {product["stock"]} units available. '
            "Please confirm an alternative quantity."
        )
        return result

    result["total"] = product["price"] * quantity
    result["status"] = "AWAITING_HUMAN_APPROVAL"
    result["message"] = (
        "Order prepared successfully. "
        "Human approval is required before acceptance."
    )

    return result


if __name__ == "__main__":
    request = input("Enter product request: ")
    quantity = int(input("Enter quantity: "))

    order = process_order(request, quantity)

    print("\nORDER RESULT")
    print("--------------------")

    for key, value in order.items():
        print(f"{key}: {value}")
