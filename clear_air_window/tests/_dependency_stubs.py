"""Lightweight module stubs used only when optional runtime deps are absent.

Allows unit tests to execute with Python's standard library alone while still
using the real requests/boto3/botocore packages whenever they are installed.
"""
import sys
import types


def ensure_dependency_stubs():
    try:
        import requests  # noqa: F401
    except ImportError:
        requests_mod = types.ModuleType("requests")
        exc_mod = types.ModuleType("requests.exceptions")

        class RequestException(Exception):
            def __init__(self, message="", response=None):
                super().__init__(message)
                self.response = response

        class Timeout(RequestException):
            pass

        class HTTPError(RequestException):
            pass

        class ConnectionError(RequestException):
            pass

        exc_mod.RequestException = RequestException
        exc_mod.Timeout = Timeout
        exc_mod.HTTPError = HTTPError
        exc_mod.ConnectionError = ConnectionError

        requests_mod.exceptions = exc_mod

        def _unpatched_get(*args, **kwargs):
            raise AssertionError("requests.get must be mocked in unit tests")

        requests_mod.get = _unpatched_get
        sys.modules["requests"] = requests_mod
        sys.modules["requests.exceptions"] = exc_mod

    try:
        import boto3  # noqa: F401
    except ImportError:
        boto3_mod = types.ModuleType("boto3")

        def _unpatched_resource(*args, **kwargs):
            raise AssertionError("boto3.resource must be mocked in unit tests")

        boto3_mod.resource = _unpatched_resource
        sys.modules["boto3"] = boto3_mod

    try:
        import botocore.exceptions  # noqa: F401
    except ImportError:
        botocore_mod = types.ModuleType("botocore")
        bc_exc_mod = types.ModuleType("botocore.exceptions")

        class BotoCoreError(Exception):
            pass

        class ClientError(Exception):
            def __init__(self, error_response, operation_name):
                self.response = error_response
                self.operation_name = operation_name
                err = (error_response or {}).get("Error", {})
                super().__init__(
                    f"An error occurred ({err.get('Code', 'Unknown')}) when calling the "
                    f"{operation_name} operation: {err.get('Message', '')}"
                )

        bc_exc_mod.BotoCoreError = BotoCoreError
        bc_exc_mod.ClientError = ClientError
        botocore_mod.exceptions = bc_exc_mod
        sys.modules["botocore"] = botocore_mod
        sys.modules["botocore.exceptions"] = bc_exc_mod
