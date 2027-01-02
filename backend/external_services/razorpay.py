"""Razorpay Test Mode only. No secret or gateway response is returned to the browser."""
import hashlib
import hmac
import os
import re

import httpx


class GatewayError(Exception):
    pass


class InvalidPayment(Exception):
    pass


def provider() -> str:
    return os.getenv("SKYJET_PAYMENT_PROVIDER", "mock")


def check_signature(secret: str, message: bytes, signature: str) -> None:
    expected = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected.encode(), signature.encode()):
        raise InvalidPayment


class Razorpay:
    def __init__(self):
        self.key_id = os.getenv("RAZORPAY_KEY_ID", "").strip()
        self._secret = os.getenv("RAZORPAY_KEY_SECRET", "").strip()
        self._webhook = os.getenv("RAZORPAY_WEBHOOK_SECRET", "").strip()
        if (provider() != "razorpay_test" or not re.fullmatch(r"rzp_test_[A-Za-z0-9]+", self.key_id)
                or not self._secret or not self._webhook):
            raise GatewayError

    def verify_checkout(self, order_id: str, payment_id: str, signature: str) -> None:
        check_signature(self._secret, f"{order_id}|{payment_id}".encode(), signature)

    def verify_webhook(self, body: bytes, signature: str) -> None:
        check_signature(self._webhook, body, signature)

    def request(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = httpx.request(method, "https://api.razorpay.com/v1/" + path,
                                     auth=(self.key_id, self._secret), timeout=6, **kwargs)
            response.raise_for_status()
            result = response.json()
        except (httpx.HTTPError, ValueError):
            raise GatewayError from None
        if not isinstance(result, dict):
            raise GatewayError
        return result

    def create_order(self, amount: int, receipt: str) -> str:
        order = self.request("POST", "orders", json={
            "amount": amount, "currency": "INR", "receipt": receipt,
        })
        if (not re.fullmatch(r"order_[A-Za-z0-9]{1,64}", str(order.get("id")))
                or order.get("currency") != "INR" or order.get("amount") != amount
                or order.get("receipt") != receipt or order.get("status") != "created"):
            raise GatewayError
        return order["id"]

    def refund(self, payment_id: str, amount: int, receipt: str, refund_id: str | None) -> dict:
        if refund_id:
            return self.request("GET", f"refunds/{refund_id}")
        return self.request("POST", f"payments/{payment_id}/refund",
                            headers={"X-Refund-Idempotency": receipt},
                            json={"amount": amount, "receipt": receipt, "speed": "normal"})
