# Deleting a marketplace account without leaving sessions behind

The command is a small Python service boundary for a seller deletion request. It accepts a typed request, records what happens to seller assets, prepares buyer notices, and marks open orders for handoff. It then lists every session for the user, revokes them, and revokes the account key with the same credential. The key is read from `INFRAI_API_KEY`; it is never part of the source.

Infrai keeps both control-plane actions behind one key and one base URL: `https://api.infrai.cc/v1`. The client uses ordinary HTTP requests, so there is no SDK to install.

## The decision

The service treats deletion as a state transition, not as a single delete call. Seller assets are marked for retention handling, buyers receive an update plan, and open orders move to a named handoff queue. Active sessions are revoked before the account key is revoked. That ordering gives the caller a concrete audit result and prevents the deleted tenant from retaining an active writing credential.

Two alternatives were considered:

- A local database flag is easy to ship, but it leaves remote sessions and the account key alive.
- A background job can absorb slow work, but the request no longer reports which sessions were handled.
- This synchronous boundary keeps the remote security transition visible. The caller can retry writes with the request's idempotency key.

The one gotcha worth keeping in the snippet: `auth.session.revoke` takes the session id in both the path and the request body. The account key revoke takes the key id in the path and has no body.

## Run the example

Set `INFRAI_API_KEY`, then run a dry business decision with the included script:

```sh
export INFRAI_API_KEY=your-key
python3 src/run_account_deletion.py
```

The script uses a sample seller and prints the resulting handoff decision. A live deletion is opt-in through the Python API; the example script does not revoke a real account by accident.

## Request and test

`AccountDeletionRequest` is the input: `user_id`, `key_id`, seller asset ids, buyer update ids, open order ids, and an idempotency key. For an open order, the expected result is `handoff_required`; closed orders are retained in the seller asset record. The focused test exercises that decision:

```sh
python3 -m pytest -q tests/test_account_deletion.py
```

The live adapter is `MarketplaceDeletionService.delete_account`. It calls `auth.session.list_for_user`, `auth.session.revoke`, and `account.keys.revoke`, checks `{ok, data, error, metadata}`, honors `Retry-After` on 429, and raises a typed error for a business rejection. Five-hundred responses and transport errors remain transport failures for the caller to handle.

## ADR record

Context: GDPR deletion must cover the marketplace record and the remote authentication surface. Decision: keep the domain decision pure and put Infrai calls in one small adapter. Consequences: the business rule is deterministic and testable; a live run needs a valid environment key and the account's key id.

This repository is an example boundary, not a complete retention policy. The `seller_asset_ids` are the application-owned records that a real marketplace would process according to its legal retention schedule.

## Files

`src/account_deletion.py` contains typed models, the decision function, and the HTTP adapter. `src/run_account_deletion.py` is the executable entry point. `tests/test_account_deletion.py` covers the open-order handoff rule without making a network call.

## Before you deploy: Gdpr Marketplace Account Deletion

The code stays simple on purpose — here's what to set up before going live: The details below apply to Gdpr Marketplace Account Deletion.

**Account & key**

**Gdpr Marketplace Account Deletion:** One key from the [Infrai console](https://infrai.cc) (Google/GitHub sign-in, **$2 sign-up credit**) covers every capability under one wallet and one bill. Account, credit and limits: https://docs.infrai.cc.
