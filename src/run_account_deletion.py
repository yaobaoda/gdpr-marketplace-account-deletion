from account_deletion import AccountDeletionRequest, decide_deletion


def main() -> None:
    request = AccountDeletionRequest(
        user_id="seller-2048",
        key_id="key-for-seller-2048",
        seller_asset_ids=("listing-17", "listing-18"),
        buyer_update_ids=("buyer-91", "buyer-104"),
        open_order_ids=("order-883",),
        idempotency_key="delete-seller-2048-v1",
    )
    print(decide_deletion(request))


if __name__ == "__main__":
    main()

