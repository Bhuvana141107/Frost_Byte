"""Local in-memory DynamoDB simulator for offline Member 4 testing.

Does NOT connect to AWS. Faithfully models:
- Composite primary key enforcement (HASH + RANGE)
- Typed DynamoDB AttributeValue storage ({"S": ...}, {"N": ...}, {"NULL": True})
- PutItem idempotent overwrite & optional insert-only condition check
- BatchWriteItem duplicate-key rejection within a single batch
- Scan and Query pagination via LastEvaluatedKey
- IAM AccessDeniedException enforcement per simulated role
- ServiceUnavailable / EndpointConnectionError simulation
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional, Set, Tuple

from infrastructure.dynamodb.validators import (
    SchemaValidationError,
    from_dynamodb_attribute_map,
    to_dynamodb_attribute_map,
)


class SimulatedDynamoDBError(Exception):
    """Base error mimicking botocore ClientError."""


class SimulatedAccessDeniedError(SimulatedDynamoDBError):
    """Mimics AccessDeniedException from insufficient IAM role permissions."""


class SimulatedConditionalCheckFailedError(SimulatedDynamoDBError):
    """Mimics ConditionalCheckFailedException on PutItem."""


class SimulatedServiceUnavailableError(SimulatedDynamoDBError):
    """Mimics EndpointConnectionError / ServiceUnavailableException."""


class SimulatedValidationError(SimulatedDynamoDBError):
    """Mimics DynamoDB ValidationException."""


class FakeDynamoTable:
    """In-memory DynamoDB table enforcing key schema and IAM actions."""

    def __init__(
        self,
        name: str,
        pk_name: str,
        sk_name: str,
        *,
        allowed_actions: Optional[Set[str]] = None,
        unavailable: bool = False,
        page_size: Optional[int] = None,
    ) -> None:
        self.name = name
        self.pk_name = pk_name
        self.sk_name = sk_name
        self.allowed_actions = allowed_actions
        self.unavailable = unavailable
        self.page_size = page_size
        self._items: Dict[Tuple[str, str], Dict[str, Dict[str, Any]]] = {}
        self.scan_count = 0
        self.query_count = 0

    def _guard(self, action: str) -> None:
        if self.unavailable:
            raise SimulatedServiceUnavailableError(
                f"EndpointConnectionError: Could not connect to DynamoDB table '{self.name}'."
            )
        if self.allowed_actions is not None and action not in self.allowed_actions:
            raise SimulatedAccessDeniedError(
                f"AccessDeniedException: Caller is not authorized to perform: {action} "
                f"on resource: table/{self.name}"
            )

    def _extract_key(self, item: Dict[str, Any]) -> Tuple[str, str]:
        pk = item.get(self.pk_name)
        sk = item.get(self.sk_name)
        if not isinstance(pk, str) or not pk.strip():
            raise SimulatedValidationError(
                f"Missing or invalid partition key '{self.pk_name}'."
            )
        if not isinstance(sk, str) or not sk.strip():
            raise SimulatedValidationError(
                f"Missing or invalid sort key '{self.sk_name}'."
            )
        return (pk, sk)

    def put_item(
        self,
        Item: Dict[str, Any],
        ConditionExpression: Optional[str] = None,
    ) -> Dict[str, Any]:
        self._guard("dynamodb:PutItem")
        key = self._extract_key(Item)
        if ConditionExpression and "attribute_not_exists" in ConditionExpression:
            if key in self._items:
                raise SimulatedConditionalCheckFailedError(
                    f"ConditionalCheckFailedException: Item already exists for key {key}."
                )
        try:
            self._items[key] = to_dynamodb_attribute_map(Item)
        except SchemaValidationError as exc:
            raise SimulatedValidationError(str(exc)) from exc
        return {"ResponseMetadata": {"HTTPStatusCode": 200}}

    def batch_write_item(self, items: List[Dict[str, Any]]) -> Dict[str, Any]:
        self._guard("dynamodb:BatchWriteItem")
        if len(items) > 25:
            raise SimulatedValidationError(
                "BatchWriteItem accepts at most 25 items per request."
            )
        seen_keys: Set[Tuple[str, str]] = set()
        encoded_batch: List[Tuple[Tuple[str, str], Dict[str, Dict[str, Any]]]] = []
        for item in items:
            key = self._extract_key(item)
            if key in seen_keys:
                raise SimulatedValidationError(
                    f"Provided list of item keys contains duplicates: {key}"
                )
            seen_keys.add(key)
            encoded_batch.append((key, to_dynamodb_attribute_map(item)))
        for key, attr_map in encoded_batch:
            self._items[key] = attr_map
        return {"UnprocessedItems": {}}

    def get_raw_item(self, pk: str, sk: str) -> Optional[Dict[str, Dict[str, Any]]]:
        """Test helper returning stored low-level AttributeValue map."""
        raw = self._items.get((pk, sk))
        return dict(raw) if raw is not None else None

    def _ordered_items(self) -> List[Tuple[Tuple[str, str], Dict[str, Any]]]:
        return [
            (k, from_dynamodb_attribute_map(v))
            for k, v in sorted(self._items.items(), key=lambda pair: pair[0])
        ]

    def _paginate(
        self,
        entries: List[Tuple[Tuple[str, str], Dict[str, Any]]],
        exclusive_start_key: Optional[Dict[str, str]] = None,
    ) -> Dict[str, Any]:
        start_idx = 0
        if exclusive_start_key is not None:
            marker = (
                exclusive_start_key[self.pk_name],
                exclusive_start_key[self.sk_name],
            )
            for idx, (k, _) in enumerate(entries):
                if k == marker:
                    start_idx = idx + 1
                    break

        if self.page_size is None:
            page = entries[start_idx:]
            result: Dict[str, Any] = {"Items": [item for _, item in page]}
        else:
            page = entries[start_idx : start_idx + self.page_size]
            result = {"Items": [item for _, item in page]}
            if start_idx + self.page_size < len(entries) and page:
                last_k = page[-1][0]
                result["LastEvaluatedKey"] = {
                    self.pk_name: last_k[0],
                    self.sk_name: last_k[1],
                }
        return result

    def scan(self, **kwargs: Any) -> Dict[str, Any]:
        self._guard("dynamodb:Scan")
        self.scan_count += 1
        entries = self._ordered_items()
        return self._paginate(entries, kwargs.get("ExclusiveStartKey"))

    def query(self, **kwargs: Any) -> Dict[str, Any]:
        self._guard("dynamodb:Query")
        self.query_count += 1
        key_expr = kwargs.get("KeyConditionExpression")
        pk_value: Optional[str] = None
        if isinstance(key_expr, dict) and key_expr.get("Key") == self.pk_name:
            pk_value = str(key_expr.get("Eq"))
        elif hasattr(key_expr, "get_expression"):
            expr = key_expr.get_expression()
            values = expr.get("values") or []
            if len(values) >= 2:
                pk_value = str(values[1])
        if pk_value is None:
            raise SimulatedValidationError("Unsupported KeyConditionExpression in fake query.")

        entries = [pair for pair in self._ordered_items() if pair[0][0] == pk_value]
        return self._paginate(entries, kwargs.get("ExclusiveStartKey"))


class FakeDynamoResource:
    """Mimics boto3.resource('dynamodb') for repository tests."""

    def __init__(self, tables: Dict[str, FakeDynamoTable]) -> None:
        self._tables = tables

    def Table(self, name: str) -> FakeDynamoTable:
        if name not in self._tables:
            raise SimulatedValidationError(f"Requested resource not found: Table '{name}'")
        return self._tables[name]
