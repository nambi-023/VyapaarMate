
import json
import os
import numpy as np
from dotenv import load_dotenv
from sie_sdk import SIEClient

load_dotenv()

client = SIEClient(
    api_key=os.environ["SIE_API_KEY"],
    base_url="https://api.superlinked.com",
)

MODEL = "BAAI/bge-m3"


def embed(text):
    result = client.encode(MODEL, {"text": text})
    return np.array(result["dense"], dtype=np.float32)


def cosine_similarity(a, b):
    denominator = np.linalg.norm(a) * np.linalg.norm(b)

    if denominator == 0:
        return 0.0

    return float(np.dot(a, b) / denominator)


with open("products.json", "r") as file:
    products = json.load(file)

print("Generating product embeddings using Superlinked SIE...")

for product in products:
    product["embedding"] = embed(product["name"])

print(f"Successfully embedded {len(products)} products.")


def match_product(query):
    query_embedding = embed(query)
    results = []

    for product in products:
        score = cosine_similarity(
            query_embedding,
            product["embedding"]
        )

        results.append({
            "id": product["id"],
            "name": product["name"],
            "price": product["price"],
            "stock": product["stock"],
            "confidence": round(score, 4)
        })

    results.sort(
        key=lambda item: item["confidence"],
        reverse=True
    )

    best = results[0]

    if best["confidence"] >= 0.70:
        decision = "MATCH"
    elif best["confidence"] >= 0.50:
        decision = "CONFIRM"
    else:
        decision = "CLARIFY"

    return decision, results


if __name__ == "__main__":
    query = input("\nEnter customer product request: ")

    decision, matches = match_product(query)

    print("\nAgent decision:", decision)
    print("\nTop matches:")

    for item in matches[:3]:
        print(
            f'{item["name"]} | '
            f'Similarity: {item["confidence"]} | '
            f'Stock: {item["stock"]}'
        )

    if decision == "MATCH":
        print("\nProduct identified successfully.")

    elif decision == "CONFIRM":
        print("\nPlease confirm: Did you mean",
              matches[0]["name"] + "?")

    else:
        print("\nCould not identify the product.")
        print("Please provide more details.")
