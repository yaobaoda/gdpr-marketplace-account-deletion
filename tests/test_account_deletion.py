from src.account_deletion import AccountDeletionRequest, decide_deletion


def test_open_orders_require_handoff_before_account_removal() -> None:
    request = AccountDeletionRequest(
        user_id="seller-1",
        key_id="key-1",
        seller_asset_ids=("listing-1",),
        buyer_update_ids=("buyer-1",),
        open_order_ids=("order-1",),
        idempotency_key="delete-seller-1-v1",
    )

    decision = decide_deletion(request)

    assert decision.status == "handoff_required"
    assert decision.handoff_order_ids == ("order-1",)
    assert decision.buyer_updates == ("buyer-1",)

